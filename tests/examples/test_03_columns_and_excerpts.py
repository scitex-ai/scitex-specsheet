"""Build the public columns and excerpts example with its invented PDF."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def example_output(tmp_path):
    output = tmp_path / "example"
    env = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        "SCITEX_SPECSHEET_DIR": str(tmp_path / "specsheet"),
    }
    subprocess.run(
        ["bash", str(ROOT / "examples/03_columns_and_excerpts.sh"), str(output)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return output


@pytest.mark.parametrize(
    "text",
    [
        "仕様書",
        "応札仕様書",
        "manual.pdf",
        "The green light marks the start.",
        "Turn the dial one notch.",
    ],
)
def test_example_page_contains_columns_and_source_words(example_output, text):
    # Arrange
    page = example_output / "index.html"

    # Act
    html = page.read_text(encoding="utf-8")

    # Assert
    assert text in html
