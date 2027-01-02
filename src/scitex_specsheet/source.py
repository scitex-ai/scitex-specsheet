"""Exact text of a source PDF for the verbatim check.

Two readings, both from the PDF's text layer (never OCR, which can change
characters, e.g. 別→别):

- running text: poppler's ``pdftotext`` (reading order, no ``-layout``, which
  would interleave side-by-side columns), page by page;
- one column of a table: PyMuPDF word boxes, keeping the words whose centre lies
  under the named header cell, in reading order. A bid specification is often a
  table (number, requirement, answer) whose cells wrap over lines.

Page furniture between pages is removed before comparing, explicitly: a line
that is only a page number ("3", "- 3 -", "3 / 10"), in the margin and alone at its
height (a footnote's own number and a number in a table stay), plus the exact lines the
case lists in "ignore_lines" (e.g. a repeated footnote URL). Nothing else is
dropped or changed.
"""

import re
import subprocess
import unicodedata
from collections import Counter

from ._pdf import load_pymupdf

PAGE_NUMBER = re.compile(r"[-–—\s]*\d+\s*(/\s*\d+)?[-–—\s]*")
SPACE = re.compile(r"\s+")
# Bullets of the Symbol and Wingdings fonts have codes no other font can draw: on our
# page and paper they come out blank. Shown and compared as these.
BULLETS = str.maketrans({"\uf0b7": "•", "\uf09f": "•", "\uf06c": "●", "\uf06e": "■", "\uf0a7": "▪",
                         "\uf075": "◆", "\uf0d8": "➢", "\uf0fc": "✓", "\uf0a8": "□", "\uf06f": "□"})
# Some PDFs store a kanji under the code of its radical (U+2F64 is drawn exactly like 用).
# The reader sees the same sign, so both are compared as the kanji. The standard table gives
# the old forms of two of them; Japanese fonts draw 戸 and 黒.
RADICALS = {chr(c): unicodedata.normalize("NFKC", chr(c)) for c in range(0x2F00, 0x2FD6)}
RADICALS.update({"\u2f3e": "戸", "\u2fca": "黒", "\u2ec1": "虎", "\u2ec4": "西", "\u2ed1": "長", "\u2ed8": "青",
                 "\u2edd": "食", "\u2ee9": "黄", "\u2eeb": "斉", "\u2eed": "歯", "\u2eef": "竜", "\u2ef2": "亀",
                 "\u2ea0": "民", "\u2e9f": "母", "\u2ee4": "鬼"})
BULLETS.update(str.maketrans(RADICALS))


def _fail(message):
    raise ValueError(message)


def _keep(line, ignore):
    text = line.strip()
    return bool(text) and text not in ignore


def page_lines(page):
    """(box, text, size, color) of every line of a PyMuPDF page that has text."""
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"])
            if SPACE.sub("", text):
                yield line["bbox"], text, max(s["size"] for s in line["spans"]), line["spans"][0]["color"]


def page_numbers(page):
    """Lines that are only a page number: in the margin and alone at their height.

    The number of a footnote or in a table stays.
    Of several at the foot only the lowest is the page number, at the head the highest.
    """
    lines = [(box, text) for box, text, _, _ in page_lines(page)]
    found = []
    for box, text in lines:
        middle = (box[1] + box[3]) / 2
        if PAGE_NUMBER.fullmatch(text.strip()) and sum(o[1] <= middle <= o[3] for o, _ in lines) == 1:
            found.append((box, SPACE.sub("", text)))
    head = [f for f in found if f[0][3] < page.rect.height * 0.08]
    # A word processor's own footer can begin at 89 % of the height: there a number counts
    # only when nothing at all stands below it.
    lowest = max((box[3] for box, _ in lines), default=0)
    foot = [f for f in found if f[0][1] > page.rect.height * (0.88 if f[0][3] >= lowest else 0.9)]
    ends = ([min(head, key=lambda f: f[0][1])] if head else []) + ([max(foot, key=lambda f: f[0][3])] if foot else [])
    return Counter(text for _, text in ends)


def without_numbers(lines, numbers):
    """The lines of one page with its page number emptied, taken from the end of the page."""
    lines, left = list(lines), Counter(numbers)
    for i in range(len(lines) - 1, -1, -1):
        if left[SPACE.sub("", lines[i])] > 0 and lines[i].strip():
            left[SPACE.sub("", lines[i])] -= 1
            lines[i] = ""
    return lines


def running_text(path, ignore=(), raw=False):
    """The PDF's text in reading order, page furniture removed.

    raw keeps the order of the PDF content and every hyphen; the default order
    joins a word split at a line end and drops its hyphen (e-mail -> email).
    """
    result = subprocess.run(
        ["pdftotext", *(["-raw"] if raw else []), str(path), "-"], check=True, capture_output=True, timeout=120
    )
    pymupdf = load_pymupdf()  # knows where on the page a number stands

    with pymupdf.open(path) as doc:
        numbers = [page_numbers(page) for page in doc]
    pages = result.stdout.decode("utf-8").split("\f")
    text = "\n".join(
        line
        for page, number in zip(pages, numbers)
        for line in without_numbers(page.splitlines(), number)
        if _keep(line, ignore)
    )
    if not SPACE.sub("", text):
        _fail(
            f"{path.name}: no text layer (image-only PDF); ask for a text PDF, do not retype or OCR it"
        )
    return text


def picture_pages(path, width=150, height=80):
    """Pages with a picture big enough to carry words (pdfimages, pixels)."""
    result = subprocess.run(
        ["pdfimages", "-list", str(path)], capture_output=True, text=True, check=True
    )
    rows = [line.split() for line in result.stdout.splitlines()[2:]]
    return sorted({int(r[0]) for r in rows if int(r[3]) >= width and int(r[4]) >= height})


def visual_only(page, text):
    """Whether a page has visible content but no readable text."""
    return not text and bool(page.get_images() or page.get_drawings())


def pages_for_review(path):
    """One-based pages whose pictures or drawings need a person to check."""
    pages = set(picture_pages(path))
    with load_pymupdf().open(path) as document:
        pages.update(
            n
            for n, page in enumerate(document, 1)
            if visual_only(page, SPACE.sub("", page.get_text()))
        )
    return sorted(pages)


def _tables(page):
    """Line-ruled tables only. PyMuPDF 2.x by default also gates them through
    its layout model, which drops a one-row continuation table on the next page
    and splits columns; 1.x has no such gate and rejects the keyword."""
    try:
        return page.find_tables(use_layout=False).tables
    except TypeError:
        return page.find_tables().tables


def column_text(path, column, ignore=()):
    """Text of the table column headed `column`, cell by cell, in document order.

    PyMuPDF's table detection gives only the cell rectangles; each cell's text
    is then read from the text layer inside that rectangle in reading order
    (page.get_text clip=...), because table.extract() rebuilds text and can
    reorder characters or drop underscores. The header row names the column; later tables with the same
    number of columns continue it across pages (their first row is data).
    """
    pymupdf = load_pymupdf()

    label = SPACE.sub("", column)
    index, width, parts = None, None, []
    with pymupdf.open(path) as doc:
        for page in doc:
            for table in _tables(page):
                names = [SPACE.sub("", n or "") for n in table.header.names]
                rows = [row.cells for row in table.rows]
                if label in names:
                    index, width = names.index(label), len(names)
                elif index is None or len(names) != width:
                    continue
                for cells in rows:
                    rect = cells[index] if index < len(cells) else None
                    if rect is None:
                        continue
                    text = page.get_text("text", clip=pymupdf.Rect(rect), sort=True)
                    if SPACE.sub("", text) == label:
                        continue  # the header cell itself
                    lines = [l for l in text.splitlines() if _keep(l, ignore)]
                    if lines:
                        parts.append("\n".join(lines))
    if index is None:
        _fail(f"{path.name}: table column {column!r} not found")
    return "\n".join(parts)
