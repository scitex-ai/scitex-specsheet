"""Keep structured specification tables tied to the original PDF."""

import pymupdf
import pytest
from test_build import job
from test_render_agreed import draft, write_case

from scitex_specsheet.pages import build
from scitex_specsheet.verify import sheet_html


@pytest.fixture
def table_pdf(job, draft):
    case = draft[1]
    case["spec_text"] = "spec.pdf"
    row = case["rows"][0]
    row["spec"] += (
        "\nTable 2.1 Queue kiosk readings\nMode Count\nOn 10\nEnd of readings."
    )
    row["spec_table"] = {"start_line": 3, "rows": [["Mode", "Count"], ["On", "10"]]}
    with pymupdf.open() as document:
        page = document.new_page()
        original = "\n".join(f"{item['ref']} {item['spec']}" for item in case["rows"])
        page.insert_text((72, 72), original)
        document.save(job / "src/spec.pdf")
    write_case(draft)
    yield job, row


def test_spec_table_renders_with_words_from_the_original_pdf(table_pdf):
    # Arrange
    folder, _ = table_pdf
    page = folder / "index.html"
    # Act
    build.run(folder, True)
    count = build.lint(folder)
    html = page.read_text(encoding="utf-8")
    words, _, findings = sheet_html(page)
    # Assert
    assert (
        count,
        '<table class="specTable"' in html,
        "ModeCountOn10" in words.text,
        findings,
    ) == (2, True, True, [])


def test_spec_table_rejects_a_changed_number(table_pdf, draft):
    # Arrange
    folder, row = table_pdf
    row["spec_table"]["rows"][1][1] = "11"
    write_case(draft)
    # Act
    with pytest.raises(
        ValueError, match=r"row 1\.1\.spec_table: cell text must match spec line 4"
    ):
        # Assert
        build.run(folder, True)
