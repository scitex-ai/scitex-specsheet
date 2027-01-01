"""Locate excerpt parts in source PDFs and retain their Clew references."""

import json
import math
import re
from base64 import b64encode
from contextlib import ExitStack
from functools import lru_cache

from .._pdf import load_pymupdf
from ..source import BULLETS, SPACE
from ..storage import english_name
from ._case import REFERENCES as REFERENCES
from ._case import require
from ._matching_lists import prepare_lists
from ._pdf_mark import digit_gaps, preview_image, preview_markers
from ._table import row_keys
from .columns import configured_columns

LIST_MARKER = re.compile(r"(?m)^[ \t\u3000]*(?:・|-[ \t]+)")
INLINE_LIST_MARKER = re.compile(r"・|(?<!\S)-[ \t]+")


def clew_functions():
    try:
        from scitex_clew import capture_source_references, verify_source_references
    except ImportError as error:
        raise ValueError(
            "PDF excerpts need scitex-clew. Run: "
            "python -m pip install 'scitex-specsheet[excerpts]'"
        ) from error
    return capture_source_references, verify_source_references


def excerpt_parts(case):
    for row, key in zip(case["rows"], row_keys(case["rows"])):
        ref = row["ref"]
        excerpts = row.get("excerpts", [])
        require(isinstance(excerpts, list), f"{ref}: excerpts must be a list")
        for excerpt in excerpts:
            require(isinstance(excerpt, dict), f"{ref}: excerpt must be an object")
            name = excerpt.get("document")
            where = f"{ref}, {name}"
            require(
                english_name(name) and name.lower().endswith(".pdf"),
                f"{where}: use a PDF filename in src/",
            )
            require(
                excerpt.get("column") in ("spec", "proposal"),
                f"{where}: use spec or proposal",
            )
            parts = excerpt.get("parts")
            require(
                isinstance(parts, list) and parts, f"{where}: specify excerpt parts"
            )
            for part in parts:
                page = part.get("page") if isinstance(part, dict) else None
                require(
                    type(page) is int and page > 0,
                    f"{where}: page must be a positive integer",
                )
            yield key, ref, excerpt


def page_lines(page, pdf):
    """Return the characters of each line, in the order a reader sees the page."""
    flags = pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
    blocks = page.get_text("rawdict", flags=flags, sort=True)["blocks"]
    if page.rotation:
        # PyMuPDF sorts by the coordinates of the page before its rotation.
        seen = [pdf.Rect(block["bbox"]) * page.rotation_matrix for block in blocks]
        order = sorted(range(len(blocks)), key=lambda i: (seen[i].y1, seen[i].x0))
        blocks = [blocks[i] for i in order]
    return [
        [char for span in line["spans"] for char in span["chars"]]
        for block in blocks
        for line in block.get("lines", ())
    ]


def page_characters(page, pdf):
    """Return non-whitespace text, a rectangle for each character, and digit gaps."""
    characters, boxes, raw = [], [], []
    for line in page_lines(page, pdf):
        for char in line:
            raw.append(char["c"])
            letters = SPACE.sub("", char["c"])
            characters.append(letters)
            boxes.extend([char["bbox"]] * len(letters))
        raw.append("\n")
    return "".join(characters), boxes, digit_gaps("".join(raw))


def box_text(page, pdf, bounds):
    """Return the text inside a box given in points of the unrotated page."""
    if not page.rotation:
        return page.get_text("text", clip=bounds, sort=True)
    left, top, right, bottom = bounds
    return "\n".join(
        "".join(
            char["c"]
            for char in line
            if left <= (char["bbox"][0] + char["bbox"][2]) / 2 <= right
            and top <= (char["bbox"][1] + char["bbox"][3]) / 2 <= bottom
        )
        for line in page_lines(page, pdf)
    )


def locate_box(page, pdf, part, where, read_page, read_box):
    quote = part.get("quote")
    require(isinstance(quote, str) and quote.strip(), f"{where}: quote must be text")
    gaps = digit_gaps(quote)
    quote = SPACE.sub("", quote)
    printed = part.get("printed_page")
    require(
        "printed_page" not in part
        or (type(printed) is int and printed > 0)
        or (isinstance(printed, str) and printed.strip()),
        f"{where}: printed_page must be a positive page number or a label",
    )
    require(
        not ("bbox" in part and "occurrence" in part),
        f"{where}: choose either occurrence or bbox",
    )
    text, boxes, page_gaps = read_page(page, pdf)
    if "bbox" in part:
        bounds = part["bbox"]
        require(
            isinstance(bounds, list)
            and len(bounds) == 4
            and all(type(v) in (float, int) and math.isfinite(v) for v in bounds),
            f"{where}: bbox needs four coordinates in points",
        )
        rect = pdf.Rect(bounds)
        require(
            not rect.is_empty and rect in (page.rect * page.derotation_matrix),
            f"{where}: bbox must be inside the PDF page",
        )
        inside = read_box(page, pdf, tuple(bounds))
        require(
            not text or (SPACE.sub("", inside) == quote and digit_gaps(inside) == gaps),
            f"{where}: text inside bbox does not equal the quote",
        )
        return rect, bool(text), None
    require(text, f"{where}: this page has no text; a scanned page needs bbox")
    hits = [
        m.start()
        for m in re.finditer(f"(?={re.escape(quote)})", text)
        if {g - m.start() for g in page_gaps if 0 < g - m.start() < len(quote)} == gaps
    ]
    index = part.get("occurrence", 1)
    require(
        type(index) is int and index > 0,
        f"{where}: occurrence must be a positive integer",
    )
    require(hits, f"{where}: quote not found")
    require(
        len(hits) == 1 or "occurrence" in part,
        f"{where}: quote occurs {len(hits)} times; set occurrence or bbox",
    )
    require(index <= len(hits), f"{where}: occurrence {index} was not found")
    start = hits[index - 1]
    rect = pdf.Rect()
    for box in boxes[start : start + len(quote)]:
        rect |= pdf.Rect(box)
    return rect, True, start


def verify_previous(src, contexts, verify):
    path = src / REFERENCES
    require(not path.is_symlink(), f"linked source: {REFERENCES}")
    if not path.exists():
        return {}
    recovery = f"Delete {path} to accept a change, then build again."
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError) as error:
        raise ValueError(
            f"{path}: expected a list of PDF references. {recovery}"
        ) from error
    require(
        isinstance(records, list) and all(is_reference(record) for record in records),
        f"{path}: expected a list of PDF reference records. {recovery}",
    )
    require(records, f"{path}: missing previous PDF references. {recovery}")
    active = [r for r in records if r["artifact"]["path"] in contexts]
    try:
        verified = verify(active, root=src)
    except ValueError as error:
        raise ValueError(f"{path}: {error} {recovery}") from error
    digests = {}
    for record in verified:
        artifact = record["artifact"]
        name = artifact["path"]
        require(
            record["status"] == "verified",
            f"{contexts[name]}: source PDF changed or is missing since the previous build. {recovery}",
        )
        digests[name] = artifact["sha256"]
    return digests


def is_reference(record):
    if not isinstance(record, dict) or set(record) != {"artifact", "selector"}:
        return False
    artifact, selector = record["artifact"], record["selector"]
    return (
        isinstance(artifact, dict)
        and set(artifact) == {"path", "sha256"}
        and isinstance(artifact["path"], str)
        and english_name(artifact["path"])
        and artifact["path"].lower().endswith(".pdf")
        and isinstance(artifact["sha256"], str)
        and re.fullmatch(r"[0-9a-fA-F]{64}", artifact["sha256"]) is not None
        and isinstance(selector, dict)
        and set(selector) == {"kind", "page", "bbox", "unit", "origin"}
    )


def read_part(
    page,
    pdf,
    part,
    where,
    cutout,
    *,
    mark=False,
    private_mark=False,
    read_page=page_characters,
    read_box=box_text,
    read_lines=page_lines,
    read_picture=preview_image,
):
    box, checked, start = locate_box(page, pdf, part, where, read_page, read_box)
    result = {k: part[k] for k in ("page", "printed_page", "quote") if k in part}
    result["checked"] = checked
    if mark:
        require(checked, f"{where}: a PDF mark needs a page with text to check")
        marks = preview_markers(
            page, pdf, read_lines(page, pdf), box, start, part["quote"], where
        )
        result["only"] = private_mark
        if not private_mark:
            result["marks"] = marks
            result["picture"] = read_picture(page)
    if cutout and (not mark or private_mark):
        padding = pdf.Rect(-3, -3, 3, 3)
        clip = ((box + padding) * page.rotation_matrix) & page.rect
        if private_mark and clip == page.rect:
            clip = box * page.rotation_matrix
            require(
                clip != page.rect,
                f"{where}: a private cut-out cannot cover the whole page",
            )
        scale = min(2, 1400 / max(clip.width, clip.height))
        image = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip)
        result["picture"] = b64encode(image.tobytes("png")).decode("ascii")
        result["paper_size"] = (clip.width, clip.height)
    return result, {
        "kind": "spatial",
        "page": part["page"],
        "bbox": list(box),
        "unit": "point",
        "origin": "top-left",
    }


def prepare_excerpts(case, src, *, on_new_source=None):
    """Prepare excerpts and optionally report PDFs without a saved reference."""
    entries = list(excerpt_parts(case))
    if not entries:
        return {}, [], set()
    columns = configured_columns(case, src)
    if columns:
        shown = {column["key"] for column in columns}
        for _, ref, excerpt in entries:
            require(
                excerpt["column"] in shown,
                f"{ref}, {excerpt['document']}: column {excerpt['column']!r} is not in columns",
            )
    capture, verify = clew_functions()
    pdf = load_pymupdf()
    documents = case.get("documents", {})
    require(isinstance(documents, dict), "documents must be an object")
    contexts = {}
    for key, ref, excerpt in entries:
        name = excerpt["document"]
        contexts.setdefault(name, f"{ref}, {name}, page {excerpt['parts'][0]['page']}")
    for name, where in contexts.items():
        path = src / name
        require(
            path.is_file() and not path.is_symlink(),
            f"{where}: missing or linked source PDF",
        )
        settings = documents.get(name, {})
        cutout = settings.get("cutout", False) if isinstance(settings, dict) else None
        require(cutout != "shown", f'{where}: use "cutout": true instead of "shown"')
        require(
            type(cutout) is bool or cutout == "mark",
            f'{where}: cutout must be true, false or "mark"',
        )
        require(
            cutout != "mark" or type(settings.get("share", False)) is bool,
            f"{where}: document share must be true or false",
        )
        require(
            type(settings.get("show_quote", True)) is bool,
            f"{where}: document show_quote must be true or false",
        )
        label = settings.get("label", name)
        require(
            isinstance(label, str) and label.strip(), f"{where}: label must be text"
        )
    previous = verify_previous(src, contexts, verify)
    normalized, matching = prepare_lists(case, columns)
    rows = {
        key: (row, matching.get(index))
        for index, (key, row) in enumerate(
            zip(row_keys(normalized["rows"]), normalized["rows"])
        )
    }
    with ExitStack() as stack:
        opened = {name: stack.enter_context(pdf.open(src / name)) for name in contexts}
        rendered, references, images = render_parts(
            entries, rows, documents, previous, opened, pdf
        )
    try:
        captured = capture(references, root=src)
    except (OSError, ValueError) as error:
        raise ValueError(f"{'; '.join(contexts.values())}: {error}") from error
    if on_new_source is not None:
        for name in sorted(contexts.keys() - previous.keys()):
            on_new_source(name)
    return rendered, captured, images


def _cell_words(text):
    return SPACE.sub("", LIST_MARKER.sub("", text))


def _missing_quote(quote, cell, where, column):
    message = (
        f"{where}: show_quote is false but the quote is missing from the {column} cell"
    )
    without_markers = SPACE.sub("", INLINE_LIST_MARKER.sub("", quote))
    if without_markers and without_markers in cell:
        message += "; write the quote with the same line breaks as the cell"
    return ValueError(message)


def render_parts(entries, rows, documents, previous, opened, pdf):
    @lru_cache(maxsize=32)
    def load_page(name, number):
        return opened[name][number - 1]

    read_page = lru_cache(maxsize=32)(page_characters)
    read_box = lru_cache(maxsize=128)(box_text)
    read_lines = lru_cache(maxsize=32)(page_lines)
    read_picture = lru_cache(maxsize=8)(preview_image)
    rendered, references, images = {}, [], set()
    for key, ref, excerpt in entries:
        name = excerpt["document"]
        settings = documents.get(name, {})
        row, aligned = rows[key]
        column = excerpt["column"]
        row_show = row.get("show_quote", True)
        require(
            type(row_show) is bool,
            f"{ref}, {name}: row show_quote must be true or false",
        )
        show_quote = row_show and settings.get("show_quote", True)
        cutout = settings.get("cutout", False)
        mark = cutout == "mark"
        private_mark = mark and settings.get("share") is not True
        if not show_quote:
            cell = (
                "\n".join(aligned)
                if column == "proposal" and aligned
                else row.get(column, "").translate(BULLETS)
            )
            cell = _cell_words(cell)
        if cutout:
            images.add(name)
        artifact = {"path": name}
        if name in previous:
            artifact["sha256"] = previous[name]
        parts = []
        for part in excerpt["parts"]:
            page = part["page"]
            where = f"{ref}, {name}, page {page}"
            require(
                page <= opened[name].page_count, f"{where}: page is outside this PDF"
            )
            display, selector = read_part(
                load_page(name, page),
                pdf,
                part,
                where,
                cutout,
                mark=mark,
                private_mark=private_mark,
                read_page=read_page,
                read_box=read_box,
                read_lines=read_lines,
                read_picture=read_picture,
            )
            if not show_quote and _cell_words(display["quote"]) not in cell:
                raise _missing_quote(display["quote"], cell, where, column)
            parts.append(display)
            references.append({"artifact": artifact, "selector": selector})
        rendered.setdefault(key, []).append(
            {
                **excerpt,
                "label": settings.get("label", name),
                "show_quote": show_quote and not mark,
                "parts": parts,
            }
        )
    return rendered, references, images
