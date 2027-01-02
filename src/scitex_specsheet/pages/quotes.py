"""Check that the 仕様 and 提案 columns quote their source documents verbatim.

Rows may only split a document: no character may be changed, dropped or added.
The comparison ignores whitespace and translates PDF font codes to their
displayed signs on both sides.

case.json names the documents in src:

- "spec_text": the client's specification (仕様書) — the PDF itself, or for a
  prototype without a client specification, the vendor's specification the
  representative approved (.md).
- "proposal_text": our bid specification / proposal (応札仕様書・提案書) as PDF.
  Required as soon as any row has proposal text.

Each may be one entry or a list. An entry is a file name, or for a table
{"file": "応札仕様書.pdf", "column": "提案内容", "ignore_lines": [...]}.
If the PDF holds other papers before the specification, "from" gives its first words.
If the default reading drops a hyphen at a line end, add "raw": true to the entry.
PDFs are read here (source.py: running text, or one table column),
so the column is always compared with the PDF, never with a hand-edited copy
(.txt files are refused). Page numbers between pages are dropped; any other
page furniture must be listed in "ignore_lines". OCR is never used.

Words inside a picture are not in the text of a PDF: say what they are in spec_pictures.

- "spec_pictures": [{"file": "spec.pdf", "page": 2, "words": ["受付番号の…"]}]
  Rows may quote these words, and every one of them must be in a row.
- {"file": "spec.pdf", "page": 21, "none": "QR code"} when no requirement is in it.

A picture page without an entry is a warning; words without a row are an error.
Text drawn as outlines is not found by this check: look at the pages.

The whole specification belongs in the page, headings, tables, forms and annexes
included. The check says how much of it is quoted
and names every piece that is in no row. If the PDF also holds other papers (bid
rules, a contract form), those pieces are listed too: judge them by eye.

    scitex-specsheet page lint <case_dir>
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import click

from .. import source
from ._case import say
from ._case_fields import row_item
from ._row_numbers import RowNumbers, number_parts

SPACE = re.compile(r"\s+")
NAME = re.compile(r"[\w-][\w.-]*\.(pdf|md)")
# Parts of a document that carry no number of their own.
UNNUMBERED = ("表紙", "脚注")
COLUMNS = (("spec", "spec_text", "仕様"), ("proposal", "proposal_text", "提案"))
# 履行能力説明: quoted like the proposal; its Markdown marks are ours.
CAPABILITY = ("capability", "capability_text", "履行能力説明")
MARKS = re.compile(r"(?m)^[ \t\u3000]*(?:[-*+]|#{1,6})[ \t]+|\*\*")


class SourceInputError(ValueError):
    """A configured source PDF could not be read."""


def _fail(message) -> NoReturn:
    raise ValueError(message)


def _clean(text):
    return SPACE.sub("", text).translate(source.BULLETS)


class _IgnoredLines:
    """Match configured furniture while the PDF reader still has line boundaries."""

    def __init__(self, lines):
        self.lines = {_clean(line) for line in lines}

    def __contains__(self, line):
        return _clean(line) in self.lines


def pdf_text(path, column=None, ignore=(), raw=False):
    """Text of a source PDF: one table column, or the running text."""
    ignore = _IgnoredLines(ignore) if ignore else ()
    try:
        if column:
            return source.column_text(path, column, ignore)
        return source.running_text(path, ignore, raw)
    except RuntimeError as error:
        raise SourceInputError(f"{path}: replace the unreadable source with a valid PDF") from error


def _entry(item):
    """(file, column, ignore_lines, raw) of one source entry, or None if malformed."""
    if isinstance(item, str):
        return item, None, (), False
    if isinstance(item, dict) and set(item) <= {"file", "column", "ignore_lines", "raw", "from"}:
        ignore = item.get("ignore_lines", [])
        if (isinstance(item.get("file"), str) and isinstance(item.get("column", ""), str)
                and isinstance(item.get("raw", False), bool) and isinstance(item.get("from", ""), str)
                and isinstance(ignore, list) and all(isinstance(x, str) for x in ignore)):
            return item["file"], item.get("column"), tuple(ignore), item.get("raw", False)
    return None


def sources(case, src, key):
    """The documents named by case[key], normalized for comparison, by file name."""
    return {name: text for name, (text, _) in _documents(case, src, key).items()}


def _lines_from(raw, offset):
    """Keep original line and word boundaries after the configured start."""
    for line in raw.splitlines():
        if offset == 0:
            yield line
            continue
        for match in re.finditer(r"\S", line):
            if offset == 0:
                yield line[match.start() :]
                break
            offset -= 1


def _documents(case, src, key):
    items = case.get(key)
    items = items if isinstance(items, list) else [items] if items else []
    entries = [_entry(i) for i in items]
    if not entries or any(e is None or not NAME.fullmatch(e[0]) for e in entries):
        _fail(f"{key}: name the source PDF (or approved .md) in src, not a .txt copy: {items!r}")
    texts = {}
    for item, (name, column, ignore, raw_order) in zip(items, entries):
        path = src / name
        if not path.is_file() or path.is_symlink():
            # Draft rendering can warn about a pending source; strict checks still fail.
            _fail(f"{path}: put a real source file in src/ or correct {key} in case.json")
        if column and not name.endswith(".pdf"):
            _fail(f"{key}: a table column can only be read from a PDF: {name}")
        try:
            raw = pdf_text(path, column, ignore, raw_order) if name.endswith(".pdf") else path.read_text(encoding="utf-8")
        except UnicodeError as error:
            raise UnicodeError(f"{path}: the Markdown source is not valid UTF-8") from error
        text = _clean(raw)
        # "from": the first words of the specification in a PDF that also holds bid rules or a contract.
        offset = 0
        if start := _clean(item.get("from", "")) if isinstance(item, dict) else "":
            if text.count(start) != 1:
                _fail(f"{key}: \"from\" must stand exactly once in {name}, found {text.count(start)}: {start}")
            offset = text.index(start)
        texts[f"{name}#{column}" if column else name] = (
            text[offset:],
            list(_lines_from(raw.translate(source.BULLETS), offset)),
        )
    return texts


def _footnotes(case, src):
    """The "ignore_lines" of the specification that really stand in its PDF: {name: line}.

    A footnote at a page break cuts a paragraph in two. Naming it in ignore_lines
    joins the paragraph again, and a row of its own (ref 「脚注」) quotes it.
    """
    items = case.get("spec_text")
    found = {}
    for name, column, ignore, raw_order in map(_entry, items if isinstance(items, list) else [items]):
        if column or not ignore:
            continue
        lines = {_clean(line) for line in pdf_text(src / name, None, (), raw_order).splitlines()}
        for n, line in enumerate(ignore, 1):
            cleaned = _clean(line)
            if cleaned in lines:
                found[f"{name} footnote {n}"] = cleaned
    return found


def picture_entries(case):
    """The entries of spec_pictures: [(file, page, words)]."""
    items = case.get("spec_pictures", [])
    if not isinstance(items, list):
        _fail("case.json: spec_pictures must be a list of picture entries")
    entries = []
    for number, item in enumerate(items, 1):
        label = f"case.json spec_pictures entry {number}"
        if not isinstance(item, dict):
            _fail(f"{label}: use an object with a file name and page number")
        name, page = item.get("file"), item.get("page")
        if not isinstance(name, str) or not name.strip() or type(page) is not int or page < 1:
            _fail(f"{label}: provide a file name and a positive page number")
        words, reason = item.get("words", []), item.get("none", "")
        if not isinstance(words, list) or any(not isinstance(word, str) for word in words):
            _fail(f"{label}: list the words from the picture as text")
        if not isinstance(reason, str) or bool(words) == bool(reason.strip()):
            _fail(f"{label}: give words or give a reason in none")
        entries.append((name, page, [_clean(word) for word in words]))
    return entries

def pictures_not_read(case, src):
    """Pages of the specification with a picture nobody has described: ["spec.pdf p.2"]."""
    items = case.get("spec_text")
    items = items if isinstance(items, list) else [items]
    seen = {(name, page) for name, page, _ in picture_entries(case)}
    names = dict.fromkeys(_entry(i)[0] for i in items)
    return [
        f"{name} p.{page}"
        for name in names
        if name.endswith(".pdf")
        for page in source.picture_pages(src / name)
        if (name, page) not in seen
    ]


def check_pictures(case):
    """Every word typed in from a picture must be in the 仕様 column of a row."""
    shown = [_clean(r.get("spec", "")) for r in case["rows"]]
    for name, page, words in picture_entries(case):
        for word in words:
            if not any(word in spec for spec in shown):
                _fail(f"{name} p.{page}: in the picture but in no row: {word}")


def not_quoted(case, src):
    """What of the specification is in no row: {file: (quoted, length, [pieces])}."""
    quotes = {
        _clean(piece)
        for row in case["rows"]
        for value in (row.get("spec", ""), str(row.get("ref", "")), str(row.get("group", "")))
        for piece in (value, *value.split("\n"))
    }
    result = {}
    # A line taken out by ignore_lines must be in a row too, or be named here.
    for name, text in {**sources(case, src, "spec_text"), **_footnotes(case, src)}.items():
        seen = bytearray(len(text))
        for quote in quotes:
            at = text.find(quote) if len(quote) > 1 else -1
            while at >= 0:
                seen[at : at + len(quote)] = b"\1" * len(quote)
                at = text.find(quote, at + 1)
        # A row of one character counts where it stands: right after the row before it.
        end = 0
        for row in case["rows"]:
            part = _clean(row.get("spec", ""))
            at = text.find(part, end) if part else -1
            if at >= 0 and (len(part) > 1 or at == end):
                seen[at : at + len(part)] = b"\1" * len(part)
                end = at + len(part)
        # Every character counts: a lost bullet or footnote number was hidden otherwise.
        gaps = [text[m.start() : m.end()] for m in re.finditer(b"\0+", bytes(seen))]
        result[name] = (len(text) - sum(map(len, gaps)), len(text), gaps)
    return result


def source_label(case):
    """Describe the configured source without exposing its file name."""
    lang = case.get("lang")
    return {
        "specification": say(lang, "仕様書", "specification"),
        "notice": say(lang, "公告", "public notice"),
    }.get(case.get("source_kind"), say(lang, "登録された文書", "registered document"))


def quote_report(case, src):
    """What the page says about its own 仕様書 column: (whole, sentence).

    A page that leaves something out must say so itself, on its first page.
    """
    lang = case.get("lang")
    ja = lang == "ja"
    kind = case.get("source_kind")
    label = source_label(case)
    try:
        check_column(case, src, *COLUMNS[0])
    except (SourceInputError, UnicodeError):
        raise
    except ValueError:
        return False, say(
            lang,
            f"出典は{label}です。原本との照合が取れていません。",
            f"Source: {label}. The quoted text does not match the original.",
        )
    items = case["spec_text"]
    items = items if isinstance(items, list) else [items]
    names = dict.fromkeys(_entry(item)[0] for item in items)
    pending = []
    for name in names:
        if name.endswith(".pdf") and (pages := source.pages_for_review(src / name)):
            pending.append(f"{name} ({', '.join(map(str, pages))})")
    if pending:
        pages = ", ".join(pending)
        return False, say(
            lang,
            f"出典は{label}です。原本と目で照合するページ：{pages}。",
            f"Source: {label}. Compare these PDF pages by hand: {pages}.",
        )
    report = not_quoted(case, src).values()
    length = sum(n for _, n, _ in report)
    missing = sum(len(g) for _, _, gaps in report for g in gaps)
    if missing:
        return False, say(
            lang,
            f"出典は{label}です。照合した{length:,}字のうち、表にない文字は{missing:,}字です。",
            f"Source: {label}. The table omits {missing:,} of {length:,} characters checked.",
        )
    partial = any(
        isinstance(item, dict) and (item.get("column") or item.get("from"))
        for item in items
    )
    if kind != "specification" or partial:
        return False, say(
            lang,
            f"出典は{label}です。引用した本文を原本と照合しました。",
            f"Source: {label}. The quoted text was checked against the original.",
        )
    return True, (
        f"仕様書の欄は、原本の全文です（{length:,} 字。プログラムで照合し、抜けた文 0、原本と違う文 0。ページ番号など、数字だけの行は数えていません）。"
        if ja
        else f"The specification column is the whole original ({length:,} characters, checked by program: "
        "no sentence missing or changed. Lines holding only numbers, such as page numbers, are not counted)."
    )


def first_difference(part, text):
    """Index of the first character after which part stops matching text."""
    k = 0
    while k < len(part) and part[: k + 1] in text:
        k += 1
    return k


def check_column(case, src, field, key, label, *, check_numbers=False):
    """Each row's field must occur in the case[key] documents, in row order.

    A row may repeat an earlier item (one row per clip). Returns, per row, the
    document the text was found in (None for an empty proposal).
    """
    rows = case["rows"]
    if field != "spec" and key not in case:
        if any(_clean(r.get(field, "")) for r in rows):
            _fail(
                f"{key}: rows quote {label}; name our PDF that says it"
            )
        return [None] * len(rows)
    documents = _documents(case, src, key)
    texts = {name: text for name, (text, _) in documents.items()}
    numbers = (
        {
            name: RowNumbers(text, lines, _clean)
            for name, (text, lines) in documents.items()
        }
        if check_numbers
        else {}
    )
    if field == "spec":
        texts.update(_footnotes(case, src))
        for name, page, words in picture_entries(case):
            for n, word in enumerate(words, 1):
                texts[f"{name} p.{page} picture {n}"] = word
    cursor = dict.fromkeys(texts, 0)
    found_in = []
    for row in rows:
        part = _clean(row.get(field, ""))
        if not part:
            if field == "spec":
                _fail(f"row {row.get('ref')}: empty spec")
            found_in.append(None)
            continue
        found = None
        errors = []
        for name, text in texts.items():
            at = text.find(part, cursor[name])
            if at < 0:
                at = text.find(part)  # the same item quoted again
            if at < 0:
                continue
            if check_numbers:
                match, error = _numbered_quote(row, part, name, text, numbers)
                if error:
                    errors.append(error)
                    continue
                if match is not None:
                    at = match
            found = (name, at)
            break
        if found is None:
            if errors:
                _fail(errors[0])
            k, name = max((first_difference(part, t), n) for n, t in texts.items())
            _fail(
                f"row {row.get('ref')}: {label} differs from {name} at character {k + 1}: "
                f"…{part[max(0, k - 12) : k]}[{part[k : k + 1]}]{part[k + 1 : k + 13]}…"
            )
        name, at = found
        cursor[name] = max(cursor[name], at + len(part))
        found_in.append((name, texts[name]))
    return found_in


def _numbered_quote(row, part, name, text, numbers):
    ref = _clean(str(row.get("ref", "")))
    item = row_item(row, f"row {row.get('ref')}")
    hint = False
    at = None
    if name not in numbers or ref in UNNUMBERED:
        hint = item is not None
    else:
        at, error, hint = numbers[name].match(ref, part, item)
        if error:
            message = {
                "item": f"spec does not match list item {item}",
                "order": "continued spec is out of order or outside its section",
                "number": (
                    "ref is not a number used with this spec"
                    if number_parts(ref)
                    else "ref is not a number used"
                ),
            }[error]
            message = f"row {row.get('ref')}: {message} in {name}"
            if error == "item" or not ref or ref not in text:
                return None, message
            click.echo(
                f"Hint: {message}; the ref and quote both appear in the source",
                err=True,
            )
            at, hint = None, item is not None
    if hint:
        click.echo(
            f"Hint: row {row['ref']}: could not read a list for item {item} in {name}",
            err=True,
        )
    return at, ""


def check_verbatim(case, src):
    """Both columns verbatim; the 仕様 row number must be the document's own."""
    from ._matching_lists import prepare_lists
    from .columns import configured_columns

    case, _ = prepare_lists(case, configured_columns(case, src))
    check_column(case, src, *COLUMNS[0], check_numbers=True)
    check_column(case, src, *COLUMNS[1])
    quoted = [{**r, "capability": MARKS.sub("", r.get("capability") or "")} for r in case["rows"]]
    check_column({**case, "rows": quoted}, src, *CAPABILITY)
    check_pictures(case)
    return len(case["rows"])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        case = json.loads((folder / "src/case.json").read_text(encoding="utf-8"))
        click.echo(f"verbatim OK: {check_verbatim(case, folder / 'src')} rows")
        for page in pictures_not_read(case, folder / "src"):
            click.echo(
                f"warning: {page} has a picture; its words are not in spec_pictures",
                err=True,
            )
        for name, (quoted, length, gaps) in not_quoted(case, folder / "src").items():
            click.echo(
                f"quoted: {name}: {quoted} of {length} characters "
                f"({100 * quoted / max(length, 1):.1f} %)"
            )
            for gap in gaps:
                click.echo(
                    f"warning: {name}: in no row: {gap[:60]} ({len(gap)} characters)",
                    err=True,
                )
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"verbatim: {error}")
