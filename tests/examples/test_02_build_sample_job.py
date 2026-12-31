"""The sample job must build into a page the screen can list."""

import os
import shutil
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
        "SCITEX_SPECSHEET_DIR": str(tmp_path / "specsheet"),
    }


needs_media_tools = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe", "pdftotext", "pdfimages")),
    reason="FFmpeg and Poppler are needed to build and lint the sample",
)


@needs_media_tools
def test_the_sample_job_builds_a_listed_sheet(tmp_path, source_cli):
    # Arrange
    home = Path(source_cli["SCITEX_SPECSHEET_DIR"])
    out = tmp_path / "-my project"
    # Act
    result = subprocess.run(
        ["bash", "-eu", "-s", "--", str(ROOT / "examples/02_build_sample_job.sh"), out.name],
        input='bash "$1" "$2"\nprintf "Quickstart continued\\n"\n',
        cwd=tmp_path,
        env=source_cli,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert
    [entry] = (home / "library").iterdir()
    built = entry / "index.html"
    assert (
        'id="notebook"' in built.read_text(encoding="utf-8"),
        (built.parent / "src/spec.pdf").read_bytes(),
        entry.is_symlink(),
        built.resolve(),
        f"Open {built.resolve()}" in result.stdout,
        result.stdout.splitlines()[-1],
    ) == (
        True, (out / "docs/spec.pdf").read_bytes(), True,
        out / ".scitex/specsheet/page/index.html", True, "Quickstart continued",
    )


def test_the_sample_job_reports_a_missing_cli_before_creating_output(tmp_path):
    # Arrange
    env = {**os.environ, "PATH": str(tmp_path)}
    out = tmp_path / "my-project"
    # Act
    result = subprocess.run(
        ["/bin/bash", str(ROOT / "examples/02_build_sample_job.sh"), str(out)],
        check=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    # Assert
    assert (
        result.returncode,
        "Install scitex-specsheet" in result.stderr,
        out.exists(),
    ) == (127, True, False)


@pytest.fixture
def sample_with_occupied_output(tmp_path, source_cli):
    out = tmp_path / "my project"
    out.mkdir()
    marker = out / ".keep"
    marker.write_text("Keep this file.", encoding="utf-8")
    result = subprocess.run(
        ["bash", str(ROOT / "examples/02_build_sample_job.sh"), str(out)],
        check=False,
        env=source_cli,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return result, marker


@needs_media_tools
def test_the_sample_job_refuses_a_populated_output_folder(sample_with_occupied_output):
    # Arrange
    result, _ = sample_with_occupied_output
    # Act
    outcome = result.returncode, result.stderr
    # Assert
    assert (outcome[0], "Choose a fresh folder or omit OUTPUT_FOLDER" in outcome[1]) == (1, True)


@needs_media_tools
def test_the_sample_job_preserves_a_populated_output_folder(sample_with_occupied_output):
    # Arrange
    _, marker = sample_with_occupied_output
    # Act
    remaining = list(marker.parent.iterdir()), marker.read_text(encoding="utf-8")
    # Assert
    assert remaining == ([marker], "Keep this file.")


@needs_media_tools
def test_the_bundled_sheet_quotes_the_full_specification(tmp_path, source_cli):
    # Arrange
    output = tmp_path / "sample"
    home = Path(source_cli["SCITEX_SPECSHEET_DIR"])
    subprocess.run(
        ["bash", str(ROOT / "examples/02_build_sample_job.sh"), str(output)],
        env=source_cli,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    [entry] = (home / "library").iterdir()
    sheet = entry / "index.html"
    # Act
    result = subprocess.run(
        ["scitex-specsheet", "sheet", "verify", str(sheet), str(output / "docs/spec.pdf")],
        check=False,
        env=source_cli,
        capture_output=True,
        text=True,
        timeout=10,
    )
    # Assert
    assert (result.returncode, result.stdout.strip()) == (0, "PASS: index.html, 0 findings")


@needs_media_tools
def test_the_sample_build_succeeds_when_the_library_cannot_list_it(tmp_path, source_cli):
    # Arrange
    home = Path(source_cli["SCITEX_SPECSHEET_DIR"])
    home.mkdir()
    (home / "library").write_text("occupied", encoding="utf-8")
    output = tmp_path / "sample"
    # Act
    result = subprocess.run(
        ["bash", str(ROOT / "examples/02_build_sample_job.sh"), str(output)],
        check=False,
        env=source_cli,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert
    assert (
        result.returncode,
        (output / ".scitex/specsheet/page/index.html").is_file(),
        "Could not list the page in the library" in result.stderr,
    ) == (0, True, True)


@pytest.fixture
def chromium_available():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        executable = (
            os.environ.get("SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE")
            or shutil.which("chromium")
            or runtime.chromium.executable_path
        )
    if not Path(executable).is_file():
        pytest.skip("Chromium is required to measure printed output")


@needs_media_tools
def test_bundled_sample_passes_paper_and_screen_readability(tmp_path, source_cli, chromium_available):
    # Arrange
    output = tmp_path / "sample"
    subprocess.run(
        ["bash", str(ROOT / "examples/02_build_sample_job.sh"), str(output)],
        env=source_cli,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Act
    result = subprocess.run(
        ["scitex-specsheet", "page", "look", str(output)],
        env=source_cli,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert
    assert (result.returncode, "PASS" in result.stdout) == (0, True), (
        result.stdout + result.stderr
    )
