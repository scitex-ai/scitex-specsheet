"""Check how the table follows film scenes in Chromium."""

import pytest
import test_build
import test_render_agreed

from scitex_specsheet.pages import build

job = test_build.job
browser_page = test_render_agreed.browser_page
draft = test_render_agreed.draft


def build_follow_page(job, draft, *, with_checks=False):
    case = draft[1]
    case["lang"] = "en"
    starts = [0, 1, 2, 2, 3, 3.5, 3.6, 3.8]
    case["chapters"] = [
        {"start": start, "title": f"Scene {index}"}
        for index, start in enumerate(dict.fromkeys(starts), 1)
    ]
    case["rows"] = [
        test_build.row(
            f"1.{index}",
            "\n".join([f"Check the sample display {index}."] * 18),
            seconds,
        )
        for index, seconds in enumerate(starts, 1)
    ]
    if with_checks:
        for row in case["rows"]:
            row["checks"] = ["The display is legible."]
    (job / "src/spec.md").write_text(
        "\n".join(row["spec"] for row in case["rows"]), encoding="utf-8"
    )
    test_render_agreed.write_case(draft)
    return build.run(job, True)


def open_follow_page(job, draft, page, width, *, with_checks=False):
    build_follow_page(job, draft, with_checks=with_checks)
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": width, "height": 850})
    page.goto((job / "index.html").as_uri())
    page.locator("#player").wait_for(state="visible")
    page.wait_for_function("document.querySelector('#movie').readyState >= 1")


def seek(page, time, index):
    page.locator("#movie").evaluate(
        "(movie, time) => { movie.currentTime = time; }", time
    )
    page.wait_for_function(
        """index => !document.querySelector('#movie').seeking &&
            document.querySelectorAll('article[data-row]')[index].classList.contains('active')""",
        arg=index,
    )


def position(page):
    return page.locator(".sheet").evaluate("sheet => sheet.scrollTop")


def aligned(page, index):
    row = page.locator("article[data-row]").nth(index)
    return row.evaluate("""row => Math.abs(row.getBoundingClientRect().top -
        document.querySelector('.columns').getBoundingClientRect().bottom) <= 2""")


@pytest.mark.parametrize("width", [1_440, 390])
def test_follow_moves_only_when_the_scene_changes(job, draft, browser_page, width):
    # Arrange
    page = browser_page
    open_follow_page(job, draft, page, width)
    page.locator('.columns [data-fold="1"][data-side="left"]').evaluate(
        "button => button.click()"
    )
    opened = position(page)

    # Act
    seek(page, 1.2, 1)
    first = aligned(page, 1)
    page.locator(".sheet").evaluate("sheet => { sheet.scrollTop = 0; }")
    seek(page, 1.6, 1)
    stayed = position(page)
    seek(page, 2.2, 2)

    # Assert
    assert (opened, first, stayed, aligned(page, 2)) == (0, True, 0, True)


def test_follow_pauses_for_table_writing_but_follows_during_film_memo(
    job, draft, browser_page
):
    # Arrange
    page = browser_page
    open_follow_page(job, draft, page, 1_440, with_checks=True)
    page.locator('label:has(input[name="party"][value="vendor"])').click()
    page.locator("article[data-row] .own").first.dblclick()
    editor = page.locator("article[data-row] .own textarea").first
    editor.fill("Still checking.")
    before = position(page)

    # Act
    seek(page, 1.2, 1)
    while_editing = position(page)
    page.locator("article[data-row] .own .dropText").first.click()
    page.locator("#memo").click()
    page.locator("#entry").fill("Checking the display.")
    seek(page, 2.2, 2)

    # Assert
    assert (while_editing, aligned(page, 2)) == (before, True)


def test_follow_off_persists_and_a_timestamp_opens_its_own_row(
    job, draft, browser_page
):
    # Arrange
    page = browser_page
    open_follow_page(job, draft, page, 1_440)
    follow = page.get_by_role("button", name="Follow video")
    follow.click()
    page.reload()
    restored = follow.get_attribute("aria-pressed")

    # Act
    seek(page, 2.2, 2)
    unchanged = position(page)
    page.locator("article[data-row]").nth(3).locator("a[data-video]").click()
    page.wait_for_function(
        "document.querySelectorAll('article[data-row]')[3].classList.contains('active')"
    )
    jumped = aligned(page, 3)
    page.emulate_media(media="print")

    # Assert
    assert (restored, unchanged, jumped, follow.is_visible()) == (
        "false",
        0,
        True,
        False,
    )


def test_follow_can_be_toggled_when_storage_is_blocked(job, draft, browser_page):
    # Arrange
    page = browser_page
    page.add_init_script(
        "Object.defineProperty(window, 'localStorage', { get() { throw Error('blocked'); } });"
    )
    open_follow_page(job, draft, page, 1_440)
    follow = page.get_by_role("button", name="Follow video")

    # Act
    follow.click()

    # Assert
    assert follow.get_attribute("aria-pressed") == "false"


def test_follow_leaves_the_table_in_place_in_fullscreen_and_when_folded(
    job, draft, browser_page
):
    # Arrange
    page = browser_page
    open_follow_page(job, draft, page, 1_440)
    page.locator("#full").click()
    page.wait_for_function("document.fullscreenElement?.matches('aside')")
    before_fullscreen_seek = position(page)

    # Act
    seek(page, 1.2, 1)
    fullscreen_position = position(page)
    page.locator("#full").click()
    page.wait_for_function("!document.fullscreenElement")
    page.locator(".columns [data-side=left]").evaluate_all(
        "buttons => buttons.forEach(button => button.click())"
    )
    page.wait_for_function(
        "document.querySelector('.table').classList.contains('collapsed')"
    )
    before_folded_seek = position(page)
    seek(page, 2.2, 2)

    # Assert
    assert (fullscreen_position, position(page)) == (
        before_fullscreen_seek,
        before_folded_seek,
    )


def choose_chapter(page):
    page.locator("#jump").select_option("1")


def choose_memo_time(page):
    page.locator("#historyList section button").first.click()


def click_seek_bar(page):
    bar = page.locator("#seek")
    bar.scroll_into_view_if_needed()
    bounds = bar.bounding_box()
    page.mouse.click(
        bounds["x"] + bounds["width"] / 3, bounds["y"] + bounds["height"] / 2
    )


@pytest.mark.parametrize("action", [choose_chapter, choose_memo_time, click_seek_bar])
@pytest.mark.parametrize("following", [True, False])
def test_first_player_jump_respects_following(
    job, draft, browser_page, action, following
):
    # Arrange
    page = browser_page
    open_follow_page(job, draft, page, 1_440)
    page.evaluate("""() => {
        const prefix = document.querySelector('#notebook').dataset.prefix;
        localStorage.setItem(prefix + 'sample', JSON.stringify({
            time: 1.333, chapter: "Scene 2", file: 'demo.mp4', id: 1, rev: 1, party: 'client',
            date: '2030-01-01T09:00:00Z', text: 'Check the display.'
        }));
    }""")
    page.reload()
    page.locator("#player").wait_for(state="visible")
    page.get_by_role("button", name="Follow video").evaluate(
        "(button, following) => { if (!following) button.click(); }", following
    )
    initial = position(page)

    # Act
    action(page)
    page.wait_for_function("""document.querySelectorAll('article[data-row]')[1]
        .classList.contains('active')""")

    # Assert
    assert (initial, aligned(page, 1)) == (0, following)
