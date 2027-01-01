"""Verified line highlights and the controls that open a PDF preview."""

import json
import re
from base64 import b64encode
from html import escape

from ..source import SPACE
from ._case import require, say


def digit_gaps(text):
    """Places, counted without whitespace, where whitespace separates two digits."""
    return {
        len(SPACE.sub("", text[: m.end()])) for m in re.finditer(r"\d(?=\s+\d)", text)
    }


def center_in(char, bounds):
    x0, y0, x1, y1 = char["bbox"]
    return (
        bounds.x0 <= (x0 + x1) / 2 <= bounds.x1
        and bounds.y0 <= (y0 + y1) / 2 <= bounds.y1
    )


def selected_characters(lines, bounds, start, quote):
    if start is None:
        for line in lines:
            yield [char for char in line if center_in(char, bounds)]
        return
    end = start + len(SPACE.sub("", quote))
    offset = 0
    for line in lines:
        selected = []
        for char in line:
            next_offset = offset + len(SPACE.sub("", char["c"]))
            if next_offset > start and offset < end:
                selected.append(char)
            offset = next_offset
        yield selected
        if offset >= end:
            break


def preview_markers(page, pdf, lines, bounds, start, quote, where):
    """Verify the words in the actual marker rectangles and normalize to the image."""
    visible = page.rect
    unrotated = visible * page.derotation_matrix
    markers = []
    for line in selected_characters(lines, bounds, start, quote):
        marker = pdf.Rect()
        for char in line:
            if not SPACE.fullmatch(char["c"]):
                marker |= pdf.Rect(char["bbox"])
        marker &= unrotated
        if not marker.is_empty:
            markers.append(marker)
    inside = "\n".join(
        "".join(
            char["c"] for char in line if any(center_in(char, box) for box in markers)
        )
        for line in lines
    )
    require(
        markers
        and SPACE.sub("", inside) == SPACE.sub("", quote)
        and digit_gaps(inside) == digit_gaps(quote),
        f"{where}: text inside PDF page markers does not equal the quote",
    )
    return [
        (
            (box.x0 - visible.x0) / visible.width,
            (box.y0 - visible.y0) / visible.height,
            box.width / visible.width,
            box.height / visible.height,
        )
        for box in (marker * page.rotation_matrix for marker in markers)
    ]


def preview_image(page):
    """Rasterize a shareable page in its displayed orientation."""
    picture = page.get_pixmap(dpi=100)
    return b64encode(picture.tobytes("png")).decode("ascii")


def mark_buttons(excerpts, lang, column):
    """Place one button for each part in the head of its own column."""
    buttons = []
    for excerpt in excerpts:
        if excerpt["column"] != column:
            continue
        name = excerpt["label"]
        for part in excerpt["parts"]:
            if "only" not in part:
                continue
            page = part["page"]
            printed = part.get("printed_page", page)
            alt = say(
                lang, f"元の PDF（{name}）の {page} ページ", f"{name}, PDF page {page}"
            )
            data = {
                "src": "data:image/png;base64," + part["picture"],
                "name": name,
                "page": page,
                "only": part["only"],
            }
            if "marks" in part:
                data["marks"] = part["marks"]
            payload = escape(json.dumps([data], ensure_ascii=False), quote=True)
            icon = (
                '<svg viewBox="0 0 10 13" aria-hidden="true">'
                '<path d="M1 1h5l3 3v8H1zM6 1v3h3M3 7h4M3 9h4"/></svg>'
            )
            buttons.append(
                f'<button type="button" class="paperOpen" aria-label="{escape(alt)}" '
                f'data-paper="{payload}">{icon}{escape(str(printed))}</button>'
            )
    return "".join(buttons)


def has_pdf_marks(excerpts):
    """Load the panel only for a page containing mark controls."""
    return any(
        "only" in part
        for row in excerpts.values()
        for excerpt in row
        for part in excerpt["parts"]
    )
