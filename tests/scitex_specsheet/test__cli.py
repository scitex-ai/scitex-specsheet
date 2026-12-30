"""CLI behavior and actionable first-run errors with invented inputs."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from shutil import copyfile, which

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet.pages.quotes import quote_report
from scitex_specsheet.verify import digest, store, version

SAMPLE_PDF = (
    Path(__file__).resolve().parents[2] / "examples/sample_project/docs/spec.pdf"
)


def test_inspect_refuses_a_non_pdf_with_a_message(tmp_path):
    # Arrange
    document = tmp_path / "spec.md"
    document.write_text("The kiosk shall print a receipt.", encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["spec", "inspect", str(document)])
    # Assert
    assert (result.exit_code, result.output.splitlines()[0]) == (
        1,
        "Error: spec.md: could not inspect PDF",
    )


def test_inspect_explains_how_to_get_missing_poppler(tmp_path):
    # Arrange
    # Act
    result = CliRunner().invoke(
        main, ["spec", "inspect", str(SAMPLE_PDF)], env={"PATH": str(tmp_path)}
    )
    # Assert
    assert (result.exit_code, result.output.strip()) == (
        1,
        "Error: pdftotext was not found. Install Poppler for PDF inspection.",
    )


def test_inspect_accepts_an_extensionless_pdf(tmp_path):
    # Arrange
    pdf = tmp_path / "specification"
    copyfile(SAMPLE_PDF, pdf)
    # Act
    result = CliRunner().invoke(main, ["spec", "inspect", str(pdf)])
    # Assert
    assert (result.exit_code, "pages with pictures:" in result.output) == (0, True)


@pytest.mark.parametrize("filename", ["-raw", "-list"])
def test_inspect_uses_option_like_filenames_as_paths(tmp_path, filename):
    # Arrange
    copyfile(SAMPLE_PDF, tmp_path / filename)
    source = Path(__file__).resolve().parents[2] / "src"
    env = {**os.environ, "PYTHONPATH": str(source)}
    # Act
    result = subprocess.run(
        [sys.executable, "-m", "scitex_specsheet", "spec", "inspect", "--", filename],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    # Assert
    assert (result.returncode, "pages with pictures:" in result.stderr) == (
        0, True,
    ), (result.stdout, result.stderr)


@pytest.fixture(params=["pdfimages", "pdftotext"])
def missing_poppler(request, tmp_path):
    tool = request.param
    if tool == "pdftotext":
        pdfimages = which("pdfimages")
        if pdfimages is None:
            pytest.skip("pdfimages is needed to reach the pdftotext call")
        (tmp_path / "pdfimages").symlink_to(pdfimages)
    return tool


def test_verify_explains_how_to_get_missing_poppler(tmp_path, missing_poppler):
    # Arrange
    sheet = tmp_path / "sheet.html"
    sheet.write_text(
        "<div class='columns'><div>Specification</div></div>"
        "<article><div>The kiosk shall print a receipt.</div></article>",
        encoding="utf-8",
    )
    # Act
    result = CliRunner().invoke(
        main, ["sheet", "verify", str(sheet), str(SAMPLE_PDF)], env={"PATH": str(tmp_path)}
    )
    # Assert
    assert (result.exit_code, result.output.strip()) == (
        1,
        f"Error: FAIL: not examined: {missing_poppler} was not found. Install Poppler for PDF verification.",
    )


def test_verify_explains_a_corrupt_pdf(tmp_path):
    # Arrange
    spec = tmp_path / "spec.md"
    spec.write_text("The kiosk shall print a receipt.", encoding="utf-8")
    ours = tmp_path / "sheet.pdf"
    ours.write_text("not a PDF", encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "verify", str(ours), str(spec)])
    # Assert
    assert (result.exit_code, "FAIL: not examined:" in result.output) == (1, True)


@pytest.mark.parametrize(
    "sidecar,diagnostic",
    [
        ("[42]", "expected a list of settlement objects"),
        ("{}", "expected a list of settlement objects"),
        (
            '[{"kind":"picture","by":"Reader","reason":"Checked","file":"spec.pdf","page":1,"words":null}]',
            "picture words must be a list of strings",
        ),
        (
            '[{"kind":"moved","by":"Reader","reason":"Checked","text":null}]',
            "moved needs the affected text",
        ),
        (
            '[{"kind":"moved","by":null,"reason":"Checked","text":"A sentence"}]',
            "name who looked (by) and what they saw (reason)",
        ),
    ],
)
def test_verify_explains_a_malformed_settlement_sidecar(tmp_path, sidecar, diagnostic):
    # Arrange
    spec = tmp_path / "spec.md"
    line = "1. The kiosk shall print a receipt."
    spec.write_text(line + "\n", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    sheet.write_text(
        '<p>version v1.0 2030-01-01 09:00</p><div class="columns"><div>Specification</div></div>'
        f"<article><div>{line}</div></article>",
        encoding="utf-8",
    )
    (tmp_path / "sheet.html.settled.json").write_text(sidecar, encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "verify", str(sheet), str(spec)])
    # Assert
    expected = f"Error: FAIL: not examined: sheet.html.settled.json: {diagnostic}"
    assert (result.exit_code, result.output.startswith(expected)) == (1, True)


def test_verify_store_expands_the_specsheet_home(tmp_path):
    # Arrange
    env = {**os.environ, "HOME": str(tmp_path), "SCITEX_SPECSHEET_DIR": "~/my-specs"}
    # Act
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from scitex_specsheet.verify import store; print(store())",
        ],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    # Assert
    assert result.stdout.strip() == str(tmp_path / "my-specs/passes")


def test_multi_original_fix_advances_the_validator_version():
    # Arrange
    previous_fingerprint = "f50e0802d3bed114"
    # Act
    fingerprint = version()
    # Assert
    assert fingerprint != previous_fingerprint


@pytest.mark.parametrize("mode", ["sheet", "quotes"])
@pytest.mark.parametrize("sidecar,expected_status", [("[]", 0), ("{}", 1)])
def test_status_checks_settlements_in_a_previous_pass(
    tmp_path, mode, sidecar, expected_status
):
    # Arrange
    sheet = tmp_path / "sheet.pdf"
    copyfile(SAMPLE_PDF, sheet)
    notes = tmp_path / "sheet.pdf.settled.json"
    notes.write_text(sidecar, encoding="utf-8")
    record = {
        "mode": mode,
        "result": "PASS",
        "validator": version(),
        "file": str(sheet),
        "originals": [],
        "settled_sha256": digest(notes),
    }
    passes = store()
    passes.mkdir(parents=True)
    (passes / f"{digest(sheet)}.json").write_text(json.dumps(record), encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "status", str(sheet)])
    # Assert
    assert result.exit_code == expected_status


@pytest.mark.parametrize("options", [(), ("--quotes-only",)], ids=["complete", "quotes"])
def test_verify_starts_at_a_unique_phrase_in_markdown(tmp_path, options):
    # Arrange
    line = "2. The kiosk shall print a receipt."
    spec = tmp_path / "spec.md"
    spec.write_text(f"1. The kiosk starts at noon.\n{line}\n", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    markup = (
        f"<table><tr><th>Specification</th></tr><tr><td>{line}</td></tr></table>"
        if options
        else f'<div class="columns"><div>Specification</div></div><article><div>{line}</div></article>'
    )
    sheet.write_text(f"<p>version v1.0 2030-01-01 09:00</p>{markup}", encoding="utf-8")
    args = ["sheet", "verify", "--from", line, *options, str(sheet), str(spec)]
    # Act
    result = CliRunner().invoke(main, args)
    # Assert
    assert (result.exit_code, result.output.strip()) == (0, "PASS: sheet.html, 0 findings")


def test_an_invalid_title_pattern_keeps_help_available():
    # Arrange
    env = {**os.environ, "SCITEX_SPECSHEET_TITLES": "["}
    # Act
    result = subprocess.run(
        [sys.executable, "-m", "scitex_specsheet", "--help"],
        env=env, capture_output=True, text=True, check=False, timeout=10,
    )
    # Assert
    assert (result.returncode, "Usage:" in result.stdout) == (0, True), result.stderr


def test_verify_explains_how_to_fix_an_invalid_title_pattern(tmp_path):
    # Arrange
    sheet = tmp_path / "sheet.html"
    sheet.write_text("<p>Sample sheet.</p>", encoding="utf-8")
    original = tmp_path / "source.md"
    original.write_text("Print a receipt.", encoding="utf-8")
    # Act
    result = CliRunner().invoke(
        main, ["sheet", "verify", str(sheet), str(original)],
        env={"SCITEX_SPECSHEET_TITLES": "["},
    )
    # Assert
    assert (
        result.exit_code,
        "SCITEX_SPECSHEET_TITLES is invalid" in result.output,
        "Correct the pattern or unset the variable" in result.output,
    ) == (1, True, True), result.output


@pytest.fixture(params=["quotes", "anchor"])
def partial_sheet(request, tmp_path):
    first = "1. The kiosk prints a receipt."
    second = "2. The kiosk shows the time."
    original = tmp_path / "source.md"
    original.write_text(f"{first}\n{second}\n", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    if request.param == "quotes":
        markup = f"<table><tr><th>Specification</th></tr><tr><td>{first}</td></tr></table>"
        options = ["--quotes-only"]
        expected = "This pass covers only the quoted text."
    else:
        markup = (
            "<p>version v1.0 2030-01-01 09:00</p><div class='columns'>"
            f"<div>Specification</div></div><article><div>{second}</div></article>"
        )
        options = ["--from", second]
        expected = f"Verification started at {second!r}."
    sheet.write_text(markup, encoding="utf-8")
    return sheet, original, options, expected


def test_saved_status_shows_the_scope_of_a_partial_pass(partial_sheet):
    # Arrange
    sheet, original, options, expected = partial_sheet
    runner = CliRunner()
    # Act
    checked = runner.invoke(main, ["sheet", "verify", *options, str(sheet), str(original)])
    status = runner.invoke(main, ["sheet", "status", str(sheet)])
    # Assert
    assert (
        checked.exit_code,
        status.exit_code,
        status.output.splitlines(),
    ) == (0, 0, ["PASS", expected]), (checked.output, status.output)


@pytest.mark.parametrize(
    "contents, same_sheet",
    [
        ("{", False),
        ("[]", False),
        ("{}", False),
        ('{"notes":42}', True),
        ('{"settled_sha256":"x"}', True),
    ],
)
def test_verify_names_the_damaged_saved_record_and_how_to_recover(tmp_path, contents, same_sheet):
    # Arrange
    line = "1. The kiosk prints a receipt."
    original = tmp_path / "source.md"
    original.write_text(line, encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    sheet.write_text(
        "<p>version v1.0 2030-01-01 09:00</p><div class='columns'>"
        f"<div>Specification</div></div><article><div>{line}</div></article>",
        encoding="utf-8",
    )
    store().mkdir(parents=True)
    name = f"{digest(sheet)}.json" if same_sheet else "unrelated.json"
    damaged = store() / name
    damaged.write_text(contents, encoding="utf-8")
    args = ["sheet", "verify", str(sheet), str(original)]
    runner = CliRunner()
    # Act
    result = runner.invoke(main, args)
    moved = damaged.rename(tmp_path / "preserved-record.json")
    retried = runner.invoke(main, args)
    # Assert
    assert (
        result.exit_code,
        f"{damaged}: invalid saved verification record" in result.output,
        "Move it out of the passes folder and verify again" in result.output,
        moved.read_text(encoding="utf-8"),
        retried.exit_code,
    ) == (1, True, True, contents, 0), (result.output, retried.output)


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
    assert (
        result.exit_code,
        "use a unique subtitle filename such as captions.vtt" in result.output,
        archive.exists(),
    ) == (1, True, False), result.output


def test_quote_report_names_a_source_file_with_invalid_utf8(tmp_path):
    # Arrange
    case = {"spec_text": "spec.md", "rows": [{"spec": "The kiosk prints a receipt."}]}
    (tmp_path / "spec.md").write_bytes(bytes([255]))
    # Act
    # Assert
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
    assert (result.exit_code, "case.rows must be a non-empty list" in result.output) == (
        1, True,
    ), result.output


def test_export_explains_an_unusable_archive_name(incomplete_page):
    # Arrange
    archive = incomplete_page.parent / "reading sheet.zip"
    # Act
    result = CliRunner().invoke(
        main, ["page", "export", "--zip", str(archive), str(incomplete_page)]
    )
    # Assert
    assert (
        result.exit_code,
        "choose a name without spaces such as reading-sheet.zip" in result.output,
    ) == (1, True), result.output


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
    assert (
        result.exit_code,
        f"{record_path}: invalid saved verification record" in result.output,
        "Move it out of the passes folder" in result.output,
        "scitex-specsheet sheet validate" in result.output,
    ) == (1, True, True, True), result.output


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
    assert (
        result.exit_code, "invalid saved verification record" in result.output
    ) == (1, True), result.output


@pytest.fixture(params=[False, True], ids=["missing-src", "arbitrary-html"])
def incomplete_sheet(request, tmp_path):
    folder = tmp_path / "-my sheet"
    folder.mkdir()
    if request.param:
        (folder / "src").mkdir()
    (folder / "index.html").write_text("<p>Sample page.</p>", encoding="utf-8")
    return folder


def test_add_explains_an_incomplete_sheet(incomplete_sheet):
    # Arrange
    folder = incomplete_sheet
    # Act
    result = CliRunner().invoke(main, ["sheet", "add", "--", str(folder)])
    # Assert
    assert (
        result.exit_code,
        "choose a built SpecSheet folder with index.html and src/" in result.output,
        "scitex-specsheet page build" in result.output,
    ) == (1, True, True), result.output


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
    assert (
        result.returncode,
        "regular file" in result.stderr,
        "SCITEX_SPECSHEET_KEY_FILE" in result.stderr,
        folder.stat().st_mode,
    ) == (1, True, True, mode), result.stderr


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
    # Arrange
    options = tuple(args)
    # Act
    result = run_gui(tmp_path, *options)
    # Assert
    assert (
        result.returncode in (1, 2),
        message in result.stderr,
        "Traceback" in result.stderr,
    ) == (True, True, False), result.stderr


def test_serve_suggests_another_port_when_in_use(tmp_path):
    # Arrange
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        # Act
        result = run_gui(tmp_path, "--port", str(listener.getsockname()[1]))
    # Assert
    assert (
        result.returncode,
        "Choose an available port with --port" in result.stderr,
        "Traceback" in result.stderr,
    ) == (1, True, False), result.stderr
