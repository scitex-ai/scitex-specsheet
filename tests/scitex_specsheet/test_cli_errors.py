"""First-run errors using invented files without building a page."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from shutil import which

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet.pages.quotes import quote_report
from scitex_specsheet.verify import digest, store, version

PAGE_VERBS = ("build", "lint", "export", "stills", "play")


@pytest.fixture
def incomplete_page(tmp_path):
    folder = tmp_path / "-reading sheet"
    (folder / "src").mkdir(parents=True)
    (folder / "index.html").write_text(
        '<section id="notebook"></section>', encoding="utf-8"
    )
    return folder


def page_args(verb, folder):
    destination = (
        ["--zip", str(folder.parent / "reading-sheet.zip")] if verb == "export" else []
    )
    return ["page", verb, *destination, "--", str(folder)]


@pytest.mark.parametrize("verb", PAGE_VERBS)
def test_page_names_the_malformed_case_file(incomplete_page, verb):
    # Arrange
    (incomplete_page / "src/case.json").write_text("{", encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, page_args(verb, incomplete_page))
    # Assert
    assert (
        result.exit_code,
        "case.json: invalid JSON at line" in result.output,
        "Fix the syntax" in result.output,
    ) == (1, True, True), result.output


@pytest.mark.parametrize("verb", PAGE_VERBS)
def test_page_explains_missing_ffprobe(incomplete_page, tmp_path, verb):
    # Arrange
    case = dict.fromkeys(("client", "vendor", "project", "title", "date"), "Sample")
    case.update(video="demo.mp4", rows=[{}])
    (incomplete_page / "src/case.json").write_text(json.dumps(case), encoding="utf-8")
    (incomplete_page / "src/demo.mp4").write_bytes(b"unreadable video")
    # Act
    result = CliRunner().invoke(
        main, page_args(verb, incomplete_page), env={"PATH": str(tmp_path)}
    )
    # Assert
    assert (
        result.exit_code,
        "ffprobe was not found. Install FFmpeg" in result.output,
    ) == (1, True), result.output


@pytest.mark.skipif(
    not which("ffprobe"), reason="ffprobe is needed to check corrupt video"
)
@pytest.mark.parametrize("verb", ("lint", "play"))
def test_page_explains_a_corrupt_video(incomplete_page, verb):
    # Arrange
    case = dict.fromkeys(("client", "vendor", "project", "title", "date"), "Sample")
    case.update(video="demo.mp4", rows=[{}])
    (incomplete_page / "src/case.json").write_text(json.dumps(case), encoding="utf-8")
    (incomplete_page / "src/demo.mp4").write_bytes(b"unreadable video")
    # Act
    result = CliRunner().invoke(main, page_args(verb, incomplete_page))
    # Assert
    assert (
        result.exit_code,
        "demo.mp4: could not read the video" in result.output,
        "replace any damaged file" in result.output,
    ) == (1, True, True), result.output


@pytest.mark.parametrize("filename", ["sub titles.vtt", "字幕.vtt"])
def test_export_explains_an_unusable_subtitle_name(incomplete_page, filename):
    # Arrange
    archive = incomplete_page.parent / "reading-sheet.zip"
    # Act
    result = CliRunner().invoke(
        main,
        [
            "page",
            "export",
            "--zip",
            str(archive),
            "--include",
            filename,
            str(incomplete_page),
        ],
    )
    # Assert
    assert result.exit_code == 1
    assert "use a unique subtitle filename such as captions.vtt" in result.output
    assert not archive.exists()


def test_quote_report_names_a_source_file_with_invalid_utf8(tmp_path):
    # Arrange
    case = {"spec_text": "spec.md", "rows": [{"spec": "The kiosk prints a receipt."}]}
    (tmp_path / "spec.md").write_bytes(bytes([255]))
    # Act / Assert
    with pytest.raises(UnicodeError, match="spec.md"):
        quote_report(case, tmp_path)


def test_stills_explains_a_null_row_list(incomplete_page):
    # Arrange
    case = dict.fromkeys(("client", "vendor", "project", "title", "date"), "Sample")
    case.update(video="demo.mp4", rows=None)
    (incomplete_page / "src/case.json").write_text(json.dumps(case), encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, page_args("stills", incomplete_page))
    # Assert
    assert result.exit_code == 1
    assert "case.rows must be a non-empty list" in result.output


def test_export_explains_an_unusable_archive_name(incomplete_page):
    # Arrange
    archive = incomplete_page.parent / "reading sheet.zip"
    # Act
    result = CliRunner().invoke(
        main, ["page", "export", "--zip", str(archive), str(incomplete_page)]
    )
    # Assert
    assert result.exit_code == 1
    assert "choose a name without spaces such as reading-sheet.zip" in result.output


@pytest.mark.parametrize(
    "record", ["{", "[]", "{}", '"PASS"', '{"result":"FAIL","findings":null}']
)
def test_status_explains_a_damaged_record(tmp_path, record):
    # Arrange
    sheet = tmp_path / "-sheet.html"
    sheet.write_text("<p>Sample sheet.</p>", encoding="utf-8")
    store().mkdir(parents=True)
    record_path = store() / f"{digest(sheet)}.json"
    record_path.write_text(record, encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "status", "--", str(sheet)])
    # Assert
    assert result.exit_code == 1
    assert f"{record_path}: invalid saved verification record" in result.output
    assert "Move it out of the passes folder" in result.output
    assert "scitex-specsheet sheet verify" in result.output


def test_status_rejects_an_empty_mapping_of_originals(tmp_path):
    # Arrange
    sheet = tmp_path / "sheet.html"
    sheet.write_text("<p>Sample sheet.</p>", encoding="utf-8")
    store().mkdir(parents=True)
    record = {
        "result": "PASS",
        "validator": version(),
        "originals": {},
        "settled_sha256": None,
    }
    (store() / f"{digest(sheet)}.json").write_text(json.dumps(record), encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "status", str(sheet)])
    # Assert
    assert result.exit_code == 1
    assert "invalid saved verification record" in result.output


@pytest.mark.parametrize(
    "has_src", [False, True], ids=["missing-src", "arbitrary-html"]
)
def test_add_explains_an_incomplete_sheet(tmp_path, has_src):
    # Arrange
    folder = tmp_path / "-my sheet"
    folder.mkdir()
    if has_src:
        (folder / "src").mkdir()
    (folder / "index.html").write_text("<p>Sample page.</p>", encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "add", "--", str(folder)])
    # Assert
    assert result.exit_code == 1
    assert "choose a built SpecSheet folder with index.html and src/" in result.output
    assert "scitex-specsheet page build" in result.output


def run_gui(tmp_path, *args, key_file=None):
    root = Path(__file__).resolve().parents[2]
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "src"),
        "SCITEX_SPECSHEET_DIR": str(tmp_path / "specsheet"),
        "SCITEX_SPECSHEET_KEY_FILE": str(key_file or tmp_path / "access.key"),
    }
    return subprocess.run(
        [sys.executable, "-m", "scitex_specsheet", "gui", "serve", *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def test_serve_explains_a_directory_used_as_a_key_file(tmp_path):
    # Arrange
    folder = tmp_path / "-key dir"
    folder.mkdir()
    mode = folder.stat().st_mode
    # Act
    result = run_gui(tmp_path, key_file=folder)
    # Assert
    assert result.returncode == 1
    assert (
        "regular file" in result.stderr and "SCITEX_SPECSHEET_KEY_FILE" in result.stderr
    )
    assert folder.stat().st_mode == mode


@pytest.mark.parametrize(
    "args, message",
    [
        (["--port", "65536"], "Invalid value for"),
        (["--host", "0.0.0.0"], "Use --host 127.0.0.1"),
        (
            ["--host", "http://127.0.0.1", "--client", "127.0.0.1"],
            "Give --host a local address",
        ),
    ],
)
def test_serve_explains_invalid_options(tmp_path, args, message):
    # Arrange / Act
    result = run_gui(tmp_path, *args)
    # Assert
    assert result.returncode in (1, 2)
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_serve_suggests_another_port_when_in_use(tmp_path):
    # Arrange
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        # Act
        result = run_gui(tmp_path, "--port", str(listener.getsockname()[1]))
    # Assert
    assert result.returncode == 1
    assert "Choose an available port with --port" in result.stderr
    assert "Traceback" not in result.stderr
