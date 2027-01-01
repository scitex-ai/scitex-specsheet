"""Check memo keyboard controls and both note downloads in Chromium."""

import json

import pytest
import test_build
import test_render_agreed
from test_render_video_controls import memo_records, open_memo_page

job = test_build.job
browser_page = test_render_agreed.browser_page
draft = test_render_agreed.draft


def test_escape_returns_playback_keys_without_saving_the_memo(job, draft, browser_page):
    # Arrange
    page = browser_page
    movie = open_memo_page(job, draft, page, 1440)
    page.keyboard.press("Control+m")
    entry = page.locator("#entry")
    entry.fill("Still a draft")
    before = memo_records(page)

    # Act
    entry.press("Escape")
    video_focused = movie.evaluate("video => document.activeElement === video")
    page.keyboard.press("Space")
    page.wait_for_function("!document.querySelector('#movie').paused")
    page.keyboard.press("Control+m")

    # Assert
    assert (
        video_focused,
        entry.evaluate("entry => document.activeElement === entry"),
        entry.input_value(),
        memo_records(page),
    ) == (True, True, "Still a draft", before)


@pytest.mark.parametrize("ime", [{"isComposing": True}, {"keyCode": 229}])
def test_escape_does_not_leave_the_memo_during_conversion(
    job, draft, browser_page, ime
):
    # Arrange
    page = browser_page
    open_memo_page(job, draft, page, 1440)
    page.keyboard.press("Control+m")
    entry = page.locator("#entry")
    entry.fill("Still composing")

    # Act
    entry.evaluate(
        "(entry, ime) => entry.dispatchEvent(new KeyboardEvent('keydown', "
        "{key: 'Escape', bubbles: true, ...ime}))",
        ime,
    )

    # Assert
    assert (
        entry.evaluate("entry => document.activeElement === entry"),
        entry.input_value(),
    ) == (True, "Still composing")


def test_leaving_the_page_after_escape_keeps_the_memo(job, draft, browser_page):
    # Arrange
    page = browser_page
    open_memo_page(job, draft, page, 1440)
    page.keyboard.press("Control+m")
    entry = page.locator("#entry")
    entry.fill("Still a draft")
    before = memo_records(page)
    entry.press("Escape")

    # Act
    page.reload()

    # Assert
    after = memo_records(page)
    assert (
        entry.input_value(),
        len(after) - len(before),
        "Still a draft" in str(after),
    ) == ("", 1, True)


@pytest.mark.parametrize(
    "default,choices,expected",
    [
        ("", [], ["First memo", "Second memo"]),
        ("off", [], []),
        ("off", [0], ["First memo"]),
    ],
)
def test_copy_export_defaults_in_both_downloads(
    job, draft, browser_page, default, choices, expected
):
    # Arrange
    page = browser_page
    open_memo_page(job, draft, page, 1440)
    entry = page.locator("#entry")
    texts = ["First memo", "Second memo"]
    for text in texts:
        page.keyboard.press("Control+m")
        entry.fill(text)
        entry.press("Control+Enter")
    page.evaluate("value => { document.body.dataset.exportDefault = value; }", default)
    page.locator("#memo").click()
    boxes = page.locator("#historyList .inExport input")
    for index in choices:
        page.locator("#historyList section").filter(has_text=texts[index]).locator(
            ".inExport input"
        ).check()

    # Act
    checked = boxes.evaluate_all("boxes => boxes.filter(box => box.checked).length")
    with page.expect_download() as plain:
        page.locator("#exportNotes").click()
    with page.expect_download() as shared:
        page.locator("#shareNotes").click()
    lines = plain.value.path().read_text().splitlines()
    data = json.loads(shared.value.path().read_text())

    # Assert
    assert (
        checked,
        [text for text in lines if text in texts],
        [note["text"] for note in data["notes"]],
    ) == (len(expected), expected, expected)
