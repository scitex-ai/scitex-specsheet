"""Exercise the movie controls with an invented chapter list."""

import pytest
from test_render_agreed import browser_page, draft, write_case
from test_build import job

from scitex_specsheet.pages import build

WIDTHS = [1_060, 1_280, 1_500, 390]


def open_chaptered_video(job, draft, page, width):
    path, case = draft
    case["chapters"] = [
        {
            "start": number / 3,
            "title": (
                f"Chapter {number + 1}: checking the queue number display "
                "and the printed receipt from the service desk"
            ),
        }
        for number in range(12)
    ]
    write_case((path, case))
    build.run(job, True)
    page.set_viewport_size({"width": width, "height": 850})
    page.goto((job / "index.html").as_uri())
    player = page.locator("#player")
    player.wait_for(state="visible")


def layout_problems(player):
    return player.evaluate("""player => {
            const errors = [];
            const clock = player.querySelector('#clock');
            const box = clock.getBoundingClientRect();
            const text = document.createRange();
            text.selectNodeContents(clock);
            const words = text.getBoundingClientRect();
            if (!box.width || words.left < box.left - 1 || words.right > box.right + 1 ||
                document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2) !== clock)
                errors.push('time missing, cut or covered');
            const bounds = player.closest('aside').getBoundingClientRect();
            const controls = [...player.querySelector('.transport').children]
                .map(el => [el.id || el.className, el.getBoundingClientRect()])
                .filter(([, rect]) => rect.width > 0);
            for (const [id, rect] of controls) {
                if (rect.left < bounds.left || rect.right > bounds.right)
                    errors.push(id + ' outside the player');
            }
            for (let i = 0; i < controls.length; i++) {
                const [id, a] = controls[i];
                for (const [next, b] of controls.slice(i + 1)) {
                    const gap = Math.max(b.left - a.right, a.left - b.right,
                        b.top - a.bottom, a.top - b.bottom);
                    if (gap < 7.99) errors.push(id + '/' + next + ': ' + gap + ' px apart');
                }
            }
            return errors;
        }""")


@pytest.mark.parametrize("width", WIDTHS)
def test_video_controls_fit_in_default_fullscreen_and_agreed_views(
    job, draft, browser_page, width
):
    # Arrange
    page = browser_page
    open_chaptered_video(job, draft, page, width)
    player = page.locator("#player")
    chapter = page.locator("#jump")
    # Act
    chapter_count = chapter.locator("option").count()
    page.screenshot(path=job / f"video-{width}-normal.png")
    problems = {"normal": layout_problems(player)}
    page.locator("#full").click()
    page.wait_for_function("document.fullscreenElement?.matches('aside')")
    page.screenshot(path=job / f"video-{width}-fullscreen.png")
    problems["fullscreen"] = layout_problems(player)
    page.locator("#movie").focus()
    page.keyboard.press("f")
    page.wait_for_function("!document.fullscreenElement")
    page.locator("#agreedOnly").check()
    page.screenshot(path=job / f"video-{width}-agreed.png")
    problems["agreed"] = layout_problems(player)
    hidden = not chapter.is_visible()
    page.locator("#agreedOnly").uncheck()
    # Assert
    assert (chapter_count, hidden, problems) == (
        12,
        True,
        {"normal": [], "fullscreen": [], "agreed": []},
    )


def test_mobile_controls_stay_aligned_when_volume_receives_focus(
    job, draft, browser_page
):
    # Arrange
    page = browser_page
    open_chaptered_video(job, draft, page, 390)
    page.emulate_media(reduced_motion="reduce")
    # Act
    page.locator("#volume").focus()
    volume = page.locator(".audioControl").bounding_box()
    speed = page.locator("#rate").bounding_box()
    # Assert
    assert volume["y"] == speed["y"] and not layout_problems(page.locator("#player"))


@pytest.mark.parametrize("width", WIDTHS)
def test_video_chapter_actions_update_tooltip_and_set_playback_speed(
    job, draft, browser_page, width
):
    # Arrange
    page = browser_page
    open_chaptered_video(job, draft, page, width)
    video = page.locator("#movie")
    chapter = page.locator("#jump")
    modifiers = page.evaluate("/Mac/.test(navigator.platform) ? 'Alt' : 'Control'")
    # Act
    video.focus()
    page.keyboard.press(modifiers + "+ArrowRight")
    page.wait_for_function("document.querySelector('#jump').selectedIndex === 1")
    shortcut_title = chapter.get_attribute("title")
    shortcut_selected = chapter.locator("option:checked").inner_text()

    video.evaluate(
        "video => video.addEventListener('play', () => video.pause(), {once: true})"
    )
    chapter.select_option("6")
    page.wait_for_function(
        "Math.abs(document.querySelector('video').currentTime - 2) < .01"
    )
    selected_title = chapter.get_attribute("title")
    selected_text = chapter.locator("option:checked").inner_text()
    page.locator("#rate").select_option("1.5")
    # Assert
    assert (
        shortcut_title,
        selected_title,
        video.evaluate("video => video.playbackRate"),
    ) == (shortcut_selected, selected_text, 1.5)
