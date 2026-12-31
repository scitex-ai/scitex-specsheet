import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = ROOT / "examples/sample_project/docs/spec.pdf"
WITHOUT_PYMUPDF = (
    "import sys; sys.modules['pymupdf'] = None; "
    "from scitex_specsheet._cli import main; main()"
)
PAGE = (
    "<p>version v1.0 2030-01-01 09:00</p>"
    "<div class='columns'><div>Specification</div><div>Answer</div></div>"
    "<article><div>Keep a daily log.</div><div>Yes.</div></article>"
)


def run(folder, *args):
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "SCITEX_SPECSHEET_DIR": str(folder / "home"),
    }
    return subprocess.run(
        [sys.executable, "-c", WITHOUT_PYMUPDF, *map(str, args)],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_html_and_markdown_are_checked_without_pymupdf(tmp_path):
    # Arrange
    (tmp_path / "sheet.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "spec.md").write_text("Keep a daily log.\n", encoding="utf-8")
    # Act
    result = run(tmp_path, "sheet", "validate", "sheet.html", "spec.md")
    # Assert
    assert (result.returncode, result.stdout[:4]) == (0, "PASS"), result.stderr


def test_pdf_work_names_the_extra_to_install(tmp_path):
    # Arrange
    folder = tmp_path / "draft"
    # Act
    result = run(tmp_path, "sheet", "create", folder, SAMPLE_PDF)
    # Assert
    assert (result.returncode, "scitex-specsheet[pdf]" in result.stderr) == (1, True)
