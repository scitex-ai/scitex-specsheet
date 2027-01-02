"""Check memo keyboard controls and both note downloads in Chromium."""

import json

import pytest
import test_build
import test_render_agreed
from test_render_video_controls import (
    memo_records,
    open_chaptered_video,
    open_memo_page,
)

job = test_build.job
browser_page = test_render_agreed.browser_page
draft = test_render_agreed.draft


def open_fullscreen_memo(job, draft, page, width):
    movie = open_memo_page(job, draft, page, width)
    movie.evaluate("movie => { movie.currentTime = 2; }")
    page.wait_for_function("!document.querySelector('#movie').seeking")
    page.keyboard.press("f")
    page.wait_for_function("document.fullscreenElement?.matches('aside')")
    page.keyboard.press("Control+m")
    return page.locator("#entry")


@pytest.mark.parametrize("width", [1_440, 390])
def test_fullscreen_memo_shows_time_and_entry_below_the_movie(
    job, draft, browser_page, width
):
    # Arrange
    page = browser_page

    # Act
    entry = open_fullscreen_memo(job, draft, page, width)
    page.screenshot(path=job / f"memo-fullscreen-{width}.png")
    state = entry.evaluate("""entry => {
        const box = entry.getBoundingClientRect();
        const movie = document.querySelector('#movie').getBoundingClientRect();
        const point = document.querySelector('#point');
        return [
            document.fullscreenElement?.matches('aside'),
            document.activeElement === entry,
            point.innerText.includes('00:02') && !!point.getClientRects().length,
            box.height > 20 && box.top >= movie.bottom && box.bottom <= innerHeight,
            !!document.querySelector('#historyList').getClientRects().length,
        ];
    }""")

    # Assert
    assert state == [True, True, True, True, False]


@pytest.mark.parametrize("width, save_key", [(1_440, "Control"), (390, "Meta")])
def test_fullscreen_memo_saves_and_returns_space_to_playback(
    job, draft, browser_page, width, save_key
):
    # Arrange
    page = browser_page
    entry = open_fullscreen_memo(job, draft, page, width)
    entry.fill("Check the printed receipt.")

    # Act
    page.keyboard.press(f"{save_key}+Enter")
    page.screenshot(path=job / f"memo-stays-{width}.png")
    after_save = entry.evaluate("""entry => [
        document.fullscreenElement?.matches('aside'),
        !!entry.getClientRects().length,
        entry.value,
        document.activeElement.id,
    ]""")
    page.keyboard.press("Space")
    page.wait_for_function("!document.querySelector('#movie').paused")
    page.keyboard.press("Space")
    after_space = entry.evaluate("""entry => [
        !!entry.getClientRects().length,
        document.querySelector('#movie').paused,
    ]""")
    movie = page.locator("#movie")
    movie.evaluate("movie => { movie.currentTime = 3.2; }")
    page.wait_for_function("!document.querySelector('#movie').seeking")
    page.keyboard.press("Space")
    page.keyboard.press("Control+m")
    resumed_entry = entry.evaluate("""entry => [
        document.activeElement === entry,
        document.querySelector('#movie').paused,
    ]""")
    entry.fill("Read the queue number.")
    page.locator("#record").click()
    notes = sorted(
        (int(record["time"]), record["text"]) for record in memo_records(page).values()
    )
    after_button = entry.evaluate("""entry => [
        document.fullscreenElement?.matches('aside'),
        !!entry.getClientRects().length,
        entry.value,
        document.activeElement.id,
    ]""")
    page.keyboard.press("f")
    page.wait_for_function(
        "!document.fullscreenElement && !document.querySelector('aside.noting')"
    )
    restored = entry.evaluate(
        "entry => !entry.closest('aside').classList.contains('noting')"
    )

    # Assert
    assert (after_save, after_space, resumed_entry, notes, after_button, restored) == (
        [True, True, "", "movie"],
        [True, True],
        [True, True],
        [(2, "Check the printed receipt."), (3, "Read the queue number.")],
        [True, True, "", "movie"],
        True,
    )


def test_fullscreen_save_without_company_keeps_the_draft(job, draft, browser_page):
    # Arrange
    page = browser_page
    draft[1]["lang"] = "en"
    open_chaptered_video(job, draft, page, 1_440)
    page.locator("#movie").focus()
    page.keyboard.press("f")
    page.wait_for_function("document.fullscreenElement?.matches('aside')")
    page.keyboard.press("Control+m")
    entry = page.locator("#entry")
    entry.fill("Check the printed receipt.")

    # Act
    page.keyboard.press("Control+Enter")
    state = entry.evaluate("""entry => [
        document.fullscreenElement?.matches('aside'),
        entry.value,
        document.querySelector('#storageInfo').innerText,
        document.querySelectorAll('#historyList section').length,
    ]""")

    # Assert
    assert state == [
        True,
        "Check the printed receipt.",
        "Exit full screen and choose your company to save. Your draft stays here.",
        0,
    ]


@pytest.mark.parametrize("width", [1_440, 390])
@pytest.mark.parametrize("key", ["Escape", "Control+m"])
def test_key_closes_a_fullscreen_memo_without_saving_its_draft(
    job, draft, browser_page, width, key
):
    """Check the page handler. Native two-step Escape is not tested on GitHub."""
    # Arrange
    page = browser_page
    entry = open_fullscreen_memo(job, draft, page, width)
    entry.fill("Still checking.")

    # Act
    page.keyboard.press(key)
    state = page.evaluate("""() => [
        !!document.fullscreenElement,
        document.activeElement?.id,
        document.querySelector('#entry').value,
        !!document.querySelector('#entry').getClientRects().length,
        document.querySelectorAll('#historyList section').length,
    ]""")

    # Assert
    assert state == [True, "movie", "Still checking.", False, 0]


def test_escape_closes_the_box_when_playback_has_focus(job, draft, browser_page):
    """Check the page handler. Native two-step Escape is not tested on GitHub."""
    # Arrange
    page = browser_page
    entry = open_fullscreen_memo(job, draft, page, 1_440)
    entry.fill("Still checking.")
    page.locator("#movie").focus()

    # Act
    page.keyboard.press("Escape")

    # Assert
    assert page.evaluate("""() => [
        !!document.fullscreenElement, document.querySelector("aside").classList.contains("noting"),
        document.querySelector("#entry").value,
    ]""") == [True, False, "Still checking."]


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


def test_reopening_restores_the_film_draft_at_its_time(job, draft, browser_page):
    # Arrange
    page = browser_page
    movie = open_memo_page(job, draft, page, 1440)
    movie.evaluate("movie => { movie.currentTime = 2; }")
    page.wait_for_function("!document.querySelector('#movie').seeking")
    page.keyboard.press("Control+m")
    page.locator("#entry").fill("Still a draft")
    point = page.locator("#point").inner_text()
    before = memo_records(page)
    page.keyboard.press("Escape")
    address, context = page.url, page.context

    # Act
    page.close()
    reopened = context.new_page()
    reopened.goto(address)
    state = (
        reopened.locator("#entry").input_value(),
        reopened.locator("#point").inner_text(),
        memo_records(reopened),
    )

    # Assert
    assert state == ("Still a draft", point, before)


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
