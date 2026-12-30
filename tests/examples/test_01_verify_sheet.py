"""The example must report the changed word."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def source_cli(tmp_path):
    command = tmp_path / "scitex-specsheet"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m scitex_specsheet "$@"\n')
    command.chmod(0o755)
    return {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(ROOT / "src"),
        "SCITEX_SPECSHEET_TITLES": "Requirements",
    }


def test_the_example_finds_the_difference(source_cli):
    # Arrange
    example = ROOT / "examples/01_verify_sheet.sh"
    # Act
    result = subprocess.run(
        ["bash", str(example)],
        env=source_cli,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Assert
    assert (
        result.returncode,
        "FAIL: sheet.html, 1 findings" in result.stdout,
        "Verifier exit code: 1" in result.stdout,
        "no column" in result.stdout,
    ) == (0, True, True, False)


def test_the_example_reports_a_missing_command(tmp_path):
    # Arrange
    env = {**os.environ, "PATH": str(tmp_path)}
    # Act
    result = subprocess.run(
        ["/bin/bash", str(ROOT / "examples/01_verify_sheet.sh")],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    # Assert
    assert (
        result.returncode,
        "Install scitex-specsheet" in result.stderr,
    ) == (127, True)


def test_the_readme_example_records_and_checks_a_pass(source_cli):
    # Arrange
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("### Verify a sheet and check its saved pass", 1)[1]
    shell_block = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    # Act
    result = subprocess.run(
        ["bash", "-eu"],
        input=shell_block[1],
        env=source_cli,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Assert
    assert (result.returncode, result.stdout.splitlines()) == (
        0,
        ["PASS: sheet.html, 0 findings", "PASS"],
    )
