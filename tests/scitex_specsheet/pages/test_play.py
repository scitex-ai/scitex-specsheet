"""Exercise the offline checker using generated local recordings."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build

from test_build import job


@pytest.fixture
def chromium():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        executable = (
            os.environ.get("SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE")
            or shutil.which("chromium")
            or runtime.chromium.executable_path
        )
    if not Path(executable).is_file():
        pytest.skip("Chromium is required to exercise playback")


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_play_checks_links_and_chapters_at_both_widths(job, chromium, lang):
    # Arrange
    case_file = job / "src/case.json"
    case = json.loads(case_file.read_bytes())
    case["lang"] = lang
    case["chapters"] = [
        {"start": 0, "title": "First view"},
        {"start": 2, "title": "Second view"},
    ]
    case_file.write_text(json.dumps(case), encoding="utf-8")
    build.run(job, True)
    # Act
    result = CliRunner().invoke(main, ["page", "play", str(job)])
    # Assert
    assert (
        result.exit_code,
        all(text in result.output for text in ("1440", "390", "2 clips", "2 chapters")),
    ) == (0, True), result.output


@pytest.mark.parametrize(
    "markup,diagnostic",
    [
        ('<img src="https://example.invalid/pixel.png">', "network request"),
        ('<script>throw Error("Broken demo");</script>', "page error"),
    ],
)
def test_play_refuses_page_failures(job, chromium, markup, diagnostic):
    # Arrange
    build.run(job, True)
    index = job / "index.html"
    index.write_text(
        index.read_text().replace("</body>", markup + "</body>"), encoding="utf-8"
    )
    # Act
    result = CliRunner().invoke(main, ["page", "play", str(job)])
    # Assert
    assert (result.exit_code, diagnostic in result.output) == (1, True), result.output


def test_play_refuses_sustained_black_video(job, chromium):
    # Arrange
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=160x90:d=4",
            "-pix_fmt",
            "yuv420p",
            str(job / "src/demo.mp4"),
        ],
        check=True,
    )
    build.run(job, True)
    # Act
    result = CliRunner().invoke(main, ["page", "play", str(job)])
    # Assert
    assert (result.exit_code, "black picture" in result.output) == (1, True), (
        result.output
    )


def test_dark_picture_is_not_rejected_as_black(job):
    # Arrange
    from scitex_specsheet.pages.play import _black_check

    recording = job / "src/dark.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x0d1117:s=160x90:d=4,drawbox=x=20:y=20:w=8:h=8:color=white:t=fill",
            "-pix_fmt",
            "yuv420p",
            str(recording),
        ],
        check=True,
    )
    # Act
    result = _black_check(recording)
    # Assert
    assert result is None
