"""Excerpt lookup and rendering against invented PDFs."""

import json
import zipfile

import pytest
import test_build
import test_render_agreed
from playwright.sync_api import expect
from test_columns import choice, sheet

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages import build, checkitems
from scitex_specsheet.pages.quotes import check_verbatim
from scitex_specsheet.verify import validate
from scitex_specsheet.pages._excerpt_html import render_excerpts
from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.excerpts import prepare_excerpts
from scitex_specsheet.pages.render import outputs

browser_page = test_render_agreed.browser_page
job = test_build.job


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    case = sheet()
    case["video"] = ""
    case["draft"] = True
    case["columns"] = [choice(), choice("proposal", "Plan")]
    case["rows"][0]["excerpts"] = [
        {
            "column": "spec",
            "document": "manual.pdf",
            "parts": [
                {"page": 1, "quote": "Green light"},
                {"page": 2, "printed_page": 8, "quote": "Turn the dial"},
            ],
        }
    ]
    with load_pymupdf().open() as pdf:
        for words in ("Green light", "Turn the dial", ""):
            page = pdf.new_page()
            if words:
                page.insert_text((40, 60), words)
        pdf.save(src / "manual.pdf")
    return case, src


def test_clew_records_each_part_in_order(source):
    case, src = source
    parts, references, _ = prepare_excerpts(case, src)
    assert [ref["selector"]["page"] for ref in references] == [1, 2]
    assert all(ref["artifact"]["sha256"] for ref in references)
    assert parts[row_keys(case["rows"])[0]][0]["parts"][1]["printed_page"] == 8


def test_pdf_change_refuses_old_reference(source):
    case, src = source
    _, references, _ = prepare_excerpts(case, src)
    (src / "excerpts.references.json").write_text(json.dumps(references))
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 120), "Changed")
        pdf.saveIncr()
    with pytest.raises(ValueError, match=r"Test A.*manual.pdf.*page 1.*changed"):
        prepare_excerpts(case, src)


def test_repeated_words_require_a_selector(source):
    case, src = source
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 120), "Green light")
        pdf.saveIncr()
    with pytest.raises(
        ValueError, match=r"Test A.*manual.pdf.*page 1.*occurrence.*bbox"
    ):
        prepare_excerpts(case, src)
    case["rows"][0]["excerpts"][0]["parts"][0]["occurrence"] = 2
    _, references, _ = prepare_excerpts(case, src)
    assert references[0]["selector"]["bbox"][1] > 100


def test_box_on_text_page_must_contain_the_quote(source):
    case, src = source
    case["rows"][0]["excerpts"][0]["parts"][0]["bbox"] = [0, 0, 30, 30]
    with pytest.raises(ValueError, match="does not equal the quote"):
        prepare_excerpts(case, src)


def test_scan_with_manual_box_is_marked_unchecked(source):
    case, src = source
    case["rows"][0]["excerpts"][0]["parts"] = [
        {"page": 3, "bbox": [30, 40, 140, 80], "quote": "Hand read"},
    ]
    parts, _, _ = prepare_excerpts(case, src)
    assert b"not checked by program" in outputs(case, {}, excerpts=parts)["index.html"]


def test_unmarked_document_has_no_picture_in_either_page(source):
    case, src = source
    parts, _, documents = prepare_excerpts(case, src)
    assert documents == set()
    for client in (False, True):
        files = outputs(case, {}, client=client, excerpts=parts)
        assert b"data:image" not in files["index.html"]
        assert not any(name.endswith(".png") for name in files)
        assert b"Turn the dial" in files["index.html"]


def test_cutout_supports_pointer_keyboard_and_tap_and_prints_words(
    source, browser_page
):
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": True}}
    parts, _, documents = prepare_excerpts(case, src)
    assert documents == {"manual.pdf"}
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    browser_page.goto((src.parent / "index.html").as_uri())
    control = browser_page.get_by_role("button", name="Show PDF cut-out").first
    picture = browser_page.locator(".excerptCutout").first
    control.hover()
    expect(picture).to_be_visible()
    control.press("Escape")
    expect(picture).to_be_hidden()
    browser_page.locator(".rowExcerpts").hover(position={"x": 1, "y": 1})
    browser_page.locator("body").click(position={"x": 1, "y": 1})
    control.focus()
    expect(picture).to_be_visible()
    control.press("Escape")
    touch = browser_page.context.browser.new_context(has_touch=True)
    tap = touch.new_page()
    tap.goto((src.parent / "index.html").as_uri())
    tap.get_by_role("button", name="Show PDF cut-out").first.tap()
    expect(tap.locator(".excerptCutout").first).to_be_visible()
    touch.close()
    browser_page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    printed = browser_page.locator(".columnPrint")
    assert "Turn the dial" in printed.text_content()
    assert printed.locator(".excerptCutout").count() == 0


def test_export_excludes_an_unmarked_pdf_and_its_images(job):
    # Arrange
    src = job / "src"
    with load_pymupdf().open() as pdf:
        pdf.new_page().insert_text((40, 60), "Green light")
        pdf.save(src / "manual.pdf")
    path = src / "case.json"
    case = json.loads(path.read_text())
    case["rows"][0]["excerpts"] = [
        {
            "column": "spec",
            "document": "manual.pdf",
            "parts": [{"page": 1, "quote": "Green light"}],
        }
    ]
    path.write_text(json.dumps(case))
    archive = job / "sheet.zip"

    # Act
    build.run(job, build=True)
    build.export(job, archive)

    # Assert
    assert (src / "excerpts.references.json").is_file()
    with zipfile.ZipFile(archive) as exported:
        html = exported.read("index.html")
        assert b"Green light" in html
        assert b"PDF page 1" in html
        assert b"data:image/png" not in html
        assert not any(
            name.endswith((".png", ".pdf", ".json")) for name in exported.namelist()
        )


def test_long_excerpt_stays_inside_its_cell_when_another_column_folds(
    source, browser_page
):
    # Arrange
    case, src = source
    case["columns"].append(choice("implementation", "Work"))
    words = "An invented phrase that should wrap inside its own column. " * 12
    case["rows"][0]["excerpts"][0]["parts"] = [
        {"page": 3, "bbox": [30, 40, 140, 80], "quote": words},
    ]
    parts, _, _ = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    browser_page.set_viewport_size({"width": 900, "height": 750})
    browser_page.goto((src.parent / "index.html").as_uri())
    browser_page.locator('.columns > [data-column="proposal"] [data-fold]').first.click()

    # Act
    fits = browser_page.locator(".rowExcerpts q").evaluate("""quote => {
      const cell = quote.closest('article > [data-column="spec"]');
      const strip = document.querySelector('.columns [data-column="proposal"].folded .reopen');
      if (!cell || !strip) return false;
      const boundary = cell.getBoundingClientRect();
      const folded = strip.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(quote);
      const lines = [...range.getClientRects()];
      return lines.length > 1 && lines.every(line =>
        line.left >= boundary.left && line.right <= Math.min(boundary.right, folded.left)
      );
    }""")

    # Assert
    assert fits


@pytest.fixture
def verification_sheet(source):
    case, src = source
    case.update(spec_text="spec.md", proposal_text="proposal.md", version="Version v1.0 2030-01-01 09:00")
    case["columns"].append(choice("checks", "Checks"))
    row = case["rows"][0]
    row.update(ref="1", spec="1 The lamp is green.", capability="")
    row["excerpts"].append({**row["excerpts"][0], "column": "proposal"})
    spec = src / "spec.md"
    spec.write_text(row["spec"])
    (src / "proposal.md").write_text(row["proposal"])
    parts, _, _ = prepare_excerpts(case, src)
    path = src.parent / "index.html"
    path.write_bytes(outputs(case, {}, check_ending=".", excerpts=parts)["index.html"])
    yield case, src, path, spec


def test_full_spec_verification_ignores_excerpts(verification_sheet):
    # Arrange
    _, _, path, spec = verification_sheet

    # Act
    result = validate("sheet", path, [spec], keep=False)

    # Assert
    assert result["result"] == "PASS", result["findings"]


def test_verbatim_check_ignores_excerpts_in_both_columns(verification_sheet):
    # Arrange
    case, src, _, _ = verification_sheet

    # Act
    count = check_verbatim(case, src)

    # Assert
    assert count == 1


def test_proposal_check_items_ignore_excerpts(verification_sheet):
    # Arrange
    _, _, path, _ = verification_sheet

    # Act
    result = checkitems.check(path, ".")

    # Assert
    assert result is None


@pytest.mark.parametrize(
    "lang, printed, expected",
    [("en", 7, "page 7"), ("ja", 7, "7 ページ"), ("en", "A-3", "page A-3"), ("ja", "A-3", "A-3 ページ")],
)
def test_printed_page_labels_include_the_page_word(lang, printed, expected):
    # Arrange
    excerpt = {"column": "spec", "document": "manual.pdf", "parts": [
        {"page": 2, "printed_page": printed, "quote": "Green light", "checked": True},
    ]}

    # Act
    html = render_excerpts([excerpt], lang, column="spec")

    # Assert
    assert f'<span class="excerptPage">{expected}</span>' in html
