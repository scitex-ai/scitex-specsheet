"""PDF marks in the table head, using only invented source pages."""

import json
import re
from html import unescape

import pytest
import test_excerpts

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.excerpts import prepare_excerpts
from scitex_specsheet.pages.render import outputs

browser_page = test_excerpts.browser_page
source = test_excerpts.source


def write_view(case, src):
    excerpts, _, _ = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, src=src, excerpts=excerpts).items():
        (src.parent / name).write_bytes(data)
    return (src.parent / "index.html").as_uri()


@pytest.fixture
def landscape_view(source):
    case, src = source
    paper = src / "landscape.pdf"
    with load_pymupdf().open() as pdf:
        first = pdf.new_page(width=842, height=595)
        first.insert_text((40, 60), "Green light")
        first.insert_text((40, 82), "Turn the dial")
        pdf.new_page().insert_text((40, 60), "Read the gauge")
        pdf.save(paper)
    case["rows"][0]["spec"] = "Green light\nTurn the dial\nRead the gauge"
    excerpt = case["rows"][0]["excerpts"][0]
    excerpt["document"] = paper.name
    excerpt["parts"] = [
        {"page": 1, "quote": "Green light\nTurn the dial"},
        {"page": 2, "quote": "Read the gauge"},
    ]
    case["documents"] = {paper.name: {"cutout": "mark", "share": True}}
    yield case, src


def test_shared_mark_has_an_independent_highlight_for_each_line(landscape_view):
    # Arrange
    case, src = landscape_view

    # Act
    write_view(case, src)
    html = (src.parent / "index.html").read_text(encoding="utf-8")
    encoded = re.findall(r'data-paper="([^"]+)"', html)
    paper = [json.loads(unescape(mark))[0] for mark in encoded]

    # Assert
    assert [len(part["marks"]) for part in paper] == [2, 1]


@pytest.mark.parametrize(
    "width, language, name",
    [
        (1440, "en", "landscape.pdf, PDF page 1"),
        (390, "ja", "元の PDF（landscape.pdf）の 1 ページ"),
    ],
)
def test_keyboard_opens_landscape_page(
    landscape_view, browser_page, tmp_path, width, language, name
):
    # Arrange
    case, src = landscape_view
    case["lang"] = language
    browser_page.set_viewport_size({"width": width, "height": 900})
    browser_page.goto(write_view(case, src))

    # Act
    browser_page.locator(".cellHead .paperOpen").first.focus()
    browser_page.keyboard.press("Enter")
    image = browser_page.locator("#paper[open] img")
    size = image.evaluate(
        "async img => {await img.decode(); return [img.naturalWidth, img.naturalHeight]}"
    )
    browser_page.screenshot(path=tmp_path / f"pdf-mark-{width}.png")

    # Assert
    assert image.get_attribute("alt") == name and size[0] > size[1]


def test_second_mark_opens_second_page_and_escape_returns_to_mark(
    landscape_view, browser_page
):
    # Arrange
    case, src = landscape_view
    browser_page.goto(write_view(case, src))
    second = browser_page.locator(".cellHead .paperOpen").nth(1)

    # Act
    second.focus()
    browser_page.keyboard.press("Space")
    name = browser_page.locator("#paper[open] img").get_attribute("alt")
    browser_page.keyboard.press("Escape")

    # Assert
    assert (
        name,
        browser_page.locator("#paper[open]").count(),
        second.evaluate("button => button === document.activeElement"),
    ) == ("landscape.pdf, PDF page 2", 0, True)


def test_only_the_mark_shows_a_preview_and_print_hides_it(
    landscape_view, browser_page, tmp_path
):
    # Arrange
    case, src = landscape_view
    browser_page.set_viewport_size({"width": 1440, "height": 900})
    browser_page.goto(write_view(case, src))
    row = browser_page.locator("article").first
    tip = browser_page.locator("#peek")
    first = row.locator(".cellHead .paperOpen").first

    # Act
    row.locator('[data-column="spec"] p').first.hover()
    over_words = tip.is_visible()
    first.hover()
    tip.wait_for(state="visible")
    browser_page.screenshot(path=tmp_path / "pdf-mark-preview.png")
    browser_page.emulate_media(media="print")
    visible_in_print = first.is_visible() or tip.is_visible()

    # Assert
    assert (over_words, visible_in_print) == (False, False)


def test_private_mark_opens_only_the_cut(source, browser_page):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": "mark"}}
    browser_page.goto(write_view(case, src))
    first = browser_page.locator(".cellHead .paperOpen").first

    # Act
    first.click()
    height = browser_page.locator("#paper[open] img").evaluate(
        "async img => {await img.decode(); return img.naturalHeight}"
    )

    # Assert
    assert height < 100


def test_mark_buttons_follow_physical_page_order():
    # Arrange
    from scitex_specsheet.pages._pdf_mark import mark_buttons

    excerpts = [
        {"column": "spec", "label": "Manual", "parts": [
            {"page": 2, "picture": "AA==", "only": True},
            {"page": 1, "picture": "AA==", "only": True},
        ]},
    ]

    # Act
    html = mark_buttons(excerpts, "en", "spec")

    # Assert
    assert re.findall(r"PDF page (\d+)", html) == ["1", "2"]
