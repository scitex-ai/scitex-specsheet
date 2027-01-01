import pymupdf
import pytest
import test_render_agreed
from test_columns import sheet

from scitex_specsheet.pages.render import outputs

browser_page = test_render_agreed.browser_page


@pytest.fixture
def credit_page(tmp_path, browser_page):
    case = sheet()
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.goto((tmp_path / "index.html").as_uri())
    return browser_page


@pytest.mark.parametrize("width", [1_440, 1_280, 390])
def test_credit_is_below_the_sheet(credit_page, tmp_path, width):
    # Arrange
    credit_page.set_viewport_size({"width": width, "height": 850})
    credit = credit_page.locator(".sheetCredit")

    # Act
    credit.scroll_into_view_if_needed()
    credit_page.screenshot(path=str(tmp_path / f"credit-{width}.png"))
    box = credit.bounding_box()
    main = credit_page.locator("main").bounding_box()

    # Assert
    assert (
        box["y"] >= main["y"] + main["height"] and 0 <= box["x"] <= width - box["width"]
    )


def test_credit_stays_outside_fullscreen_film(credit_page, tmp_path):
    # Arrange
    credit = credit_page.locator(".sheetCredit")

    # Act
    credit_page.locator("video").evaluate(
        "(video) => video.parentElement.requestFullscreen()"
    )
    credit_page.screenshot(path=str(tmp_path / "credit-fullscreen.png"))
    covered = credit.evaluate("(credit) => document.fullscreenElement.contains(credit)")

    # Assert
    assert not covered


def test_credit_prints_once_as_plain_text(credit_page, tmp_path):
    # Arrange
    address = "https://github.com/scitex-ai/scitex-specsheet"

    # Act
    pdf = tmp_path / "credit.pdf"
    credit_page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
    with pymupdf.open(pdf) as document:
        printed = "\n".join(page.get_text(sort=True) for page in document)

    # Assert
    assert (
        printed.count("By SciTeX SpecSheet"),
        printed.rstrip().endswith(address),
    ) == (1, True), repr(printed[-300:])
