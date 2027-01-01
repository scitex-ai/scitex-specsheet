"""A finished 24-row reading sheet can hold memos without a film."""

import fcntl
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest
from test_render_agreed import browser_page, print_text

from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.readability import read
from scitex_specsheet.versions import Store

MEMO = "The display was easy to read."


@pytest.fixture(params=["en", "ja"])
def paper(tmp_path, request):
    lang = request.param
    src = tmp_path / "src"
    src.mkdir()
    requirements = {
        "en": "The kiosk shall show number {}.",
        "ja": "受付機に番号 {} を表示する。",
    }
    rows = [
        {
            "group": "Kiosk",
            "ref": str(number),
            "source": "Requirements",
            "spec": requirements[lang].format(number),
            "proposal_source": "",
            "proposal": "",
            "status": "shown",
            "implementation": "Shown on the display.",
        }
        for number in range(1, 25)
    ]
    case = {
        "client": "Example Library",
        "vendor": "Sample Maker",
        "project": "Queue kiosk",
        "title": "Reading sheet",
        "date": "Reading meeting",
        "lang": lang,
        "draft": False,
        "spec_text": "spec.md",
        "rows": rows,
    }
    (src / "spec.md").write_text(
        "\n\n".join(f"{row['ref']} {row['spec']}" for row in rows), encoding="utf-8"
    )
    (src / "case.json").write_text(json.dumps(case), encoding="utf-8")
    build.run(tmp_path, True)
    yield tmp_path, lang


def save(page, words):
    page.locator('.party label:has(input[value="client"])').click()
    open_memo(page).fill(words)
    page.keyboard.press("Control+Enter")


def open_memo(page):
    page.locator(".rowMemo .addMemo").first.click()
    return page.locator(".rowMemo textarea").first


@pytest.mark.parametrize("width", [1_440, 390])
def test_24_row_sheet_has_a_memo_editor_in_each_row(paper, browser_page, width):
    # Arrange
    folder, lang = paper
    page = browser_page
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_viewport_size({"width": width, "height": 850})

    # Act
    page.goto((folder / "index.html").as_uri())
    closed_at_start = page.locator(".rowMemo textarea:visible").count()
    save(page, MEMO)
    page.locator(".rowMemoHistory p").first.wait_for()
    page.screenshot(path=folder / f"no-film-{lang}-{width}.png")
    contents = page.evaluate("""() => ({
        visibleFilm: !!document.querySelector('aside').offsetWidth,
        filmKeys: document.querySelector('#keys').textContent.includes('Ctrl ＋ M'),
        rowEditors: document.querySelectorAll('article > .rowMemo textarea').length,
        memoButtonVisible: document.querySelector('.rowMemo .addMemo').getBoundingClientRect().right <= innerWidth,
        memo: document.querySelector('.rowMemoHistory p').textContent,
        canInclude: document.querySelectorAll('.rowMemoHistory input.inExport, .rowMemoHistory .inExport input').length
    })""")

    # Assert
    assert (contents, errors, closed_at_start) == (
        {
            "visibleFilm": False,
            "filmKeys": False,
            "rowEditors": 24,
            "memoButtonVisible": True,
            "memo": MEMO,
            "canInclude": 1,
        },
        [],
        0,
    )


def test_reopening_restores_a_row_draft_only_in_its_box(paper, browser_page):
    # Arrange
    folder, _ = paper
    page = browser_page
    address = (folder / "index.html").as_uri()
    page.goto(address)
    page.locator('.party label:has(input[value="client"])').click()
    open_memo(page).fill("Still checking the lamp")
    context = page.context

    # Act
    page.close()
    reopened = context.new_page()
    reopened.goto(address)
    state = (
        reopened.locator(".rowMemo textarea:visible").input_value(),
        reopened.locator(".rowMemoHistory p").count(),
    )

    # Assert
    assert state == ("Still checking the lamp", 0)


def test_saving_in_one_tab_keeps_the_other_tabs_draft(paper, browser_page):
    # Arrange
    folder, _ = paper
    first = browser_page
    second = first.context.new_page()
    address = (folder / "index.html").as_uri()
    for page in (first, second):
        page.goto(address)
        page.locator('.party label:has(input[value="client"])').click()
    open_memo(first).fill("Check the display")
    open_memo(second).fill("Compare the print")

    # Act
    first.locator(".rowMemo textarea:visible").press("Control+Enter")
    second.close()
    reopened = first.context.new_page()
    reopened.goto(address)
    draft = reopened.locator(".rowMemo textarea:visible").input_value()

    # Assert
    assert draft == "Compare the print"


@pytest.mark.parametrize("legacy", [False, True])
def test_can_copy_a_row_draft_left_by_an_interrupted_tab(paper, browser_page, legacy):
    # Arrange
    folder, _ = paper
    page = browser_page
    address = (folder / "index.html").as_uri()
    page.goto(address)
    page.locator('.party label:has(input[value="client"])').click()
    open_memo(page).fill("Still checking the lamp")
    key = page.evaluate(
        r"""legacy => {
        const open = Object.keys(localStorage).find(
            key => key.startsWith("specsheet-note-draft/") && key.includes("/open/")
        );
        const interrupted = open.replace(/\/open\/[^/]+$/, "/open/interrupted");
        const draft = JSON.parse(localStorage.getItem(open));
        if (legacy) delete draft.revision;
        localStorage.setItem(interrupted, JSON.stringify(draft));
        localStorage.removeItem(open);
        return interrupted;
    }""",
        legacy,
    )
    other = page.context.new_page()
    other.goto(address)
    stale = other.locator(".rowMemo details").first
    stale.locator("summary").click()

    # Act
    page.reload()
    picker = page.locator(".rowMemo details").first
    picker.locator("summary").click()
    picker.get_by_role("button", name="Still checking the lamp").click()
    state = (
        page.locator(".rowMemo textarea:visible").input_value(),
        page.evaluate("(key) => JSON.parse(localStorage.getItem(key)).text", key),
        page.locator(".rowMemoHistory p").count(),
    )
    page.locator(".rowMemo textarea:visible").press("Control+Enter")
    page.locator(".rowMemoHistory p").first.wait_for()
    stale.get_by_role("button", name="Still checking the lamp").click()
    stale_copy = other.locator(".rowMemo textarea:visible").count()
    page.reload()
    saved = page.locator(".rowMemoHistory p").first.text_content()
    still_offered = page.locator(".rowMemo details").count()

    # Assert
    assert (state, saved, still_offered, stale_copy) == (
        ("Still checking the lamp", "Still checking the lamp", 0),
        "Still checking the lamp",
        0,
        0,
    )


def test_row_memo_prints_with_its_row(paper, browser_page):
    # Arrange
    folder, lang = paper
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    save(page, MEMO)
    page.locator(".rowMemoHistory p").first.wait_for()

    # Act
    text = print_text(page, folder / f"no-film-{lang}.pdf")

    # Assert
    assert MEMO in " ".join(text.split())


def test_filmless_sheet_can_be_read_and_linted(paper):
    # Arrange
    folder, _ = paper

    # Act
    count = build.lint(folder)
    hints = read(folder)

    # Assert
    assert (count, hints) == (24, [])


def test_filmless_versions_compare_changed_row_text(paper, tmp_path):
    # Arrange
    folder, _ = paper
    store = Store(tmp_path.parent / (tmp_path.name + "-versions"), create=True)
    first, _ = store.keep("kiosk", folder, "First reading")
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["implementation"] = MEMO
    path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    build.run(folder, True)
    second, _ = store.keep("kiosk", folder, "Changed display")
    changes = store.diff("kiosk", first, second)

    # Assert
    assert any(MEMO in line for line in changes)


@pytest.fixture
def served_paper(paper):
    folder, _ = paper
    key = folder / "test-access.key"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with (folder / "server.log").open("w+", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scitex_specsheet",
                "gui",
                "serve",
                str(folder),
                "--port",
                str(port),
            ],
            env={**os.environ, "SCITEX_SPECSHEET_KEY_FILE": str(key)},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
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


def reopen_for_notes(page):
    page.reload()


def wait_for_notes_poll(page):
    page.locator(".rowMemo .saveFault").first.wait_for(state="hidden", timeout=15_000)


@pytest.mark.parametrize("recover", [reopen_for_notes, wait_for_notes_poll])
def test_shared_memos_retry_in_order_after_a_failed_save(
    paper, served_paper, browser_page, recover
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto(served_paper)
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.mkdir(parents=True, exist_ok=True)
    warning = page.locator(".rowMemo .saveFault").first
    first = "The lamp needs another check."
    save(page, first)
    warning.wait_for(state="visible")
    save(page, MEMO)
    page.locator(".rowMemoHistory p").get_by_text(MEMO).wait_for(state="visible")
    color = warning.evaluate("node => getComputedStyle(node).color")

    # Act
    notes.rename(notes.with_suffix(".blocked"))
    recover(page)
    page.wait_for_function("""() => !Object.keys(localStorage).some(
        key => key.startsWith('specsheet-note-outbox/'))""")
    warning.wait_for(state="hidden")
    stored = [
        json.loads(line)["item"]["text"] for line in notes.read_text().splitlines()
    ]

    # Assert
    assert (stored, color) == ([first, MEMO], "rgb(147, 71, 0)")


def write_case(folder, **updates):
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case.update(updates)
    path.write_text(json.dumps(case), encoding="utf-8")


def test_draft_has_row_memos_when_video_is_empty(paper, browser_page):
    # Arrange
    folder, _ = paper
    page = browser_page
    write_case(folder, draft=True, video="")
    build.run(folder, True)

    # Act
    page.goto((folder / "index.html").as_uri())
    box = open_memo(page)

    # Assert
    assert box.evaluate("(box) => box === document.activeElement")


def test_leaving_memo_without_company_keeps_text_and_focus(paper, browser_page):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    box = open_memo(page)
    box.fill(MEMO)
    name = page.locator(".markName")

    # Act
    name.focus()
    page.locator(".rowMemo form small:visible").first.wait_for()

    # Assert
    assert (
        box.input_value(),
        name.evaluate("(name) => name === document.activeElement"),
    ) == (MEMO, True)


def test_row_memo_can_be_edited_with_film_then_return_to_row(paper, browser_page):
    # Arrange
    folder, lang = paper
    src = folder / "src"
    page = browser_page
    page.set_viewport_size({"width": 1_440, "height": 1_050})
    page.goto((folder / "index.html").as_uri())
    save(page, MEMO)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=gray:s=160x90:d=1",
            "-threads",
            "1",
            "-pix_fmt",
            "yuv420p",
            str(src / "kiosk.mp4"),
        ],
        check=True,
    )
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    for row in case["rows"]:
        row["clips"] = []
    case["rows"][0]["clips"] = [
        {"id": "screen", "start": 0, "title": "Read the display"}
    ]
    write_case(folder, video="kiosk.mp4", rows=case["rows"])
    build.run(folder, True)

    # Act
    page.reload()
    row_note = page.locator("#historyList section").first
    label = "行 1" if lang == "ja" else "Row 1"
    row_note.get_by_text(MEMO).wait_for()
    has_row_label = label in row_note.inner_text()
    row_note.scroll_into_view_if_needed()
    page.screenshot(path=folder / f"row-memo-under-film-{lang}.png")
    row_note.get_by_text(MEMO).click()
    edit = row_note.locator("textarea")
    updated = "The display is still easy to read."
    edit.fill(updated)
    page.keyboard.press("Control+Enter")
    with page.expect_download() as saved:
        page.locator("#shareNotes").click()
    exported = json.loads(saved.value.path().read_text(encoding="utf-8"))["notes"]
    case["rows"][0].pop("clips")
    write_case(folder, video="", rows=case["rows"])
    build.run(folder, True)
    page.reload()
    history = page.locator(".rowMemoHistory p").first
    history.wait_for()

    # Assert
    assert (has_row_label, [n["text"] for n in exported], history.inner_text()) == (
        True,
        [MEMO, updated],
        updated,
    )


def test_saved_review_stays_with_a_renumbered_row(paper, browser_page):
    # Arrange
    folder, _ = paper
    src = folder / "src"
    case_path = src / "case.json"
    case = json.loads(case_path.read_text(encoding="utf-8"))
    case["version"] = "Version v1.0 2030-01-01 09:00"
    check = "表示した"
    for row in case["rows"]:
        row["checks"] = [check]
    first = case["rows"][0]
    case_path.write_text(json.dumps(case), encoding="utf-8")
    build.run(folder, True)
    page = browser_page
    address = (folder / "index.html").as_uri()
    page.goto(address)
    old = page.locator("article[data-row]").first.get_attribute("data-row")
    page.locator('.party label:has(input[value="vendor"])').click()
    page.evaluate(
        """({row, check, original}) => {
          const prefix = document.querySelector('#notebook').dataset.prefix;
          const records = [
            {kind: "confirm", item: check, on: true},
            {kind: "text", from: original, text: "Display tested."},
            {id: 1, rev: 1, time: 0, file: "", chapter: "1", text: "Memo from first reading."},
          ];
          for (const [i, record] of records.entries()) {
            localStorage.setItem(prefix + i, JSON.stringify({
              row, date: "2030-01-01T10:00:00Z", party: "vendor", ...record
            }));
          }
        }""",
        {"row": old, "check": check, "original": first["implementation"]},
    )
    case["version"] = "Version v1.1 2030-01-02 09:00"
    first.update(ref="1(1)", item=1)
    new = row_keys([first])[0]
    (src / "row_was.json").write_text(json.dumps({old: new}), encoding="utf-8")
    source = src / "spec.md"
    original = source.read_text(encoding="utf-8")
    source.write_text(original.replace("1 ", "1\n(1)\n• ", 1), encoding="utf-8")
    case_path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    build.run(folder, True)
    count = build.lint(folder)
    page.reload()
    renumbered = page.locator(f'article[data-row="{new}"]')
    result = (
        count,
        renumbered.locator("ul.checks input").first.is_checked(),
        renumbered.locator(".rowMemoHistory p").inner_text(),
        renumbered.locator(".own p").first.inner_text(),
        renumbered.locator(".cellHead sup").inner_text(),
    )

    # Assert
    assert result == (
        24,
        True,
        "Memo from first reading.",
        "Display tested.",
        {"ja": "1 つ目", "en": "item 1"}[case["lang"]],
    )


def click_empty_space(page):
    page.locator("header h1").click()


def tab_out(page):
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")


def switch_window(page):
    other = page.context.new_page()
    other.bring_to_front()
    page.bring_to_front()


def reload_page(page):
    page.reload()


@pytest.mark.parametrize(
    "leave, expected",
    [
        (click_empty_space, (1, "")),
        (tab_out, (1, "")),
        (switch_window, (0, MEMO)),
        (reload_page, (0, MEMO)),
    ],
)
def test_row_memo_exit_only_saves_inside_the_page(paper, browser_page, leave, expected):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    page.locator('.party label:has(input[value="client"])').click()
    open_memo(page).fill(MEMO)

    # Act
    leave(page)
    state = (
        page.locator(".rowMemoHistory p").count(),
        page.locator(".rowMemo textarea").first.input_value(),
    )

    # Assert
    assert state == expected


def test_rejected_delivery_stays_local_and_does_not_stop_the_queue(
    paper, served_paper, browser_page
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto(served_paper)
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.mkdir(parents=True, exist_ok=True)
    save(page, "A note that conflicts with a saved delivery.")
    warning = page.locator(".rowMemo .saveFault").first
    warning.wait_for(state="visible")
    queued = page.evaluate("""() => JSON.parse(localStorage.getItem(
        Object.keys(localStorage).find(key => key.startsWith('specsheet-note-outbox/'))))""")
    save(page, MEMO)
    notes.rename(notes.with_suffix(".blocked"))
    conflict = {**queued, "item": {**queued["item"], "text": "Already received."}}
    notes.write_text(json.dumps(conflict) + "\n", encoding="utf-8")

    # Act
    page.reload()
    page.wait_for_function("""() => Object.keys(localStorage).some(key =>
        key.startsWith('specsheet-note-outbox/') && JSON.parse(localStorage.getItem(key)).refused)""")
    page.wait_for_function("""() => Object.keys(localStorage).filter(key =>
        key.startsWith('specsheet-note-outbox/')).length === 1""")
    stored = [
        json.loads(line)["item"]["text"] for line in notes.read_text().splitlines()
    ]

    # Assert
    assert (stored, warning.is_visible()) == (["Already received.", MEMO], True)


def test_shared_tick_and_memo_retry_together_in_order(
    paper, served_paper, browser_page
):
    # Arrange
    folder, lang = paper
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["version"] = "version v1.0 2030-01-01 09:00"
    check = {
        "en": "Confirmed the number was shown on the screen.",
        "ja": "画面に番号が出たことを確認した",
    }[lang]
    for row in case["rows"]:
        row["checks"] = [check]
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(folder, True)
    page = browser_page
    page.goto(served_paper)
    page.locator('.party label:has(input[value="client"])').click()
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.mkdir(parents=True, exist_ok=True)
    tick = page.locator("ul.checks input").first
    tick.check()
    save(page, MEMO)
    page.locator(".rowMemo .saveFault").first.wait_for(state="visible")

    # Act
    notes.rename(notes.with_suffix(".blocked"))
    page.reload()
    page.locator(".rowMemo .saveFault").first.wait_for(state="hidden")
    page.wait_for_function("""() => !Object.keys(localStorage).some(
        key => key.startsWith('specsheet-note-outbox/'))""")
    stored = [json.loads(line) for line in notes.read_text().splitlines()]
    kinds = [record["item"].get("kind") for record in stored]
    scopes = {record["scope"] for record in stored}

    # Assert
    assert (kinds, len(scopes)) == (["confirm", None], 1)


def test_unchanged_poll_keeps_the_focused_memo_button(
    paper, served_paper, browser_page
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto(served_paper)
    save(page, MEMO)
    notes = folder / ".scitex/specsheet/notes.jsonl"
    page.wait_for_function("""() => !Object.keys(localStorage).some(
        key => key.startsWith('specsheet-note-outbox/'))""")
    original = page.locator(".rowMemoHistory section button").first
    original.focus()

    # Act
    with page.expect_response(
        lambda r: "/api/notes?scope=" in r.url and r.request.method == "GET",
        timeout=10_000,
    ) as poll:
        page.evaluate("window.dispatchEvent(new Event('online'))")
    poll.value.finished()
    focused = original.evaluate("""async button => {
        await new Promise(resolve => requestAnimationFrame(resolve));
        return document.activeElement === button;
    }""")

    # Assert
    assert (notes.is_file(), focused) == (True, True)


def is_memo_poll(request):
    return (
        request.method == "GET"
        and "/api/notes?scope=" in request.url
        and ("%22marks%22" not in request.url)
    )


def test_memo_poll_resumes_after_a_stalled_read(paper, served_paper, browser_page):
    # Arrange
    folder, _ = paper
    page = browser_page
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.parent.mkdir(parents=True, exist_ok=True)

    # Act
    with notes.open("a", encoding="utf-8") as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        with page.expect_event("requestfailed", is_memo_poll, timeout=15_000):
            page.goto(served_paper, wait_until="domcontentloaded")
    with page.expect_response(lambda response: is_memo_poll(response.request)) as retry:
        page.evaluate("window.dispatchEvent(new Event('online'))")

    # Assert
    assert retry.value.ok


def is_note_delivery(request):
    return request.method == "POST" and request.url.endswith("/api/notes")


@contextmanager
def wait_for_memo_lock(page):
    yield
    page.wait_for_function("""async () => (await navigator.locks.query()).pending.some(
        lock => lock.name.startsWith('specsheet-note-outbox/'))""")


@pytest.mark.parametrize("has_locks", [True, False], ids=["web-locks", "without-locks"])
def test_tabs_take_turns_delivering_memos(paper, served_paper, browser_page, has_locks):
    # Arrange
    folder, _ = paper
    first = browser_page
    # Loopback HTTP exposes Web Locks, unlike an ordinary HTTP host.
    first.context.add_init_script(
        "Object.defineProperty(navigator, 'locks', {value: "
        + {True: "navigator.locks", False: "undefined"}[has_locks]
        + "})"
    )
    second = first.context.new_page()
    for page in (first, second):
        with page.expect_response(lambda response: is_memo_poll(response.request)):
            page.goto(served_paper)
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.parent.mkdir(parents=True, exist_ok=True)
    first_text = "Look at the power light again."
    requests = []
    first.context.on("request", requests.append)
    second_started = {
        True: wait_for_memo_lock,
        False: lambda page: page.expect_request(is_note_delivery),
    }[has_locks]

    # Act
    with notes.open("a", encoding="utf-8") as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        with first.expect_request(is_note_delivery):
            save(first, first_text)
        second.wait_for_function("""() => Object.keys(localStorage).some(
            key => key.startsWith('specsheet-note-outbox/'))""")
        with second_started(second):
            save(second, MEMO)
    second.wait_for_function("""() => !Object.keys(localStorage).some(
        key => key.startsWith('specsheet-note-outbox/'))""")
    delivered = [
        request.post_data_json for request in requests if is_note_delivery(request)
    ]
    stored = [json.loads(line) for line in notes.read_text().splitlines()]
    attempts = [(record["item"]["text"], record["delivery"]) for record in delivered]
    persisted = [(record["item"]["text"], record["delivery"]) for record in stored]

    # Assert
    assert (
        [words for words, _ in persisted],
        len({delivery for _, delivery in persisted if delivery}),
        set(attempts),
        has_locks or sum(words == first_text for words, _ in attempts) >= 2,
    ) == ([first_text, MEMO], 2, set(persisted), True)
