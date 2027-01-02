"""Build and inspect the invented tender example."""

import runpy
from pathlib import Path
from zipfile import ZipFile

import pytest

from scitex_specsheet.pages import build

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def reading_sheet(tmp_path_factory):
    folder = tmp_path_factory.mktemp("queue-display") / "example"
    example = runpy.run_path(str(ROOT / "examples/04_tender_reading_sheet.py"))
    example["write_example"](folder)
    return folder


@pytest.fixture
def proposal_archive(reading_sheet):
    with ZipFile(reading_sheet / "proposal.zip") as archive:
        yield archive


def test_reading_sheet_lints_all_twelve_rows(reading_sheet):
    # Arrange
    expected_rows = 12

    # Act
    rows = build.lint(reading_sheet)

    # Assert
    assert rows == expected_rows


@pytest.mark.parametrize(
    "content",
    ["The display will show the current queue number.", "src/queue-panel.svg"],
)
def test_proposal_includes_response_and_supporting_picture(proposal_archive, content):
    # Arrange
    entry = "index.html"

    # Act
    page = proposal_archive.read(entry).decode()

    # Assert
    assert content in page


@pytest.mark.parametrize(
    "name",
    ["src/queue-demo.mp4", "src/requirements.pdf", "src/notes.jsonl", "src/memo.js"],
)
def test_proposal_does_not_ship_reading_sheet_files(proposal_archive, name):
    # Arrange
    archive = proposal_archive

    # Act
    names = archive.namelist()

    # Assert
    assert name not in names
