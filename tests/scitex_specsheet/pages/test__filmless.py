"""A finished 24-row reading sheet can hold memos without a film."""

import fcntl
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

import pytest
from test_render_agreed import browser_page, print_text

from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.readability import read
from scitex_specsheet.pages.render import page_file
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


def test_an_unfinished_added_point_survives_reload_and_close(paper, browser_page):
    # Arrange
    folder, _ = paper
    case_file = folder / "src/case.json"
    case = json.loads(case_file.read_text(encoding="utf-8"))
    case["every_row"] = True
    case["version"] = "Version v1.0 2030-01-01 09:00"
    case_file.write_text(json.dumps(case), encoding="utf-8")
    build.run(folder, True)
    page = browser_page
    address = (folder / "index.html").as_uri()
    page.goto(address)
    page.locator('.party label:has(input[value="client"])').click()
    row = page.locator("article").nth(1)
    add = row.locator(".addItem")
    draft = row.locator(".itemDraft")
    check = "Check the lamp"
    add.click()
    draft.fill(check)
    draft.press("Enter")

    # Act
    page.reload()
    recovered = draft.input_value()
    wrong_row = page.locator("article").first.locator(".itemDraft").count()
    context = page.context
    page.close()
    reopened = context.new_page()
    reopened.goto(address)
    restored = reopened.locator(".itemDraft")
    after_close = restored.input_value()
    listed_before_save = (
        reopened.locator("ul.checks").get_by_text(check, exact=True).count()
    )
    reopened.screenshot(path=folder / "added-point-draft.png")
    shared_before_save = check in memo_letter(reopened)
    restored.press("Control+Enter")
    reopened.reload()
    after_save = restored.count()
    saved = (
        reopened.locator("article")
        .nth(1)
        .locator("ul.checks")
        .get_by_text(check, exact=True)
        .count()
    )
    reopened.screenshot(path=folder / "added-point.png")

    # Assert
    assert (
        recovered,
        wrong_row,
        after_close,
        listed_before_save,
        shared_before_save,
        after_save,
        saved,
    ) == (
        check + "\n",
        0,
        check + "\n",
        0,
        False,
        0,
        1,
    )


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
    row = page.locator("article[data-row]").first
    row_key = row.get_attribute("data-row")
    row_history = row.locator(".rowMemoHistory")
    save(page, MEMO)
    row_history.get_by_text(MEMO, exact=True).wait_for()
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
    row_note = row_history.get_by_text(MEMO, exact=True)
    row_note.wait_for()
    film = page.locator("video").get_attribute("src")
    row_note.scroll_into_view_if_needed()
    page.screenshot(path=folder / f"row-memo-with-film-{lang}.png")
    row_note.click()
    edit = row_history.locator("textarea")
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
    history = row_history.get_by_text(updated, exact=True)
    history.wait_for()

    # Assert
    assert (film, [(n["row"], n["text"]) for n in exported], history.inner_text()) == (
        "src/kiosk.mp4",
        [(row_key, MEMO), (row_key, updated)],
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


@pytest.mark.parametrize("edited", ["Corrected memo", ""])
def test_legacy_film_memo_stays_one_thread_after_chapter_moves(browser_page, edited):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "date": "2026-01-01T00:00:00Z",
        "file": "kiosk.mp4",
        "chapter": "Display",
        "time": 12,
        "text": "First memo",
    }
    second = dict(first, rev=2, date="2026-01-01T00:01:00Z", time=22, text=edited)

    # Act
    visible = page.evaluate(
        "notes => [...new Map(groupMemos(notes).map(n => [n.thread, n.text])).values()]",
        [first, second],
    )

    # Assert
    assert visible == [edited]


def test_legacy_revision_keeps_its_explicit_edit_when_the_first_version_arrives(
    browser_page,
):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {"id": 1, "rev": 1, "date": "2026-01-01T00:00:00Z", "text": "First"}
    second = dict(first, rev=2, date="2026-01-01T00:01:00Z", text="Corrected")

    # Act
    visible = page.evaluate(
        """([first, second]) => {
          const [seen] = groupMemos([second]);
          const deletion = {...second, rev:3, date:"2026-01-01T00:02:00Z", text:"",
                            thread:seen.thread, predecessor:seen.oldKey};
          return [...new Map(groupMemos([first, second, deletion]).map(n =>
            [n.thread, n.text])).values()];
        }""",
        [first, second],
    )

    # Assert
    assert visible == [""]


def test_cross_party_legacy_edit_after_collision_keeps_both_originals(browser_page):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "date": "2026-01-01T00:00:00Z",
        "row": "example",
        "time": 0,
        "party": "client",
        "text": "Check display",
    }
    other = dict(first, date="2026-01-01T00:00:01Z", party="vendor", text="Check print")
    edit = dict(other, date="2026-01-01T00:00:02Z", rev=2, text="Display confirmed")

    # Act
    grouped = page.evaluate(
        "notes => groupMemos(notes).map(n => [n.text, !!n.uncertain])",
        [first, other, edit],
    )

    # Assert
    assert grouped == [
        ["Check display", False],
        ["Check print", False],
        ["Display confirmed", True],
    ]


@pytest.mark.parametrize(
    "other_rows,expected",
    [
        (["previous"], [""]),
        (["separate"], ["", "Check display"]),
        (["previous", "separate"], ["", "Check display"]),
    ],
    ids=["renamed-row", "later-root", "renamed-row-and-later-root"],
)
def test_old_edit_follows_its_row_when_legacy_roots_arrive(
    browser_page, other_rows, expected
):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "row": "example",
        "date": "2026-01-01T00:00:00Z",
        "text": "Check display",
    }
    later = [dict(first, row=row) for row in other_rows]

    # Act
    visible = page.evaluate(
        """([first, later]) => {
          const predecessor = legacyThread(first);
          const deletion = {...first, rev:2, date:"2026-01-01T00:00:10Z", text:"",
                            thread:predecessor, predecessor};
          const place = n => ({...n, row:n.row === "previous" ? "example" : n.row});
          const grouped = groupMemos([first, deletion, ...later], place);
          return [...new Map(grouped.map(n => [n.thread, n.text])).values()];
        }""",
        [first, later],
    )

    # Assert
    assert visible == expected


def test_legacy_import_uses_the_number_assigned_by_an_older_browser(browser_page):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "row": "example",
        "date": "2026-01-01T00:00:00Z",
        "text": "Check display",
    }
    edit = dict(first, rev=2, date="2026-01-01T00:01:00Z", text="")

    # Act
    result = page.evaluate(
        """([first, existing, edit]) => {
          const before = groupMemos([existing]);
          const added = importedMemos([first, edit], before, n => n.row);
          const repeat = importedMemos([first, edit], [...before, ...added], n => n.row);
          const latest = [...new Map([...before, ...added].map(n => [n.thread, n])).values()];
          return [latest.map(n => [n.id, n.text]), repeat.length];
        }""",
        [first, dict(first, id=10), edit],
    )

    # Assert
    assert result == [[[10, ""]], 0]


def send_film_memo(page, words):
    page.locator('.party label:has(input[value="client"])').click()
    page.locator("#entry").fill(words)
    page.keyboard.press("Control+Enter")


def add_test_film(folder):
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
            str(folder / "src/kiosk.mp4"),
        ],
        check=True,
    )
    case = json.loads((folder / "src/case.json").read_text(encoding="utf-8"))
    for row in case["rows"]:
        row["clips"] = []
    case["rows"][0]["clips"] = [
        {"id": "screen", "start": 0, "title": "Read the display"}
    ]
    write_case(folder, video="kiosk.mp4", rows=case["rows"])
    build.run(folder, True)


def hide_other_memos(route):
    if route.request.method == "GET":
        route.fulfill(json=[])
    else:
        route.continue_()


@pytest.mark.parametrize(
    "prepare,send,history",
    [
        pytest.param(lambda folder: None, save, ".rowMemoHistory", id="row"),
        pytest.param(add_test_film, send_film_memo, "#historyList", id="film"),
    ],
)
def test_separate_browsers_can_save_and_export_two_memos_with_the_same_number(
    paper, served_paper, browser_page, prepare, send, history
):
    # Arrange
    folder, lang = paper
    prepare(folder)
    first = browser_page
    other = first.context.browser.new_context()
    second = other.new_page()
    for page in (first, second):
        page.route("**/api/notes*", hide_other_memos)
        page.goto(served_paper)

    # Act
    for page, words in ((first, "Check display"), (second, "Check print")):
        with page.expect_response(
            lambda response: (
                response.request.method == "POST"
                and response.url.endswith("/api/notes")
            )
        ):
            send(page, words)
    views = []
    for page in (first, second):
        page.unroute("**/api/notes*", hide_other_memos)
        page.reload()
        page.locator(history + " p").nth(1).wait_for()
        views.append(set(page.locator(history + " p").all_text_contents()))
    labels = first.locator(history + " small").all_text_contents()
    with first.expect_download() as saved:
        first.locator("#shareNotes").click()
    exported = json.loads(saved.value.path().read_text(encoding="utf-8"))["notes"]
    other.close()

    # Assert
    assert (
        views,
        {note["id"] for note in exported},
        {note["text"] for note in exported},
        all({"ja": "同じ番号", "en": "entry"}[lang] in label for label in labels),
    ) == (
        [{"Check display", "Check print"}] * 2,
        {1},
        {"Check display", "Check print"},
        True,
    )


def test_legacy_memos_with_the_same_number_can_be_edited_independently(
    paper, served_paper, browser_page
):
    # Arrange
    folder, _ = paper
    page = browser_page
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    row = row_keys(case["rows"])[0]
    log = folder / ".scitex/specsheet/notes.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {
            "item": {
                "id": 1,
                "rev": revision,
                "row": row,
                "file": "",
                "chapter": "Kiosk",
                "time": 0,
                "party": party,
                "text": words,
                "date": f"2026-01-01T00:00:0{second}.000Z",
            }
        }
        for second, (revision, party, words) in enumerate(
            [
                (1, "client", "Check display"),
                (1, "vendor", "Check print"),
            ]
        )
    ]
    page.goto(served_paper)
    scope = (
        page.locator("#notebook")
        .get_attribute("data-prefix")
        .removeprefix("specsheet-notes/v3/")
        .removesuffix("/")
    )
    log.write_text(
        "\n".join(json.dumps(dict(record, scope=scope)) for record in records) + "\n"
    )
    page.reload()
    page.locator('.party label:has(input[value="client"])').click()
    history = page.locator(".rowMemoHistory")

    # Act
    history.get_by_text("Check display", exact=True).click()
    history.locator("textarea").fill("Display confirmed")
    with page.expect_response(
        lambda response: (
            response.request.method == "POST" and response.url.endswith("/api/notes")
        )
    ):
        history.locator("textarea").press("Control+Enter")
    history.get_by_text("Display confirmed", exact=True).wait_for()
    case["rows"][0]["ref"] = "101"
    renamed = row_keys(case["rows"])[0]
    path.write_text(json.dumps(case), encoding="utf-8")
    (folder / "src/row_was.json").write_text(
        json.dumps({row: renamed}), encoding="utf-8"
    )
    build.run(folder, True)
    page.reload()
    history.get_by_text("Display confirmed", exact=True).wait_for()
    memos = set(history.locator("p").all_text_contents())

    # Assert
    assert memos == {"Display confirmed", "Check print"}


def test_memo_mail_honors_the_checkbox_for_each_duplicate_number(paper, browser_page):
    # Arrange
    folder, _ = paper
    write_case(folder, notes_mail="notes@example.com")
    add_test_film(folder)
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    first = {
        "id": 1,
        "rev": 1,
        "time": 0,
        "file": "kiosk.mp4",
        "chapter": "Read the display",
        "date": "2026-01-01T00:00:00Z",
        "party": "client",
        "text": "Check display",
    }
    other = dict(first, date="2026-01-01T00:00:01Z", text="Check print")
    page.evaluate(
        """records => {
          const prefix = document.querySelector("#notebook").dataset.prefix;
          records.forEach((record, index) =>
            localStorage.setItem(prefix + index, JSON.stringify(record)));
        }""",
        [first, other],
    )
    page.reload()
    mail = page.locator("#mailNotes")
    mail.evaluate("el => el.addEventListener('click', event => event.preventDefault())")

    # Act
    paper_notes = page.locator("#historyList section")
    paper_notes.filter(has_text="Check print").locator(".inExport input").uncheck()
    mail.click()
    body = parse_qs(urlsplit(mail.get_attribute("href")).query)["body"][0]

    # Assert
    assert ("Check display" in body, "Check print" in body) == (True, False)


def put_browser_memos(page, memos):
    page.evaluate(
        """memos => {
          const prefix = document.querySelector("#notebook").dataset.prefix;
          memos.forEach((memo, index) =>
            localStorage.setItem(prefix + index, JSON.stringify(memo)));
        }""",
        memos,
    )
    page.reload()


@pytest.mark.parametrize(
    "prepare,row_memo,history",
    [
        pytest.param(lambda folder: None, True, ".rowMemoHistory", id="row"),
        pytest.param(add_test_film, False, "#historyList", id="film"),
    ],
)
@pytest.mark.parametrize(
    "browser_second,page_second",
    [("10", "20"), ("20", "10")],
    ids=["browser-first", "page-first"],
)
def test_old_browser_and_embedded_memos_both_open(
    paper, browser_page, prepare, row_memo, history, browser_second, page_second
):
    # Arrange
    folder, _ = paper
    prepare(folder)
    path = folder / "index.html"
    case = json.loads((folder / "src/case.json").read_text(encoding="utf-8"))
    first = {
        "id": 1,
        "rev": 1,
        "time": 0,
        "file": "" if row_memo else "kiosk.mp4",
        "chapter": "Read the display",
        "date": f"2026-01-01T00:00:{browser_second}.000Z",
        "party": "client",
        "text": "Check display",
    }
    first.update({"row": row_keys(case["rows"])[0]} if row_memo else {})
    embedded = dict(
        first, date=f"2026-01-01T00:00:{page_second}.000Z", text="Check print"
    )
    page = browser_page
    page.goto(path.as_uri())
    put_browser_memos(page, [first])
    html = path.read_text(encoding="utf-8")
    marker = '<script type="application/json" id="savedRecords">'
    start = html.index(marker) + len(marker)
    end = html.index("</script>", start)
    path.write_text(
        html[:start] + json.dumps([embedded]) + html[end:], encoding="utf-8"
    )

    # Act
    page.reload()
    page.reload()
    memos = page.locator(f"{history} p").all_text_contents()

    # Assert
    assert sorted(memos) == ["Check display", "Check print"]


def paste_memo_letter(page, words):
    page.locator("#pasteChecks").click()
    page.locator("#pasteText").fill(words)
    add = page.locator("#pasteAdd")
    if add.is_enabled():
        add.click()
    page.locator("#checkPaste").evaluate("dialog => dialog.close()")


def memo_letter(page):
    page.locator("#shareChecks").click()
    words = page.locator("#mailText").input_value()
    page.locator("#checkShare").evaluate("dialog => dialog.close()")
    return words


def share_memo_file(page):
    with page.expect_download() as saved:
        page.locator("#shareNotes").click()
    return saved.value.path()


def open_memo_file(page, file):
    previous = page.locator("#storageInfo").text_content()
    page.locator("#importNotes").set_input_files(file)
    page.wait_for_function(
        "previous => document.querySelector('#storageInfo').textContent !== previous",
        arg=previous,
    )


@pytest.fixture
def paper_with_checks(paper):
    folder, lang = paper
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["version"] = "Version v1.0 2030-01-01 09:00"
    check = {
        "en": "Confirmed the number was shown on the screen.",
        "ja": "画面に番号が出たことを確認した",
    }[lang]
    for row in case["rows"]:
        row["checks"] = [check]
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(folder, True)
    yield paper


def test_review_sheet_renders_letter_exchange_controls(paper_with_checks):
    # Arrange
    folder, _ = paper_with_checks

    # Act
    html = (folder / "index.html").read_text(encoding="utf-8")

    # Assert
    assert all(f'id="{control}"' in html for control in ("shareChecks", "pasteChecks"))


@pytest.mark.parametrize(
    "share,receive",
    [(memo_letter, paste_memo_letter), (share_memo_file, open_memo_file)],
    ids=["letter", "json"],
)
def test_two_readers_exchange_identical_legacy_memos_on_different_rows(
    paper_with_checks, browser_page, share, receive
):
    # Arrange
    folder, _ = paper_with_checks
    path = (folder / "index.html").as_uri()
    first = browser_page
    first.goto(path)
    row_a, row_b = first.locator("article[data-row]").evaluate_all(
        "rows => rows.slice(0, 2).map(row => row.dataset.row)"
    )
    record = {
        "id": 1,
        "rev": 1,
        "time": 0,
        "file": "",
        "chapter": "Display",
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check the display",
    }
    put_browser_memos(first, [dict(record, row=row_a)])
    other = first.context.browser.new_context()
    second = other.new_page()
    second.goto(path)
    put_browser_memos(second, [dict(record, row=row_b)])
    share_a, share_b = share(first), share(second)

    # Act
    seen = []
    for page, shared in ((first, share_b), (second, share_a)):
        receive(page, shared)
        page.locator(".rowMemoHistory p").nth(1).wait_for()
        receive(page, shared)
        notes = json.loads(share_memo_file(page).read_text(encoding="utf-8"))["notes"]
        page.reload()
        rows = page.locator(".rowMemoHistory p").evaluate_all(
            "notes => notes.map(note => note.closest('article').dataset.row)"
        )
        seen.append((rows, len(notes), len({note["thread"] for note in notes})))
    first.screenshot(path=folder / "legacy-memos-after-exchange.png")
    other.close()

    # Assert
    assert seen == [([row_a, row_b], 2, 2)] * 2


@pytest.mark.parametrize(
    "share,receive",
    [(memo_letter, paste_memo_letter), (share_memo_file, open_memo_file)],
    ids=["letter", "json"],
)
@pytest.mark.parametrize("first_origin", ["local", "old-json", "old-paste", "old-061"])
@pytest.mark.parametrize("second_origin", ["local", "old-json", "old-paste", "old-061"])
def test_two_upgraded_readers_exchange_a_renumbered_legacy_memo(
    paper_with_checks, browser_page, share, receive, first_origin, second_origin
):
    # Arrange
    folder, _ = paper_with_checks
    path = (folder / "index.html").as_uri()
    first = browser_page
    first.goto(path)
    row = first.locator("article[data-row]").first.get_attribute("data-row")
    record = {
        "row": row,
        "file": "",
        "chapter": "Display",
        "time": 0,
        "rev": 1,
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check the display",
    }
    copies = {
        "local": dict(record, id=1),
        "old-json": dict(record, id=7),
        "old-paste": dict(record, id=8, date="2026-01-01T00:00:00.000Z"),
        "old-061": dict(
            record, id=9, date="2026-01-01T00:00:00.000Z", thread="1-2-3-4"
        ),
    }
    a, b = copies[first_origin], copies[second_origin]
    put_browser_memos(first, [a])
    with first.context.browser.new_context() as context:
        second = context.new_page()
        second.goto(path)
        put_browser_memos(second, [b])
        share_a, share_b = share(first), share(second)

        # Act
        seen = []
        for page, shared in ((first, share_b), (second, share_a)):
            for _ in range(2):
                page.locator("#storageInfo").evaluate("info => info.textContent = ''")
                receive(page, shared)
                page.reload()
                notes = json.loads(share_memo_file(page).read_text(encoding="utf-8"))[
                    "notes"
                ]
                seen.append([note["id"] for note in notes])

    # Assert
    assert seen == [[a["id"]]] * 2 + [[b["id"]]] * 2


@pytest.mark.parametrize("second_row", [0, 1], ids=["same-row", "different-rows"])
def test_letter_adds_only_the_unknown_thread(
    paper_with_checks, browser_page, second_row
):
    # Arrange
    folder, _ = paper_with_checks
    path = folder / "index.html"
    case = json.loads((folder / "src/case.json").read_text(encoding="utf-8"))
    rows = row_keys(case["rows"])
    first = {
        "id": 1,
        "rev": 1,
        "thread": "first",
        "row": rows[0],
        "time": 0,
        "file": "",
        "chapter": "",
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check display",
    }
    other = dict(first, id=2, thread="second", row=rows[second_row])
    sender = browser_page
    sender.goto(path.as_uri())
    put_browser_memos(sender, [first, other])
    sender.locator("#shareChecks").click()
    letter = sender.locator("#mailText").input_value()

    # Act
    receiver = sender.context.browser.new_context()
    target = receiver.new_page()
    target.goto(path.as_uri())
    put_browser_memos(target, [first])
    paste_memo_letter(target, letter)
    paste_memo_letter(target, letter)
    memos = target.locator(".rowMemoHistory p").evaluate_all(
        """notes => notes.map(note => [note.closest("article").dataset.row, note.textContent])"""
    )
    receiver.close()

    # Assert
    assert memos == [[rows[0], "Check display"], [rows[second_row], "Check display"]]


@pytest.mark.parametrize("copies", [1, 2], ids=["one-entry", "two-identical-entries"])
def test_old_memo_letter_can_be_opened_twice_in_new_page(
    paper_with_checks, browser_page, copies
):
    # Arrange
    folder, lang = paper_with_checks
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    row = page.locator("article[data-row]").first.get_attribute("data-row")
    put_browser_memos(
        page,
        [
            {
                "id": 1,
                "rev": 1,
                "thread": "first",
                "row": row,
                "time": 0,
                "file": "",
                "chapter": "",
                "date": "2026-01-01T00:00:10.000Z",
                "party": "client",
                "text": "Check display",
            }
        ],
    )
    heading, end = {
        "ja": ("行のメモ", "行のメモ / END"),
        "en": ("Row memos", "Row memos / END"),
    }[lang]
    entry = (
        f"▶ 0:00　1 [row:{row}]（Example Library 2026/01/01 00:00）\n｜Check display\n"
    )
    letter = f"確認事項のお知らせ\nQueue kiosk\nReading meeting\n{heading}\n{entry * copies}{end}\n"

    # Act
    paste_memo_letter(page, letter)
    paste_memo_letter(page, letter)
    memos = page.locator(".rowMemoHistory p").all_text_contents()

    # Assert
    assert memos == ["Check display"] * copies


def keep_old_export_choice(page, memo):
    page.evaluate(
        """memo => {
          const prefix = document.querySelector("#notebook").dataset.prefix;
          const scope = prefix.slice("specsheet-notes/v3/".length, -1);
          localStorage.setItem("specsheet-notes-left-out:" + scope,
                               JSON.stringify([legacyThread(memo)]));
        }""",
        memo,
    )


def exclude_first_memo(page, _memo):
    page.locator(".rowMemoHistory .inExport input").uncheck()


@pytest.mark.parametrize(
    "exclude,expected",
    [(keep_old_export_choice, [False, False]), (exclude_first_memo, [False, True])],
)
def test_legacy_export_exclusion_survives_another_roots_arrival(
    paper, browser_page, exclude, expected
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    first_row, second_row = page.locator("article[data-row]").evaluate_all(
        "rows => rows.slice(0, 2).map(row => row.dataset.row)"
    )
    first = {
        "id": 1,
        "rev": 1,
        "row": first_row,
        "time": 0,
        "file": "",
        "chapter": "",
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check display",
    }
    put_browser_memos(page, [first])
    exclude(page, first)

    # Act
    put_browser_memos(page, [first, dict(first, row=second_row)])
    choices = page.locator(".rowMemoHistory .inExport input").evaluate_all(
        "boxes => boxes.map(box => box.checked)"
    )

    # Assert
    assert choices == expected


def test_offline_edits_of_identical_legacy_memos_stay_on_their_own_rows(
    paper, browser_page
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto((folder / "index.html").as_uri())
    first_row, second_row = page.locator("article[data-row]").evaluate_all(
        "rows => rows.slice(0, 2).map(row => row.dataset.row)"
    )
    first = {
        "id": 1,
        "rev": 1,
        "row": first_row,
        "time": 0,
        "file": "",
        "chapter": "",
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check display",
    }
    second = dict(first, row=second_row)
    other_context = page.context.browser.new_context()
    other = other_context.new_page()
    other.goto((folder / "index.html").as_uri())
    put_browser_memos(page, [first])
    put_browser_memos(other, [second])

    # Act
    edits = [first, second]
    for view, text in ((page, "Display checked"), (other, "Print checked")):
        view.locator('.party label:has(input[value="client"])').click()
        view.locator(".rowMemoHistory p").click()
        box = view.locator(".rowMemoHistory textarea")
        box.fill(text)
        box.press("Control+Enter")
        view.get_by_text(text, exact=True).wait_for()
        edits.append(
            view.evaluate(
                """() => Object.keys(localStorage)
              .filter(key => key.startsWith(document.querySelector("#notebook").dataset.prefix))
              .map(key => JSON.parse(localStorage.getItem(key)))
              .find(note => note.rev === 2)"""
            )
        )
    put_browser_memos(page, edits)
    result = page.locator(".rowMemoHistory p").all_text_contents()
    other_context.close()

    # Assert
    assert result == ["Display checked", "Print checked"]


def test_renamed_legacy_memo_stays_out_after_edit(paper, browser_page):
    # Arrange
    folder, _ = paper
    page = browser_page
    url = (folder / "index.html").as_uri()
    page.goto(url)
    first_row, second_row = page.locator("article[data-row]").evaluate_all(
        "rows => rows.slice(0, 2).map(row => row.dataset.row)"
    )
    old_row = "previous-display-row"
    (folder / "src/row_was.json").write_text(
        json.dumps({old_row: first_row}), encoding="utf-8"
    )
    build.run(folder, True)
    page.reload()
    first = {
        "id": 1,
        "rev": 1,
        "row": old_row,
        "time": 0,
        "file": "",
        "chapter": "",
        "date": "2026-01-01T00:00:10.000Z",
        "party": "client",
        "text": "Check display",
    }
    put_browser_memos(page, [first, dict(first, row=second_row)])
    page.locator('.party label:has(input[value="client"])').click()
    history = page.locator("article[data-row] .rowMemoHistory").first
    choice = history.locator(".inExport input")
    choice.uncheck()

    # Act
    history.get_by_text("Check display", exact=True).click()
    box = history.locator("textarea")
    box.fill("Display confirmed")
    box.press("Control+Enter")
    history.get_by_text("Display confirmed", exact=True).wait_for()
    included = choice.is_checked()

    # Assert
    assert included is False


def test_identical_legacy_memos_from_both_parties_stay_visible(browser_page):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "row": "example",
        "date": "2026-01-01T00:00:00Z",
        "party": "client",
        "text": "Check display",
    }
    second = dict(first, party="vendor")

    # Act
    count = page.evaluate(
        "notes => new Set(groupMemos(notes).map(n => n.thread)).size", [first, second]
    )

    # Assert
    assert count == 2


@pytest.mark.parametrize(
    "change",
    [{"party": "vendor"}, {"time": 17}, {"file": "print.mp4"}],
    ids=["writer", "playhead", "recording"],
)
def test_identical_legacy_film_memos_keep_distinct_shared_ids(browser_page, change):
    # Arrange
    page = browser_page
    page.add_script_tag(content=page_file("memo-threads.js", "en"))
    first = {
        "id": 1,
        "rev": 1,
        "date": "2026-01-01T00:00:00Z",
        "file": "kiosk.mp4",
        "chapter": "Display",
        "time": 12,
        "party": "client",
        "text": "Check display",
    }
    second = {**first, **change}

    # Act
    counts = page.evaluate(
        """([first, second]) => {
          const existing = groupMemos([first]), shared = groupMemos([second]);
          const added = importedMemos(shared, existing, note => note.row);
          const repeat = importedMemos(shared, [...existing, ...added], note => note.row);
          return [added.length, repeat.length];
        }""",
        [first, second],
    )

    # Assert
    assert counts == [1, 0]
