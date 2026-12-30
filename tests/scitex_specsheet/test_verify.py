"""Invented specifications only."""

import json
import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pymupdf
import pytest
from click.testing import CliRunner

import scitex_specsheet
from scitex_specsheet import source, verify_quotes, verify_sheet, why_not
from scitex_specsheet._cli import main
from scitex_specsheet.verify import digest, store

LINES_JA = ["1. 図書の貸出を記録できること。", "2. 返却の期限を画面に表示すること。"]
LINES_EN = ["1. The kiosk shall print a receipt.", "2. The kiosk shall sleep after five minutes."]


@pytest.fixture(autouse=True)
def passes(tmp_path, monkeypatch):
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(tmp_path / "state"))


def make(folder: Path, title, original, quoted):
    spec = folder / "spec.md"
    spec.write_text("\n".join(original) + "\n", encoding="utf-8")
    rows = "".join(f"<article><div>{line}</div><div>ok</div></article>" for line in quoted)
    sheet = folder / "sheet.html"
    sheet.write_text(
        f"<p>version v1.0 2030-01-01 09:00</p><div class='columns'><div>{title}</div><div>Note</div></div>{rows}",
        encoding="utf-8",
    )
    return sheet, spec


@pytest.mark.parametrize("title,lines", [("仕様書", LINES_JA), ("Specification", LINES_EN)])
def test_a_complete_sheet_passes(tmp_path, title, lines):
    # Arrange
    sheet, spec = make(tmp_path, title, lines, lines)
    # Act
    record = verify_sheet(sheet, [spec])
    # Assert
    assert (record["result"], why_not(sheet)) == ("PASS", None)


def test_a_missing_requirement_fails(tmp_path):
    # Arrange
    sheet, spec = make(tmp_path, "仕様書", LINES_JA, LINES_JA[:1])
    # Act
    record = verify_sheet(sheet, [spec])
    # Assert
    assert [f["kind"] for f in record["findings"]] == ["missing"]


def test_a_changed_word_fails(tmp_path):
    # Arrange
    sheet, spec = make(tmp_path, "Specification", LINES_EN, [LINES_EN[0], LINES_EN[1].replace("five", "nine")])
    # Act
    record = verify_sheet(sheet, [spec])
    # Assert
    assert record["result"] == "FAIL"


def test_a_sheet_edited_after_its_pass_has_none(tmp_path):
    # Arrange
    sheet, spec = make(tmp_path, "仕様書", LINES_JA, LINES_JA)
    verify_sheet(sheet, [spec])
    # Act
    sheet.write_text(sheet.read_text(encoding="utf-8") + "<p>x</p>", encoding="utf-8")
    # Assert
    assert "never validated" in why_not(sheet)


def test_a_sentence_cut_short_is_reported(tmp_path):
    # Arrange
    spec = tmp_path / "spec.md"
    spec.write_text("利用者は予約を取り消すことができる。\n", encoding="utf-8")
    page = tmp_path / "plain.html"
    page.write_text("<table><tr><th>要件</th></tr><tr><td>利用者は予約を</td></tr></table>", encoding="utf-8")
    # Act
    record = verify_quotes(page, [spec])
    # Assert
    assert [f["kind"] for f in record["findings"]] == ["cut short"]


def test_text_is_read_from_a_pdf(tmp_path):
    # Arrange
    pdf = tmp_path / "spec.pdf"
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), LINES_EN[0])
        document.save(pdf)
    # Act
    text = source.running_text(pdf)
    # Assert
    assert LINES_EN[0] in text


def test_the_command_line_exits_zero_on_a_pass(tmp_path):
    # Arrange
    sheet, spec = make(tmp_path, "仕様書", LINES_JA, LINES_JA)
    # Act
    result = CliRunner().invoke(main, ["sheet", "verify", str(sheet), str(spec)])
    # Assert
    assert result.exit_code == 0, result.output


def test_the_package_states_its_version():
    # Arrange
    try:
        expected = version("scitex-specsheet")
    except PackageNotFoundError:
        expected = "0.0.0+local"
    # Act
    found = scitex_specsheet.__version__
    # Assert
    assert found == expected


def test_source_without_metadata_states_its_local_version(tmp_path):
    # Arrange
    source_root = Path(scitex_specsheet.__file__).resolve().parents[1]
    environment = {**os.environ, "PYTHONPATH": str(source_root)}
    command = [
        sys.executable,
        "-S",
        "-c",
        "import scitex_specsheet; print(scitex_specsheet.__version__)",
    ]
    # Act
    run = subprocess.run(
        command,
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    # Assert
    assert run.stdout.strip() == "0.0.0+local"


@pytest.mark.parametrize("copied_sheet", [False, True], ids=["added-notes", "copied-sheet"])
def test_status_rechecks_changed_settlement_notes(tmp_path, copied_sheet):
    # Arrange
    sheet, spec = make(tmp_path, "Specification", LINES_EN, LINES_EN)
    if copied_sheet:
        original_notes = sheet.with_suffix(".html.settled.json")
        original_notes.write_text("[]", encoding="utf-8")
    assert verify_sheet(sheet, [spec])["result"] == "PASS"
    if copied_sheet:
        copy = tmp_path / "copy.html"
        copy.write_bytes(sheet.read_bytes())
        sheet = copy
        assert why_not(sheet) is None
        sheet.with_suffix(".html.settled.json").write_text("[]", encoding="utf-8")
        original_notes.write_text("[\n]", encoding="utf-8")
        assert why_not(sheet) is None
    sheet.with_suffix(".html.settled.json").write_text("{}", encoding="utf-8")
    # Act
    result = CliRunner().invoke(main, ["sheet", "status", str(sheet)])
    # Assert
    assert (result.exit_code, result.output.splitlines()[0]) == (
        1,
        "the notes of the second reader have changed",
    )
    assert "scitex-specsheet sheet verify" in result.output


def write_pdf(path, *pages):
    with pymupdf.open() as document:
        for text in pages:
            page = document.new_page()
            if text is None:
                page.draw_rect(pymupdf.Rect(72, 72, 220, 100))
            else:
                page.insert_text((72, 72), text)
        document.save(path)


def test_a_sheet_can_quote_pdf_and_markdown_originals(tmp_path):
    # Arrange
    sheet, markdown = make(tmp_path, "Specification", LINES_EN[1:], LINES_EN)
    pdf = tmp_path / "original.pdf"
    write_pdf(pdf, LINES_EN[0])
    # Act
    result = verify_sheet(sheet, [pdf, markdown])
    # Assert
    assert (result["result"], result["findings"]) == ("PASS", [])


def test_an_anchor_keeps_unread_pages_in_later_originals(tmp_path):
    # Arrange
    sheet, _ = make(tmp_path, "Specification", [], LINES_EN)
    first = tmp_path / "first.pdf"
    later = tmp_path / "later.pdf"
    write_pdf(first, None, LINES_EN[0])
    write_pdf(later, None, LINES_EN[1])
    # Act
    result = verify_sheet(sheet, [first, later], start=LINES_EN[0])
    # Assert
    assert (result["result"], result["findings"]) == (
        "FAIL",
        [{"kind": "no text", "file": "later.pdf", "page": 1}],
    )


def test_a_quote_cannot_be_stitched_across_originals(tmp_path):
    # Arrange
    opening = "The kiosk shall print a receipt."
    following = "The kiosk shall sleep after five minutes."
    first = tmp_path / "first.md"
    first.write_text(opening, encoding="utf-8")
    later = tmp_path / "later.md"
    later.write_text(following, encoding="utf-8")
    sheet = tmp_path / "quotes.html"
    sheet.write_text(
        "<table><tr><th>Specification</th></tr>"
        f"<tr><td>{opening} {following}</td></tr></table>",
        encoding="utf-8",
    )
    # Act
    result = verify_quotes(sheet, [first, later])
    # Assert
    assert result["result"] == "FAIL"
    assert [(finding["kind"], finding["why"]) for finding in result["findings"]] == [
        ("changed", "the quote spans more than one original")
    ]

    # A complete quote from each original remains valid in separate cells.
    sheet.write_text(
        "<table><tr><th>Specification</th></tr>"
        f"<tr><td>{opening}</td></tr><tr><td>{following}</td></tr></table>",
        encoding="utf-8",
    )
    assert verify_quotes(sheet, [first, later])["result"] == "PASS"


@pytest.mark.parametrize(
    "suffix, mode, validator, original_count, compatible",
    [
        (".pdf", "sheet", "383f846d9b324865", 1, False),
        (".pdf", "quotes", "383f846d9b324865", 2, False),
        (".pdf", "quotes", "d84bedd449c037e1", 1, False),
        (".html", "sheet", "fa406f20890d7c8d", 2, True),
        (".html", "sheet", "383f846d9b324865", 2, True),
        (".html", "quotes", "383f846d9b324865", 1, True),
        (".html", "sheet", "d84bedd449c037e1", 1, True),
        (".html", "quotes", "d84bedd449c037e1", 2, True),
        (".html", "sheet", "8877c56c64c44fcf", 1, False),
    ],
)
def test_legacy_passes_follow_the_affected_reader(
    tmp_path, suffix, mode, validator, original_count, compatible
):
    # Arrange
    sheet = tmp_path / f"sheet{suffix}"
    if suffix == ".pdf":
        write_pdf(sheet, LINES_EN[0])
    else:
        sheet.write_text(f"<p>{LINES_EN[0]}</p>", encoding="utf-8")
    originals = []
    for index in range(original_count):
        original = tmp_path / f"original-{index}.md"
        original.write_text(LINES_EN[index], encoding="utf-8")
        originals.append({"file": str(original), "sha256": digest(original)})
    record = {
        "result": "PASS",
        "mode": mode,
        "validator": validator,
        "file": str(sheet),
        "originals": originals,
        "settled_sha256": None,
    }
    store().mkdir(parents=True)
    (store() / f"{digest(sheet)}.json").write_text(json.dumps(record), encoding="utf-8")
    # Act
    reason = why_not(sheet)
    # Assert
    if compatible:
        assert reason is None
    else:
        assert reason == "validated with an older validator: run it again"


def verify_html_measurement(tmp_path, quotes_only, original, markup):
    if quotes_only:
        spec = tmp_path / "spec.md"
        spec.write_text(original, encoding="utf-8")
        sheet = tmp_path / "sheet.html"
        sheet.write_text(
            "<table><tr><th>Specification</th></tr>"
            f"<tr><td>{markup}</td></tr></table>",
            encoding="utf-8",
        )
        return verify_quotes(sheet, [spec])
    sheet, spec = make(tmp_path, "Specification", [original], [markup])
    return verify_sheet(sheet, [spec])


@pytest.mark.parametrize("quotes_only", [False, True], ids=["complete", "quotes-only"])
@pytest.mark.parametrize(
    "original, markup",
    [
        ("The width is 100 mm.", "The width is 10<span hidden>0</span> mm."),
        ("The travel is 10 mm.", "The travel is 10 m<span hidden>m</span>."),
        ("The voltage is 102 V.", "The voltage is 10<sup>2</sup> V."),
    ],
    ids=["hidden-digit", "hidden-unit", "superscript"],
)
def test_html_must_match_the_visible_measurement(tmp_path, quotes_only, original, markup):
    # Act
    record = verify_html_measurement(tmp_path, quotes_only, original, markup)
    # Assert
    assert record["result"] == "FAIL"
    assert record["findings"]


@pytest.mark.parametrize("quotes_only", [False, True], ids=["complete", "quotes-only"])
@pytest.mark.parametrize(
    "original, markup",
    [
        ("The area is 10 m².", "The area is 10 m<sup><em>2</em></sup>."),
        ("The voltage is 10⁻² V.", "The voltage is 10<sup>−2</sup> V."),
        ("Use port R₂.", "Use port R<sub>2</sub>."),
        (
            "The travel is 10 mm.",
            (
                'The travel is 10<span hidden="false"><em>0</em></span> '
                '<span aria-hidden="true">mm</span>.'
            ),
        ),
    ],
    ids=["area", "negative-exponent", "subscript", "visible-text"],
)
def test_html_preserves_matching_visible_measurements(tmp_path, quotes_only, original, markup):
    # Act
    record = verify_html_measurement(tmp_path, quotes_only, original, markup)
    # Assert
    assert (record["result"], record["findings"]) == ("PASS", [])


def test_quotes_do_not_promote_a_note_when_the_specification_cell_is_hidden(tmp_path):
    # Arrange
    original = tmp_path / "spec.md"
    original.write_text("The width is 10 mm.", encoding="utf-8")
    sheet = tmp_path / "sheet.html"
    sheet.write_text(
        "<table><tr><th>Specification</th><th>Notes</th></tr>"
        "<tr><td hidden>The width is 10 mm.</td><td>The width is 10 mm.</td></tr></table>",
        encoding="utf-8",
    )
    # Act
    record = verify_quotes(sheet, [original])
    # Assert
    assert record["result"] == "FAIL"


def test_a_hidden_template_does_not_end_the_visible_quote(tmp_path):
    # Arrange
    original = "The width is 100 mm."
    markup = (
        "The width is 100 mm."
        "<template><tr><td>Unshown annotation</td></tr></template>"
        " The width is 120 mm."
    )
    # Act
    record = verify_html_measurement(tmp_path, True, original, markup)
    # Assert
    assert record["result"] == "FAIL"


def make_pdf_sheet(
    path, *lines, label_lines=(), render_mode=0, opacity=1, note=None, header_mode=0
):
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((76, 38), "version v1.0 2030-01-01 09:00")
        page.draw_rect(pymupdf.Rect(72, 60, 355, 86))
        page.draw_rect(pymupdf.Rect(72, 86, 355, 195))
        page.draw_rect(pymupdf.Rect(355, 60, 490, 86))
        page.draw_rect(pymupdf.Rect(355, 86, 490, 195))
        page.insert_text((80, 78), "Specification", render_mode=header_mode)
        page.insert_text((365, 78), "Notes")
        if note:
            page.insert_text((365, 110), note, render_mode=3)
        for index, (text, size) in enumerate(lines):
            baseline = 110 + index * 17
            if index in label_lines:
                page.draw_rect(
                    pymupdf.Rect(72, baseline - 10, 355, baseline + 4),
                    color=None,
                    fill=(227 / 255, 232 / 255, 237 / 255),
                )
            page.insert_text(
                (80, baseline), text, fontsize=size, render_mode=render_mode, fill_opacity=opacity
            )
        document.save(path)


@pytest.mark.parametrize("extra", ["100 mm", "10 cm", "1.2", "P2"])
def test_a_small_conflicting_pdf_measurement_is_not_discarded(tmp_path, extra):
    # Arrange
    original = tmp_path / "original.md"
    original.write_text("Panel width: 10 mm.", encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, ("Panel width: 10 mm.", 11), (extra, 7))
    # Act
    result = verify_sheet(sheet, [original])
    # Assert
    assert result["result"] == "FAIL"
    assert any(extra.replace(" ", "") in finding.get("text", "") for finding in result["findings"])


@pytest.mark.parametrize("label", ["Specification 1.2", "p. 2 1.2"])
def test_a_correct_small_pdf_measurement_is_compared_as_text(tmp_path, label):
    # Arrange
    original = tmp_path / "original.md"
    original.write_text("Panel width: 10 mm.", encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, ("p. 2", 7), (label, 7), ("Panel width: 10 mm.", 7), label_lines=(1,))
    # Act
    result = verify_sheet(sheet, [original])
    # Assert
    assert (result["result"], result["findings"]) == ("PASS", [])
    assert result["labels"] == sorted([label, "p. 2"])


@pytest.mark.parametrize("verify", [verify_sheet, verify_quotes], ids=["complete", "quotes-only"])
@pytest.mark.parametrize(
    "mode, opacity", [(3, 1), (0, 0), (7, 1)], ids=["unpainted", "transparent", "clipping-only"]
)
def test_invisible_pdf_measurement_cannot_get_a_pass(tmp_path, verify, mode, opacity):
    # Arrange
    line = "Panel width: 100 mm."
    original = tmp_path / "original.md"
    original.write_text(line, encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, (line, 11), render_mode=mode, opacity=opacity)
    if mode == 7:
        with pymupdf.open(sheet) as document:
            raw = document[0].get_text("rawdict")
        spans = [
            span
            for block in raw["blocks"]
            for row in block.get("lines", [])
            for span in row["spans"]
        ]
        if not any(span.get("alpha") == 0 for span in spans):
            pytest.skip("This PyMuPDF version does not expose clipping-only opacity")
    # Act / Assert
    with pytest.raises(ValueError, match=r"sheet\.pdf page 1: invisible text"):
        verify(sheet, [original])


@pytest.mark.parametrize("verify", [verify_sheet, verify_quotes], ids=["complete", "quotes-only"])
def test_invisible_text_outside_the_pdf_specification_column_is_irrelevant(tmp_path, verify):
    # Arrange
    line = "Panel width: 100 mm."
    original = tmp_path / "original.md"
    original.write_text(line, encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, (line, 11), note="An invisible note.")
    # Act
    result = verify(sheet, [original])
    # Assert
    assert (result["result"], result["findings"]) == ("PASS", [])


@pytest.mark.parametrize("verify", [verify_sheet, verify_quotes], ids=["complete", "quotes-only"])
def test_visible_pdf_strokes_are_kept_with_a_transparent_fill(tmp_path, verify):
    # Arrange
    line = "Panel width: 100 mm."
    original = tmp_path / "original.md"
    original.write_text(line, encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, (line, 11), render_mode=2, opacity=0)
    # Act
    result = verify(sheet, [original])
    # Assert
    assert (result["result"], result["findings"]) == ("PASS", [])


@pytest.mark.parametrize("verify", [verify_sheet, verify_quotes], ids=["complete", "quotes-only"])
def test_an_invisible_pdf_heading_cannot_identify_the_specification_column(tmp_path, verify):
    # Arrange
    line = "Panel width: 100 mm."
    original = tmp_path / "original.md"
    original.write_text(line, encoding="utf-8")
    sheet = tmp_path / "sheet.pdf"
    make_pdf_sheet(sheet, (line, 11), header_mode=3)
    # Act / Assert
    with pytest.raises(ValueError, match=r"sheet\.pdf page 1: invisible text"):
        verify(sheet, [original])
