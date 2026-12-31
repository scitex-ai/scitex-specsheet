"""Measure the reader view and actual paper output of a built sheet."""

import math
import re
from contextlib import contextmanager
from pathlib import Path

from .._pdf import load_pymupdf
from ..storage import PROJECT_DIR
from . import play, project
from ._case import require

GEOMETRY = Path(__file__).with_name("templates") / "look.js"
MARK = "https://example.invalid/sheet-look/"
ROW_MARK = re.compile(r"r(\d+)-(top|bottom)$")
MARKUP = """prefix => {
  function marker(name, style) {
    const a = document.createElement("a");
    a.href = prefix + name;
    a.style.cssText = "width:2px!important;height:2px!important;opacity:.01;"
      + "background:white!important;border:0!important;padding:0!important;margin:0!important;" + style;
    return a;
  }
  document.body.append(marker("top", "position:fixed!important;top:0;left:0"));
  document.body.append(marker("bottom", "position:fixed!important;bottom:0;right:0"));
  for (const [i,row] of [...document.querySelectorAll("article")].entries()) {
    row.style.position = "relative";
    for (const edge of ["top", "bottom"]) {
      row.append(marker("r" + (i+1) + "-" + edge, "position:absolute!important;left:0;" + edge + ":0"));
    }
  }
}"""


def _minimum(folder):
    if folder.parts[-3:] == (*PROJECT_DIR.parts, "page"):
        config = folder.parent / "config.yaml"
    else:
        config = folder / "src/config.yaml"
    options = project._config(config).get("look", {})
    require(isinstance(options, dict), "config.yaml look must be a mapping")
    points = options.get("min_points", 6)
    require(
        type(points) in (int, float) and math.isfinite(points) and points > 0,
        "config.yaml look.min_points must be a positive number",
    )
    return points


def _excerpts(text):
    return " ".join(text.split())[:70] or "text"


def _format(where, kind, row, text):
    reference = f"row {row}" if row else "page heading"
    return f"{where}, {reference}: {kind} ({_excerpts(text)})"


def _overlap(fragments):
    """Find strongly overlapping rectangles from different text runs."""
    active = []
    for identifier, rectangle, value in sorted(fragments, key=lambda item: item[1].y0):
        active = [item for item in active if item[1].y1 > rectangle.y0]
        for other_id, other, _ in active:
            if (
                identifier == other_id
                or rectangle.x0 >= other.x1
                or rectangle.x1 <= other.x0
            ):
                continue
            if (rectangle & other).get_area() > min(
                rectangle.get_area(), other.get_area()
            ) * 0.4:
                yield rectangle, value
                break
        active.append((identifier, rectangle, value))


def _markers(pdf):
    pymupdf = load_pymupdf()
    rows, bounds = {}, {}
    for number, page in enumerate(pdf, 1):
        corners = {}
        for link in page.get_links():
            uri = link.get("uri", "")
            if not uri.startswith(MARK):
                continue
            marker = uri[len(MARK) :]
            rect = link["from"]
            match = ROW_MARK.fullmatch(marker)
            if match:
                rows.setdefault(int(match[1]), {})[match[2]] = (number, rect.y0)
            elif marker in {"top", "bottom"}:
                corners[marker] = rect
        if {"top", "bottom"} <= corners.keys():
            top, bottom = corners["top"], corners["bottom"]
            bounds[number] = pymupdf.Rect(top.x0, top.y0, bottom.x1, bottom.y1)
    return rows, bounds


def _row_at(rows, page, y):
    locations = []
    for row, marker in rows.items():
        start = marker.get("top")
        end = marker.get("bottom")
        if not start or not end or page < start[0] or page > end[0]:
            continue
        if (page != start[0] or start[1] <= y + 1) and (
            page != end[0] or y <= end[1] + 3
        ):
            locations.append(row)
    return max(locations, default=0)


def _paper_findings(pdf, rows, points):
    pymupdf = load_pymupdf()
    small = {}
    for number, page in enumerate(pdf, 1):
        where = f"page {number}"
        for block in page.get_text("dict", clip=pymupdf.INFINITE_RECT())["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if not span["text"].strip():
                        continue
                    rect = pymupdf.Rect(span["bbox"])
                    row = _row_at(rows, number, rect.y0)
                    if span["size"] + 0.01 < points:
                        # Headings outside a row are grouped by page.
                        key = (row, 0 if row else number)
                        size, first_page, first_words = small.get(
                            key, (span["size"], where, span["text"])
                        )
                        small[key] = (min(size, span["size"]), first_page, first_words)
                    if (
                        rect.x0 < page.rect.x0 - 1
                        or rect.x1 > page.rect.x1 + 1
                        or rect.y0 < page.rect.y0 - 1
                        or rect.y1 > page.rect.y1 + 1
                    ):
                        yield _format(
                            where, "text cut off at the page edge", row, span["text"]
                        )
        fragments = (
            (trace["seqno"], pymupdf.Rect(rect), chr(code))
            for trace in page.get_texttrace()
            if trace["type"] != 3 and trace.get("opacity", 1) > 0
            for code, _, _, rect in trace["chars"]
            if 0 < code < 0x110000 and not chr(code).isspace()
        )
        reported = set()
        for rect, glyph in _overlap(fragments):
            row = _row_at(rows, number, rect.y0)
            if row not in reported:
                for block in page.get_text("blocks"):
                    if block[1] <= rect.y0 <= block[3]:
                        glyph = block[4]
                        break
                yield _format(where, "text overlaps", row, glyph)
                reported.add(row)
    for (row, _), (size, where, first_words) in small.items():
        yield _format(
            where, f"smallest letters measure {size:.2f} points", row, first_words
        )


@contextmanager
def _page(browser, folder, width):
    error_type = play._playwright_api().Error

    context = browser.new_context(
        offline=True, viewport={"width": width, "height": 950}
    )
    errors = []
    page = context.new_page()

    def guard(route):
        from urllib.parse import unquote, urlsplit

        parts = urlsplit(route.request.url)
        if parts.scheme in {"data", "blob", "about"} or (
            parts.scheme == "file"
            and not parts.netloc
            and Path(unquote(parts.path)).resolve().is_relative_to(folder)
        ):
            route.continue_()
        else:
            errors.append(
                "the page requested a network resource or a file outside the sheet"
            )
            route.abort()

    context.route("**/*", guard)
    context.route_web_socket(
        "**/*",
        lambda socket: (
            errors.append("the page requested a network connection"),
            socket.close(),
        ),
    )
    page.on("pageerror", lambda _: errors.append("the browser reported a page error"))
    try:
        page.goto((folder / "index.html").as_uri(), wait_until="load", timeout=10000)
        yield page
        require(not errors, errors[0] if errors else "")
    except error_type as error:
        raise ValueError(
            f"{width}px: Chromium could not render or print the sheet."
        ) from error
    finally:
        context.close()


def check(folder):
    pymupdf = load_pymupdf()
    folder = folder.resolve()
    findings = []
    points = _minimum(folder)
    script = GEOMETRY.read_text(encoding="utf-8")
    with play.browser_session() as browser:
        with _page(browser, folder, 1440) as page:
            options = {
                "format": "A4",
                "prefer_css_page_size": True,
                "print_background": True,
            }
            actual = page.pdf(**options)
            page.evaluate(MARKUP, MARK)
            diagnostic = page.pdf(**options)
        with pymupdf.open(stream=diagnostic) as marked_pdf:
            rows, bounds = _markers(marked_pdf)
        with pymupdf.open(stream=actual) as pdf:
            findings.extend(_paper_findings(pdf, rows, points))
            area = bounds.get(1, pdf[0].rect)
        paper_width = max(1, round(area.width / 0.75))
        with _page(browser, folder, paper_width) as page:
            page.emulate_media(media="print")
            measure = page.evaluate(script, {"paper": True})
        for report in measure["findings"]:
            row = report["row"]
            number = rows.get(row, {}).get("top", (1, 0))[0]
            findings.append(
                _format(f"page {number}", report["kind"], row, report["text"])
            )
        for row, measure_row in enumerate(measure["rows"], 1):
            marker = rows.get(row, {})
            start, stop = marker.get("top"), marker.get("bottom")
            if start and stop and start[0] != stop[0]:
                if (
                    measure_row["height"] * 0.75
                    <= bounds.get(start[0], area).height + 2
                ):
                    findings.append(
                        _format(
                            f"page {start[0]}",
                            "page break inside a row that fits",
                            row,
                            measure_row["text"],
                        )
                    )
        for width in play.WIDTHS:
            with _page(browser, folder, width) as page:
                measure = page.evaluate(script, {"paper": False})
            for report in measure["findings"]:
                findings.append(
                    _format(
                        f"screen {width}px",
                        report["kind"],
                        report["row"],
                        report["text"],
                    )
                )
            fragments = (
                (item["id"], pymupdf.Rect(item["coords"]), item)
                for item in measure["fragments"]
            )
            for _, item in _overlap(fragments):
                findings.append(
                    _format(
                        f"screen {width}px", "text overlaps", item["row"], item["text"]
                    )
                )
    return list(dict.fromkeys(findings))
