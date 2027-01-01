"""A finished 24-row reading sheet can hold memos without a film."""

import json
import os
import socket
import subprocess
import sys
import time

import pytest
from test_render_agreed import browser_page, print_text

from scitex_specsheet.pages import build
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
        "\n\n".join(row["spec"] for row in rows), encoding="utf-8"
    )
    (src / "case.json").write_text(json.dumps(case), encoding="utf-8")
    build.run(tmp_path, True)
    yield tmp_path, lang


def save(page, words):
    page.locator('.party label:has(input[value="client"])').click()
    page.locator(".rowMemo textarea").first.fill(words)
    page.keyboard.press("Control+Enter")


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
    save(page, MEMO)
    page.locator(".rowMemoHistory p").first.wait_for()
    page.screenshot(path=folder / f"no-film-{lang}-{width}.png")
    contents = page.evaluate("""() => ({
        visibleFilm: !!document.querySelector('aside').offsetWidth,
        filmKeys: document.querySelector('#keys').textContent.includes('Ctrl ＋ M'),
        rowEditors: document.querySelectorAll('article > .rowMemo textarea').length,
        saveVisible: document.querySelector('.rowMemo form button').getBoundingClientRect().right <= innerWidth,
        memo: document.querySelector('.rowMemoHistory p').textContent,
        canInclude: document.querySelectorAll('.rowMemoHistory input.inExport, .rowMemoHistory .inExport input').length
    })""")

    # Assert
    assert (contents, errors) == (
        {
            "visibleFilm": False,
            "filmKeys": False,
            "rowEditors": 24,
            "saveVisible": True,
            "memo": MEMO,
            "canInclude": 1,
        },
        [],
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


def test_shared_memo_reports_a_failed_save_and_recovers(
    paper, served_paper, browser_page
):
    # Arrange
    folder, _ = paper
    page = browser_page
    page.goto(served_paper)
    notes = folder / ".scitex/specsheet/notes.jsonl"
    notes.mkdir(parents=True, exist_ok=True)
    warning = page.locator(".rowMemo .saveFault").first

    # Act
    save(page, "The first save cannot reach the notes log.")
    warning.wait_for(state="visible")
    notes.rename(notes.with_suffix(".blocked"))
    save(page, MEMO)
    warning.wait_for(state="hidden")
    stored = [
        json.loads(line)["item"]["text"] for line in notes.read_text().splitlines()
    ]

    # Assert
    assert stored == [MEMO]
