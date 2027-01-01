"""Find unambiguous excerpts in local PDF text layers."""

import json
import re
from itertools import accumulate, islice
from pathlib import Path
from tempfile import NamedTemporaryFile

from .._pdf import load_pymupdf
from ..source import SPACE
from ..storage import english_name
from . import project
from ._case import read_object, require
from ._pdf_mark import digit_gaps
from .excerpts import page_characters
from .readability import _files


def _read_pdf(paths, name, pdf):
    require(
        english_name(name) and name.lower().endswith(".pdf"),
        f"{name!r}: use a PDF filename in src/",
    )
    require(name in paths, f"{name}: missing or linked source PDF")
    path = paths[name]
    with pdf.open(path) as document:
        return [
            (text, gaps)
            for text, _, gaps in (page_characters(page, pdf) for page in document)
        ]


def _matches(pages, quote):
    words = SPACE.sub("", quote)
    if not words:
        return
    # A placeholder keeps a hit from joining text on either side of a scanned page.
    page_words = [text or "\0" for text, _ in pages]
    ends = list(accumulate(map(len, page_words)))
    boundaries = [0, *ends[:-1]]
    gaps = {
        offset + gap
        for offset, (_, page_gaps) in zip(boundaries, pages)
        for gap in page_gaps
    }
    positions = [match.start() for match in re.finditer(r"\S", quote)]
    expected_gaps = digit_gaps(quote)
    for match in re.finditer(f"(?={re.escape(words)})", "".join(page_words)):
        start, end = match.start(), match.start() + len(words)
        inside = {gap - start for gap in gaps if start < gap < end}
        split_gaps = {edge - start for edge in ends if start < edge < end}
        if inside != expected_gaps - split_gaps:
            continue
        parts = []
        for number, (left, right) in enumerate(zip(boundaries, ends), 1):
            first, last = max(left, start), min(right, end)
            if first < last:
                piece = quote[
                    positions[first - start] : positions[last - start - 1] + 1
                ]
                parts.append({"page": number, "quote": piece})
        yield parts


def _find_cell(quote, names, readings):
    candidates = (
        (name, parts) for name in names for parts in _matches(readings[name], quote)
    )
    hits = list(islice(candidates, 2))
    if len(hits) > 1:
        return None, "quote occurs more than once"
    scanned = [
        f"{name} page {number}"
        for name in names
        for number, (text, _) in enumerate(readings[name], 1)
        if not text
    ]
    if scanned:
        return None, "pages without text: " + ", ".join(scanned)
    if not hits:
        return None, "quote not found"
    name, parts = hits[0]
    for part in parts:
        text, _ = readings[name][part["page"] - 1]
        words = SPACE.sub("", part["quote"])
        if len(list(islice(re.finditer(f"(?={re.escape(words)})", text), 2))) > 1:
            return (
                None,
                f"quote part occurs more than once on {name} page {part['page']}",
            )
    return {"document": name, "parts": parts}, ""


def _save(path, case):
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as pending:
        pending.write(json.dumps(case, ensure_ascii=False, indent=2) + "\n")
    replacement = Path(pending.name)
    replacement.chmod(path.stat().st_mode & 0o777)
    replacement.replace(path)


def find(folder, *, write=False, spec=(), proposal=()):
    """Return excerpt locations and findings for unresolved rows."""
    path, config = _files(folder)
    case = read_object(path)
    rows, documents = case.get("rows"), case.get("documents", {})
    require(isinstance(rows, list), "case.rows must be a list")
    require(isinstance(documents, dict), "documents must be an object")
    defaults = tuple(name for name in documents if name.lower().endswith(".pdf"))
    sources = {"spec": spec or defaults, "proposal": proposal or defaults}
    names = dict.fromkeys([*sources["spec"], *sources["proposal"]])
    readings = {}
    if names:
        pdf = load_pymupdf()
        root = project.legacy_repository(folder) or project.repository(folder)
        if path.parent == root / "src":
            paths = {name: root / "src" / name for name in names if english_name(name)}
            paths = {
                name: file
                for name, file in paths.items()
                if file.is_file() and not file.is_symlink()
            }
        else:
            paths, _ = project._sources(path.parent, project._config(config), root)
        readings = {name: _read_pdf(paths, name, pdf) for name in names}
    matches, findings = [], []
    for row in rows:
        require(isinstance(row, dict), "each row must be an object")
        excerpts = row.get("excerpts", [])
        require(
            isinstance(excerpts, list)
            and all(isinstance(entry, dict) for entry in excerpts),
            f"{row.get('ref')}: excerpts must be a list of objects",
        )
        covered = {entry.get("column") for entry in excerpts}
        for column, names in sources.items():
            quote = row.get(column, "")
            if (
                column in covered
                or not isinstance(quote, str)
                or quote.strip() in ("", "—")
            ):
                continue
            label = f"Row {row.get('ref', '?')} ({column})"
            if not names:
                findings.append(f"{label}: no source PDF")
                continue
            entry, reason = _find_cell(quote.strip(), names, readings)
            if entry is None:
                findings.append(f"{label}: {reason}")
                continue
            row.setdefault("excerpts", []).append({**entry, "column": column})
            matches.append(
                {
                    "row": row.get("ref", "?"),
                    "column": column,
                    "file": entry["document"],
                    "pages": [part["page"] for part in entry["parts"]],
                }
            )
    if write and matches:
        _save(path, case)
    return matches, findings
