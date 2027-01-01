"""Inspection of source PDF files from the command line."""

import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main

ROOT = Path(__file__).resolve().parents[3]
SAMPLE_PDF = ROOT / "examples/sample_project/docs/spec.pdf"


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
    source = ROOT / "src"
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
