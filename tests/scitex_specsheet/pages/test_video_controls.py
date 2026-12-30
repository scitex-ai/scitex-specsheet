"""Exercise the movie controls with an invented chapter list."""

import pytest
from test_agreed import browser_page, draft, write_case
from test_build import job

from scitex_specsheet.pages import build


@pytest.mark.parametrize("width", [1060, 1280, 1500, 390])
def test_video_controls_with_long_chapters(job, draft, browser_page, width):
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
    page = browser_page
    page.set_viewport_size({"width": width, "height": 850})
    page.goto((job / "index.html").as_uri())
    player = page.locator("#player")
    player.wait_for(state="visible")
    video = page.locator("#movie")
    chapter = page.locator("#jump")
    assert chapter.locator("option").count() == 12

    def layout_problems():
        return player.evaluate(
            """player => {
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
            }"""
        )

    problems = []
    for state in ("normal", "fullscreen", "agreed"):
        if state == "fullscreen":
            page.locator("#full").click()
            page.wait_for_function("document.fullscreenElement?.matches('aside')")
        elif state == "agreed":
            page.locator("#agreedOnly").check()
        page.screenshot(path=job / f"video-{width}-{state}.png")
        problems.extend(f"{state}: {issue}" for issue in layout_problems())
        if state == "fullscreen":
            video.focus()
            page.keyboard.press("f")
            page.wait_for_function("!document.fullscreenElement")
        elif state == "agreed":
            assert not chapter.is_visible()
    page.locator("#agreedOnly").uncheck()
    if width == 390:
        page.emulate_media(reduced_motion="reduce")
        page.locator("#volume").focus()
        volume = page.locator(".audioControl").bounding_box()
        speed = page.locator("#rate").bounding_box()
        if volume["y"] != speed["y"]:
            problems.append("focusing volume split the audio and speed row")
        problems.extend(layout_problems())

    modifiers = page.evaluate("/Mac/.test(navigator.platform) ? 'Alt' : 'Control'")
    video.focus()
    page.keyboard.press(modifiers + "+ArrowRight")
    page.wait_for_function("document.querySelector('#jump').selectedIndex === 1")
    if chapter.get_attribute("title") != chapter.locator("option:checked").inner_text():
        problems.append("tooltip did not follow the chapter shortcut")

    video.evaluate("video => video.addEventListener('play', () => video.pause(), {once: true})")
    chapter.select_option("6")
    page.wait_for_function("Math.abs(document.querySelector('video').currentTime - 2) < .01")
    if chapter.get_attribute("title") != chapter.locator("option:checked").inner_text():
        problems.append("tooltip did not follow chapter selection")
    page.locator("#rate").select_option("1.5")
    assert video.evaluate("video => video.playbackRate") == 1.5
    assert not problems, problems
