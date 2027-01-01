import pytest
from playwright.sync_api import expect

from scitex_specsheet.pages.render import outputs
from test_columns import choice, sheet
from test_render_agreed import browser_page


@pytest.fixture
def configured_page(tmp_path, browser_page):
    case = sheet()
    case["columns"] = [
        choice("checks", "Review"),
        choice("capability", "Evidence"),
        choice("spec", "Contract"),
        choice("implementation", "Work"),
        choice("proposal", "Answer"),
        choice("video", "Film"),
    ]
    case["capability_open"] = True
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.emulate_media(reduced_motion="reduce")
    browser_page.goto((tmp_path / "index.html").as_uri())
    return browser_page


@pytest.mark.parametrize("key", ["checks", "capability", "spec", "implementation", "proposal"])
def test_mouse_can_fold_any_configured_text_column(configured_page, key):
    header = configured_page.locator(f'.columns > [data-column="{key}"]')
    header.locator("[data-fold]").click()
    expect(header.locator(".reopen")).to_be_visible()


def test_keyboard_can_fold_and_reopen(configured_page):
    header = configured_page.locator('.columns > [data-column="spec"]')
    fold = header.locator("[data-fold]")
    fold.press("Enter")
    reopen = header.locator(".reopen")
    expect(reopen).to_be_focused()
    reopen.press("Space")
    expect(fold).to_be_focused()


def test_folded_columns_stay_folded_after_reloading(configured_page):
    header = configured_page.locator('.columns > [data-column="checks"]')
    header.locator("[data-fold]").click()
    configured_page.reload()
    expect(header.locator(".reopen")).to_be_visible()


def test_video_fold_stays_closed_after_reloading(configured_page):
    configured_page.locator(".videoHead [data-fold]").click()
    configured_page.reload()
    expect(configured_page.locator("aside")).to_be_hidden()
    expect(configured_page.locator("#right button")).to_have_text("Film")
