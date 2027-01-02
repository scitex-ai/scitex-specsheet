"""Verify the row bindings of PDF cut-outs recorded by scitex-kkj."""

import binascii
import json
import re
import unicodedata
from base64 import b64decode
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from .._pdf import load_pymupdf
from .._verify_html import _HTMLReader
from ..source import BULLETS, SPACE
from ._case import read_object, require
from .excerpts import page_lines

_COLUMNS = ("spec", "proposal")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_INLINE_PNG = "data:image/png;base64,"
_HYPHENS = re.compile("[\u2010-\u2015\u2212\uff0d]")
_LIST_MARK = re.compile(r"(?m)^\s*(?:[・•●▪⚫]|[-*][ \t])")
_BULLET_LETTERS = str.maketrans("", "", "・•●▪⚫")


class _PagePictures(_HTMLReader):
    """Read the marks in each source column, excluding continuation articles."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.column = None
        self.cell = 0

    def open_tag(self, tag, attrs, hidden):
        if hidden:
            return
        if tag == "article":
            if "again" not in (attrs.get("class") or "").split():
                self.row = {}
                self.rows.append(self.row)
                self.cell = 0
        elif self.row is not None and tag == "div" and self.stack[-1][0] == "article":
            fallback = _COLUMNS[self.cell] if self.cell < len(_COLUMNS) else None
            self.column = attrs.get("data-column", fallback)
            self.cell += 1
        elif self.row is not None and self.column in _COLUMNS and "data-paper" in attrs:
            pictures = json.loads(attrs["data-paper"])
            require(isinstance(pictures, list), "page: data-paper must be a list")
            self.row.setdefault(self.column, []).extend(pictures)

    def close_tag(self, tag):
        if tag == "article":
            self.row = self.column = None

    def add_text(self, data):
        pass


def _digest(path):
    with path.open("rb") as stream:
        checksum = sha256()
        for chunk in iter(lambda: stream.read(1_048_576), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def _asset(root, name):
    require(isinstance(name, str) and name, "cut-out needs a file name")
    require(not Path(name).is_absolute(), f"cut-out path must be relative: {name}")
    path = (root / name).resolve()
    require(path.is_relative_to(root), f"cut-out path leaves its folder: {name}")
    return path


def _marks(picture):
    require(isinstance(picture, dict), "expected a cut-out picture object")
    page, marks = picture.get("page"), picture.get("marks")
    require(type(page) is int and page > 0, "cut-out needs a positive page number")
    require(isinstance(marks, list) and marks, "cut-out needs highlight rectangles")
    require(
        all(
            isinstance(mark, list)
            and len(mark) == 4
            and all(type(value) in (int, float) and 0 <= value <= 1 for value in mark)
            and mark[2] > 0
            and mark[3] > 0
            and mark[0] + mark[2] <= 1.001
            and mark[1] + mark[3] <= 1.001
            for mark in marks
        ),
        "expected normalized cut-out rectangles (left, top, width, height)",
    )
    return page, tuple(sorted(tuple(mark) for mark in marks))


def _picture(root, picture):
    page, marks = _marks(picture)
    return _asset(root, picture.get("file")), page, marks


def _matches_digest(path, expected):
    return (
        isinstance(expected, str)
        and _DIGEST.fullmatch(expected) is not None
        and path.is_file()
        and _digest(path) == expected
    )


def _words(text):
    text = _LIST_MARK.sub("", text.translate(BULLETS))
    text = _HYPHENS.sub("-", text).translate(_BULLET_LETTERS)
    return SPACE.sub("", unicodedata.normalize("NFKC", text))


def _pdf_findings(original, column, rows, bindings):
    pdf = load_pymupdf()
    findings = []
    with pdf.open(original) as doc:

        @lru_cache(maxsize=16)
        def characters(number):
            page = doc[number - 1]
            visible = page.rect
            points = []
            for line in page_lines(page, pdf):
                for char in line:
                    x0, y0, x1, y1 = char["bbox"]
                    point = pdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
                    point *= page.rotation_matrix
                    x = (point.x - visible.x0) / visible.width
                    y = (point.y - visible.y0) / visible.height
                    points.append((char["c"], x, y))
            return points

        places = defaultdict(list)
        for (index, recorded_column), pictures in bindings.items():
            if recorded_column != column or not pictures:
                continue
            row = rows[index]
            where = f"{row.get('clause') or row.get('ref') or index + 1}: {column}"
            if any(number > len(doc) for _, number, _ in pictures):
                findings.append(
                    f"{where}: a marked page is missing from the original PDF"
                )
                continue
            marks_by_page = {}
            for _, number, marks in pictures:
                marks_by_page.setdefault(number, []).extend(marks)
            words = "".join(
                char
                for number, marks in sorted(marks_by_page.items())
                for char, x, y in characters(number)
                if any(
                    left <= x <= left + w and top <= y <= top + h
                    for left, top, w, h in marks
                )
            )
            wanted = _words(row.get(column, ""))
            if _words(words) != wanted:
                findings.append(
                    f"{where}: the PDF marks do not cover the row's words in order"
                )
                continue
            place = tuple(
                (number, tuple(sorted(set(marks))))
                for number, marks in sorted(marks_by_page.items())
            )
            places[wanted, place].append(where)
        repeated = [
            (words, names) for (words, _), names in places.items() if len(names) > 1
        ]
        if repeated:
            source = _words(
                "".join(
                    char
                    for number in range(1, len(doc) + 1)
                    for char, _, _ in characters(number)
                )
            )
            for words, names in repeated:
                if words and source.count(words) >= len(names):
                    findings.append(
                        f"{', '.join(names)}: marks reuse the same place although the words repeat in the PDF"
                    )
    return findings


def _row_bindings(case, record, root, source_root):
    rows, cuts, papers = case["rows"], record.get("cuts"), record.get("papers")
    require(isinstance(cuts, list), "cutouts.json: cuts must be a list")
    require(
        isinstance(papers, dict) and papers and papers.keys() <= set(_COLUMNS),
        "cutouts.json: papers must name spec or proposal",
    )
    bindings, findings = {}, []
    for cut in cuts:
        require(isinstance(cut, dict), "cutouts.json: expected a cut object")
        row, column = cut.get("row"), cut.get("column")
        require(
            type(row) is int and 0 <= row < len(rows) and column in _COLUMNS,
            "cutouts.json: cut must name an existing row and a spec or proposal column",
        )
        where = (
            f"{rows[row].get('clause') or rows[row].get('ref') or row + 1}: {column}"
        )
        require(column in papers, f"{where}: no original PDF in cutouts.json")
        require((row, column) not in bindings, f"{where}: duplicate cut-out record")
        pictures = cut.get("pictures")
        require(isinstance(pictures, list), f"{where}: pictures must be a list")
        expected = [_picture(root, picture) for picture in pictures]
        bindings[row, column] = expected
        if cut.get("complete") is not True or not pictures:
            findings.append(f"{where}: the cut-out does not cover the row")
        if any(
            not _matches_digest(path, picture.get("sha256"))
            for (path, _, _), picture in zip(expected, pictures)
        ):
            findings.append(f"{where}: a recorded picture is missing or has changed")
        named = rows[row].get("cutouts", {}).get(column, [])
        require(isinstance(named, list), f"{where}: cutouts must be a list")
        if sorted(_picture(source_root, image) for image in named) != sorted(expected):
            findings.append(f"{where}: the case names different pictures or marks")
    for index, row in enumerate(rows):
        for column in papers:
            if (index, column) not in bindings and row.get(column, "").strip() not in (
                "",
                "—",
            ):
                name = row.get("clause") or row.get("ref") or index + 1
                findings.append(f"{name}: {column}: no recorded cut-out")
    return bindings, findings


def _rendered_picture(root, picture):
    page, marks = _marks(picture)
    name = picture.get("src")
    require(isinstance(name, str) and name, "page: cut-out needs an image")
    if name.startswith(_INLINE_PNG):
        try:
            digest = sha256(
                b64decode(name[len(_INLINE_PNG) :], validate=True)
            ).hexdigest()
        except (ValueError, binascii.Error) as error:
            raise ValueError("page: invalid embedded cut-out image") from error
    else:
        path = _asset(root, name)
        require(path.is_file(), f"page: cut-out image is missing: {name}")
        digest = _digest(path)
    return page, marks, digest


def _page_findings(page, rows, bindings, columns):
    reader = _PagePictures()
    reader.feed(page.read_text(encoding="utf-8"))
    reader.close()
    if len(reader.rows) != len(rows):
        return [f"page: found {len(reader.rows)} rows, expected {len(rows)}"]
    findings = []
    for index, (row, rendered) in enumerate(zip(rows, reader.rows)):
        for column in columns:
            expected = bindings.get((index, column), [])
            if any(not path.is_file() for path, _, _ in expected):
                continue  # already reported by the record check
            expected = sorted(
                (number, marks, _digest(path)) for path, number, marks in expected
            )
            try:
                actual = sorted(
                    _rendered_picture(page.parent, picture)
                    for picture in rendered.get(column, [])
                )
            except ValueError as error:
                actual = []
                findings.append(str(error))
            if expected != actual:
                name = row.get("clause") or row.get("ref") or index + 1
                findings.append(
                    f"{name}: {column}: the page shows different pictures or marks"
                )
    return findings


def check_cutouts(case, folder, originals, *, source_root=None, page=None):
    """Check a kkj cutouts.json against the case, the images, and the original PDFs.

    `originals` maps the recorded column names to PDF paths. The case's
    picture paths are relative to `source_root` (the cut-out folder's parent
    by default). Pass the delivered HTML path as `page` to check it as well.
    Return finding strings. An absent record returns only a hint.
    """
    root = Path(folder).resolve()
    record_path = root / "cutouts.json"
    if not record_path.exists():
        return ["No cutouts.json: PDF cut-outs were not checked."]
    record = read_object(record_path)
    source = root.parent if source_root is None else Path(source_root).resolve()
    bindings, findings = _row_bindings(case, record, root, source)
    for column, paper in record["papers"].items():
        require(isinstance(paper, dict), f"{column}: expected a source PDF record")
        original = originals.get(column)
        if original is None or not _matches_digest(Path(original), paper.get("sha256")):
            findings.append(f"{column}: original PDF is missing or has changed")
        else:
            findings.extend(_pdf_findings(original, column, case["rows"], bindings))
    if page is not None:
        findings.extend(
            _page_findings(
                Path(page).resolve(), case["rows"], bindings, record["papers"]
            )
        )
    return findings
