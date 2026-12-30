import json
import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile, which

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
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
def test_inspect_uses_option_like_filenames_as_paths(tmp_path, monkeypatch, filename):
    # Arrange
    copyfile(SAMPLE_PDF, tmp_path / filename)
    monkeypatch.chdir(tmp_path)
    # Act
    result = CliRunner().invoke(main, ["spec", "inspect", "--", filename])
    # Assert
    assert (result.exit_code, "pages with pictures:" in result.output) == (0, True)


@pytest.mark.parametrize("tool", ["pdfimages", "pdftotext"])
def test_verify_explains_how_to_get_missing_poppler(tmp_path, tool):
    # Arrange
    sheet = tmp_path / "sheet.html"
    sheet.write_text(
        "<div class='columns'><div>Specification</div></div>"
        "<article><div>The kiosk shall print a receipt.</div></article>",
        encoding="utf-8",
    )
    if tool == "pdftotext":
        pdfimages = which("pdfimages")
        if pdfimages is None:
            pytest.skip("pdfimages is needed to reach the pdftotext call")
        (tmp_path / "pdfimages").symlink_to(pdfimages)
    # Act
    result = CliRunner().invoke(
        main, ["sheet", "verify", str(sheet), str(SAMPLE_PDF)], env={"PATH": str(tmp_path)}
    )
    # Assert
    assert (result.exit_code, result.output.strip()) == (
        1,
        f"Error: FAIL: not examined: {tool} was not found. Install Poppler for PDF verification.",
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


@pytest.mark.parametrize("quotes_only", [False, True])
def test_verify_starts_at_a_unique_phrase_in_markdown(tmp_path, quotes_only):
    # Arrange
    line = "2. The kiosk shall print a receipt."
    spec = tmp_path / "spec.md"
    spec.write_text(f"1. The kiosk starts at noon.\n{line}\n", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    markup = (
        f"<table><tr><th>Specification</th></tr><tr><td>{line}</td></tr></table>"
        if quotes_only
        else f'<div class="columns"><div>Specification</div></div><article><div>{line}</div></article>'
    )
    sheet.write_text(f"<p>version v1.0 2030-01-01 09:00</p>{markup}", encoding="utf-8")
    args = ["sheet", "verify", "--from", line, str(sheet), str(spec)]
    if quotes_only:
        args.append("--quotes-only")
    # Act
    result = CliRunner().invoke(main, args)
    # Assert
    assert (result.exit_code, result.output.strip()) == (0, "PASS: sheet.html, 0 findings")


def test_an_invalid_title_pattern_keeps_help_available(tmp_path):
    # Arrange
    env = {**os.environ, "SCITEX_SPECSHEET_TITLES": "["}
    sheet = tmp_path / "sheet.html"
    sheet.write_text("<p>Sample sheet.</p>", encoding="utf-8")
    original = tmp_path / "source.md"
    original.write_text("Print a receipt.", encoding="utf-8")
    # Act
    help_result = subprocess.run(
        [sys.executable, "-m", "scitex_specsheet", "--help"],
        env=env, capture_output=True, text=True, check=False, timeout=10,
    )
    verify = CliRunner().invoke(
        main, ["sheet", "verify", str(sheet), str(original)],
        env={"SCITEX_SPECSHEET_TITLES": "["},
    )
    # Assert
    assert help_result.returncode == 0, help_result.stderr
    assert "Usage:" in help_result.stdout
    assert verify.exit_code == 1
    assert "SCITEX_SPECSHEET_TITLES is invalid" in verify.output
    assert "Correct the pattern or unset the variable" in verify.output


@pytest.mark.parametrize("partial", ["quotes", "anchor"])
def test_saved_status_shows_the_scope_of_a_partial_pass(tmp_path, partial):
    # Arrange
    first = "1. The kiosk prints a receipt."
    second = "2. The kiosk shows the time."
    original = tmp_path / "source.md"
    original.write_text(f"{first}\n{second}\n", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    if partial == "quotes":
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
    runner = CliRunner()
    checked = runner.invoke(main, ["sheet", "verify", *options, str(sheet), str(original)])
    assert checked.exit_code == 0, checked.output
    # Act
    status = runner.invoke(main, ["sheet", "status", str(sheet)])
    # Assert
    assert (status.exit_code, status.output.splitlines()) == (0, ["PASS", expected])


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
    assert result.exit_code == 1
    assert f"{damaged}: invalid saved verification record" in result.output
    assert "Move it out of the passes folder and verify again" in result.output
    assert moved.read_text(encoding="utf-8") == contents
    assert retried.exit_code == 0, retried.output
