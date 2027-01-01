"""Exercise the movie controls with an invented chapter list."""

import json
import os
import socket
import subprocess
import sys
import time

import pytest
from test_build import job
from test_render_agreed import browser_page, draft, write_case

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


def tap_seek_bar(page, x, y):
    session = page.context.new_cdp_session(page)
    session.send("Emulation.setTouchEmulationEnabled", {"enabled": True})
    session.send(
        "Input.dispatchTouchEvent",
        {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]},
    )
    session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


@pytest.mark.parametrize("input_device", ["mouse", "touch"])
def test_seek_bar_click_plays_from_pointer(job, draft, browser_page, input_device):
    # Arrange
    page = browser_page
    open_chaptered_video(job, draft, page, 1_440)
    bar = page.locator("#seek")
    bar.scroll_into_view_if_needed()
    point = bar.evaluate("""bar => {
        const video = document.querySelector('#movie');
        const rect = bar.getBoundingClientRect();
        bar.addEventListener('pointerup', event => {
            const expected = video.duration * (event.clientX - rect.left) / rect.width;
            window.seekResult = [
                event.pointerType, Math.abs(video.currentTime - expected) <= video.duration / rect.width,
                !video.paused,
            ];
        }, {once: true});
        return [Math.round(rect.left + rect.width * .5 / video.duration), Math.round(rect.top + rect.height / 2)];
    }""")
    # Act
    actions = {
        "mouse": page.mouse.click,
        "touch": lambda x, y: tap_seek_bar(page, x, y),
    }
    actions[input_device](*point)
    page.wait_for_function(
        "window.seekResult && document.querySelector('#jump').selectedIndex === 1"
    )
    # Assert
    assert page.evaluate("window.seekResult") == [input_device, True, True]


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


def open_memo_page(job, draft, page, width):
    open_chaptered_video(job, draft, page, width)
    page.locator('label:has(input[name="party"][value="client"])').click()
    movie = page.locator("#movie")
    movie.scroll_into_view_if_needed()
    movie.focus()
    return movie


def open_fullscreen_memo(job, draft, page, width):
    movie = open_memo_page(job, draft, page, width)
    movie.evaluate("movie => { movie.currentTime = 2; }")
    page.wait_for_function("!document.querySelector('#movie').seeking")
    page.keyboard.press("f")
    page.wait_for_function("document.fullscreenElement?.matches('aside')")
    page.keyboard.press("Control+m")
    return page.locator("#entry")


@pytest.mark.parametrize("width", [1_440, 390])
def test_memo_shortcut_leaves_a_visible_movie_in_place(job, draft, browser_page, width):
    # Arrange
    page = browser_page
    movie = open_memo_page(job, draft, page, width)
    page.set_viewport_size({"width": width, "height": 1_080})
    entry = page.locator("#entry")
    entry.fill("The queue display was checked.\n" * 40)
    page.keyboard.press("Control+Enter")
    page.locator("#historyList section").wait_for(state="attached")
    movie.evaluate("movie => { movie.parentElement.scrollTop = 0; movie.focus(); }")
    before = movie.bounding_box()

    # Act
    page.keyboard.press("Control+m")
    after = movie.bounding_box()
    ready = entry.evaluate("""entry => {
        const box = entry.getBoundingClientRect();
        const panel = entry.closest('aside').getBoundingClientRect();
        return document.activeElement === entry && box.top >= panel.top &&
            box.bottom <= Math.min(innerHeight, panel.bottom) + 1;
    }""")

    # Assert
    assert (after, ready) == (before, True)


def test_mobile_memo_shortcut_scrolls_only_enough_to_fit_the_entry(
    job, draft, browser_page
):
    # Arrange
    page = browser_page
    movie = open_memo_page(job, draft, page, 390)
    # A low window, so that the end of the entry is cut off.
    page.set_viewport_size({"width": 390, "height": 740})
    entry = page.locator("#entry")
    film_before = movie.bounding_box()
    clipped = entry.evaluate("""el => {
        const panel = el.closest('aside');
        return Math.ceil(el.getBoundingClientRect().bottom -
            (panel.getBoundingClientRect().top + panel.clientHeight));
    }""")

    # Act
    page.keyboard.press("Control+m")
    film_after = movie.bounding_box()
    visible = entry.evaluate(
        "el => document.elementFromPoint(el.getBoundingClientRect().x + 5, el.getBoundingClientRect().bottom - 2) === el"
    )

    # Assert
    assert (clipped > 0, film_before["y"] - film_after["y"], visible) == (
        True,
        clipped,
        True,
    )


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


@pytest.mark.parametrize("width", [1_440, 390])
def test_fullscreen_memo_saves_and_returns_space_to_playback(
    job, draft, browser_page, width
):
    # Arrange
    page = browser_page
    entry = open_fullscreen_memo(job, draft, page, width)
    entry.fill("Check the printed receipt.")

    # Act
    page.keyboard.press("Control+Enter")
    page.keyboard.press("Space")
    state = page.evaluate("""() => [
        document.fullscreenElement?.matches('aside'),
        !!document.querySelector('#entry').getClientRects().length,
        document.querySelector('#movie').paused,
        document.querySelector('#historyList section').textContent.includes('00:02'),
        document.querySelector('#historyList section p').textContent,
    ]""")

    # Assert
    assert state == [True, False, False, True, "Check the printed receipt."]


@pytest.mark.parametrize("width", [1_440, 390])
def test_escape_closes_a_fullscreen_memo_without_saving_its_draft(
    job, draft, browser_page, width
):
    # Arrange
    page = browser_page
    entry = open_fullscreen_memo(job, draft, page, width)
    entry.fill("Still checking.")

    # Act
    page.keyboard.press("Escape")
    state = page.evaluate("""() => [
        document.activeElement?.id,
        document.querySelector('#entry').value,
        document.querySelectorAll('#historyList section').length,
    ]""")

    # Assert
    assert state == ["movie", "Still checking.", 0]


@pytest.fixture
def served_memo_url(job, draft):
    write_case(draft)
    build.run(job, True)
    key = job / "access.key"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with (
        (job / "server.log").open("w+") as log,
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scitex_specsheet",
                "gui",
                "serve",
                str(job),
                "--port",
                str(port),
            ],
            env={**os.environ, "SCITEX_SPECSHEET_KEY_FILE": str(key)},
            stdout=log,
            stderr=subprocess.STDOUT,
        ) as server,
    ):
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and server.poll() is None:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                log.seek(0)
                pytest.fail(log.read())
            token = key.read_text(encoding="utf-8")
            yield f"http://127.0.0.1:{port}/reading/index.html?key={token}"
        finally:
            server.terminate()
            server.wait(timeout=10)


def test_served_page_saves_memo_in_notes_log(job, served_memo_url, browser_page):
    # Arrange
    page = browser_page
    page.goto(served_memo_url)
    page.locator('label:has(input[name="party"][value="client"])').click()
    page.locator("#entry").fill("The test receipt was legible.")
    notes = job / ".scitex/specsheet/notes.jsonl"

    # Act
    with page.expect_response(
        lambda response: (
            response.url.endswith("/api/notes") and response.request.method == "POST"
        )
    ):
        page.keyboard.press("Control+Enter")
    entries = [
        json.loads(line) for line in notes.read_text(encoding="utf-8").splitlines()
    ]

    # Assert
    assert [entry["item"]["text"] for entry in entries] == [
        "The test receipt was legible."
    ]


def memo_records(page):
    return page.evaluate("""() => Object.fromEntries(Object.keys(localStorage)
        .filter(key => key.startsWith(document.querySelector('#notebook').dataset.prefix))
        .map(key => [key, JSON.parse(localStorage.getItem(key))]))""")


def test_memos_ticks_and_edits_append_json_records(job, draft, browser_page):
    # Arrange
    page = browser_page
    draft[1]["rows"][0]["checks"] = ["The queue number is visible."]
    draft[1]["rows"][1]["checks"] = ["The receipt is legible."]
    open_chaptered_video(job, draft, page, 1440)
    page.locator('label:has(input[name="party"][value="vendor"])').click()
    row = page.locator("article[data-row]").first.get_attribute("data-row")
    entry = page.locator("#entry")
    mark = page.locator("ul.checks input").first
    own = page.locator(".own").first

    # Act
    entry.fill("First memo.")
    entry.press("Control+Enter")
    mark.check()
    own.dblclick()
    editor = own.locator("textarea")
    editor.fill("Checked the display twice.")
    editor.press("Control+Enter")
    before = memo_records(page)
    entry.fill("Second memo.")
    entry.press("Control+Enter")
    mark.uncheck()
    own.dblclick()
    editor.fill("Checked the display three times.")
    editor.press("Control+Enter")
    after = memo_records(page)
    kinds = sorted(
        (
            record.get("kind", "note"),
            "date" in record,
            record.get("row") == row,
            isinstance(record.get("id"), int),
        )
        for record in after.values()
    )

    # Assert
    assert ({key: after[key] for key in before}, kinds) == (
        before,
        sorted(
            [
                ("note", True, False, True),
                ("confirm", True, True, False),
                ("text", True, True, False),
            ]
            * 2
        ),
    )


def test_storage_notice_is_plain_text_and_reread_on_render(job, draft, browser_page):
    # Arrange
    page = browser_page
    open_chaptered_video(job, draft, page, 1440)
    notice = page.locator("#storageInfo")
    sentences = ["Saved by <b>our browser</b>.", "Saved by <em>this browser</em>."]

    # Act
    observed = []
    for sentence in sentences:
        page.evaluate(
            "sentence => { document.body.dataset.storageNote = sentence; }", sentence
        )
        page.locator("#memo").click()
        observed.append((notice.text_content(), notice.locator("b,em").count()))

    # Assert
    assert observed == [(sentence, 0) for sentence in sentences]


def test_built_file_sends_no_requests_even_when_saving_a_memo(job, draft, browser_page):
    # Arrange
    page = browser_page
    requests = []
    page.on(
        "request",
        lambda request: (
            requests.append(request)
            if request.url.startswith(("http:", "https:"))
            or request.resource_type in {"fetch", "xhr"}
            else None
        ),
    )

    # Act
    open_memo_page(job, draft, page, 1440)
    entry = page.locator("#entry")
    entry.fill("Kept in this browser.")
    entry.press("Control+Enter")
    page.locator("#historyList section").first.wait_for(state="attached")

    # Assert
    assert requests == []
