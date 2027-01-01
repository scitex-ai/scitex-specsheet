import pytest

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.render import outputs
from test_columns import choice, sheet
from test_render_agreed import browser_page


@pytest.fixture
def print_case(tmp_path, browser_page):
    case = sheet()
    case["columns"] = [
        choice("implementation", "Work notes", False),
        choice("spec", "Contract clause"),
        choice("proposal", "Offer detail"),
        choice("checks", "Review list", False),
    ]
    case["rows"] = [
        dict(
            case["rows"][0],
            ref=f"Clause {n:02d}",
            source="manual.pdf",
            spec=f"Start clause {n:02d}.\n" + "The table lamp is green.\n" * 7 + f"End clause {n:02d}.",
        )
        for n in range(1, 19)
    ]
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.emulate_media(reduced_motion="reduce")
    browser_page.goto((tmp_path / "index.html").as_uri())
    browser_page.locator('.columns > [data-column="proposal"] [data-fold]').click()
    browser_page.locator('.columns > [data-column="checks"] [data-fold]').click()
    return browser_page.pdf(prefer_css_page_size=True, print_background=True)


def test_pdf_excludes_configured_and_folded_columns_with_one_notice_each(print_case):
    pymupdf = load_pymupdf()
    with pymupdf.open(stream=print_case) as document:
        text = "\n".join(page.get_text() for page in document)
    assert text.count("Work notes (left out)") == 1
    assert text.count("Offer detail (folded)") == 1
    assert text.count("Review list (left out)") == 1
    assert "A lamp was fitted." not in text
    assert "A green lamp." not in text
    assert "Check the lamp." not in text


def test_pdf_repeats_the_chosen_headers_in_landscape_and_keeps_rows_intact(print_case):
    pymupdf = load_pymupdf()
    with pymupdf.open(stream=print_case) as document:
        assert len(document) > 1
        for page in document:
            assert (round(page.rect.width), round(page.rect.height)) == (842, 595)
            assert page.search_for("Contract clause")
            visible = page.rect + (27, 27, -27, -27)
            assert all(visible.contains(pymupdf.Rect(word[:4])) for word in page.get_text("words"))
            assert all(
                span["size"] >= 7.99
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
                for span in line["spans"]
            )
        for n in range(1, 19):
            assert sum(
                bool(page.search_for(f"Start clause {n:02d}.")) and
                bool(page.search_for(f"End clause {n:02d}."))
                for page in document
            ) == 1


def test_printed_source_and_row_number_have_separate_lines(print_case):
    # Arrange
    pymupdf = load_pymupdf()

    # Act
    with pymupdf.open(stream=print_case) as document:
        text = document[0].get_text()

    # Assert
    assert "manual.pdf\nClause 01" in text
