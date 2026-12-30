"""Starter cases must preserve the actual words of invented PDF inputs."""

import json

import pymupdf
from click.testing import CliRunner

from scitex_specsheet._cli import main


def make_pdf(path, pages, font="helv", table=False):
    with pymupdf.open() as document:
        for lines in pages:
            page = document.new_page()
            for index, (line, size) in enumerate(lines):
                page.insert_text(
                    (48, 48 + 26 * index), line, fontsize=size, fontname=font
                )
            if table:
                page.draw_rect(pymupdf.Rect(40, 168, 130, 270))
                for divider in (185, 211, 237):
                    page.draw_line((40, divider), (130, divider))
        document.save(path)


def test_new_sheet_flows_wrapped_text_and_keeps_headings_and_table_cells(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    make_pdf(
        original,
        [
            [
                ("1. Display", 18),
                ("Show the queue", 10),
                ("number on demand.", 10),
                ("Print one receipt.", 10),
                ("2. Timing", 18),
                ("Mode", 10),
                ("Delay", 10),
                ("Normal", 10),
                ("5 s", 10),
            ]
        ],
        table=True,
    )
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["sheet", "new", str(folder), str(original)])
    kept = folder / ".scitex/specsheet"
    case_path = kept / "case.json"
    rows = json.loads(case_path.read_bytes())["rows"] if case_path.is_file() else []
    html = kept / "page/index.html"
    verified = runner.invoke(main, ["sheet", "verify", str(html), str(original)])
    # Assert
    assert (
        result.exit_code,
        [row["spec"] for row in rows],
        [row["implementation"] for row in rows],
        verified.exit_code,
        html.is_file() and "Unanswered" in html.read_text(encoding="utf-8"),
    ) == (
        0,
        [
            "1. Display\nShow the queue number on demand.\nPrint one receipt.",
            "2. Timing\nMode Delay Normal 5 s",
        ],
        ["", ""],
        0,
        True,
    ), (result.output, verified.output)


def test_new_sheet_falls_back_to_each_page_and_joins_japanese_lines(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    make_pdf(
        original,
        [
            [("最初の仕様です。", 12), ("番号を画面に", 12), ("表示すること。", 12)],
            [("受付票を印刷すること。", 12)],
        ],
        font="japan",
    )
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["sheet", "new", str(folder), str(original)])
    kept = folder / ".scitex/specsheet"
    case_path = kept / "case.json"
    case = json.loads(case_path.read_bytes()) if case_path.is_file() else {}
    html = kept / "page/index.html"
    verified = runner.invoke(main, ["sheet", "verify", str(html), str(original)])
    # Assert
    assert (
        result.exit_code,
        "No headings found" in result.output,
        case.get("lang"),
        [row["spec"].replace(" ", "") for row in case.get("rows", [])],
        verified.exit_code,
    ) == (
        0,
        True,
        "ja",
        ["最初の仕様です。\n番号を画面に表示すること。", "受付票を印刷すること。"],
        0,
    ), (
        result.output,
        verified.output,
    )


def test_new_sheet_preserves_an_existing_case(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    case = folder / ".scitex/specsheet/case.json"
    case.parent.mkdir(parents=True)
    case.write_text('{"rows":[]}', encoding="utf-8")
    make_pdf(original, [[("Show the queue number.", 12)]])
    # Act
    result = CliRunner().invoke(main, ["sheet", "new", str(folder), str(original)])
    # Assert
    assert (result.exit_code, "already exists" in result.output, case.read_bytes()) == (
        1,
        True,
        b'{"rows":[]}',
    ), result.output


def test_new_sheet_keeps_same_size_decimal_data_out_of_headings(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    make_pdf(
        original,
        [
            [
                ("The table gives limits.", 11),
                ("5.0 s maximum", 11),
                ("under conditions at 100%", 11),
                ("load while monitoring.", 11),
            ]
        ],
    )
    # Act
    result = CliRunner().invoke(main, ["sheet", "new", str(folder), str(original)])
    rows = json.loads((folder / ".scitex/specsheet/case.json").read_bytes())["rows"]
    # Assert
    assert (
        result.exit_code,
        "No headings found" in result.output,
        [row["spec"] for row in rows],
    ) == (
        0,
        True,
        [
            "The table gives limits.\n5.0 s maximum under conditions at 100% load while monitoring."
        ],
    ), result.output


def test_plain_numbered_headings_keep_japanese_subclauses_on_separate_lines(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    make_pdf(
        original,
        [
            [
                ("１ 目的", 11),
                ("来場者に番号を表示する。", 11),
                ("２ 機能", 11),
                ("（１） 番号を付ける", 11),
                ("① 受付", 11),
                ("a) 表示", 11),
                ("３ 納期", 11),
                ("仕様を確認する。", 11),
            ]
        ],
        font="japan",
    )
    # Act
    result = CliRunner().invoke(main, ["sheet", "new", str(folder), str(original)])
    case = json.loads((folder / ".scitex/specsheet/case.json").read_bytes())
    # Assert
    assert (result.exit_code, [r["spec"].replace(" ", "") for r in case["rows"]]) == (
        0,
        [
            "１目的\n来場者に番号を表示する。",
            "２機能\n（１）番号を付ける\n①受付\na)表示",
            "３納期\n仕様を確認する。",
        ],
    ), result.output


def test_plain_english_heading_and_numbered_table_cells_are_distinguished(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    with pymupdf.open() as document:
        page = document.new_page()
        for x, y, words in [
            (48, 45, "1 Purpose"),
            (48, 70, "Show the queue number."),
            (48, 95, "2 Design"),
            (48, 120, "2 slots"),
            (128, 120, "3 Units"),
            (48, 150, "3 Check"),
            (48, 175, "3 entries may be shown."),
        ]:
            page.insert_text((x, y), words, fontsize=11)
        document.save(original)
    # Act
    result = CliRunner().invoke(main, ["sheet", "new", str(folder), str(original)])
    case = json.loads((folder / ".scitex/specsheet/case.json").read_bytes())
    # Assert
    assert (result.exit_code, [r["spec"].splitlines()[0] for r in case["rows"]]) == (
        0,
        ["1 Purpose", "2 Design", "3 Check"],
    ), result.output


def test_export_refuses_an_unfinished_draft(tmp_path):
    # Arrange
    original = tmp_path / "requirements.pdf"
    folder = tmp_path / "project"
    archive = tmp_path / "draft.zip"
    make_pdf(original, [[("Show the queue number.", 12)]])
    runner = CliRunner()
    runner.invoke(main, ["sheet", "new", str(folder), str(original)])
    # Act
    result = runner.invoke(main, ["page", "export", str(folder), "--zip", str(archive)])
    # Assert
    assert (
        result.exit_code,
        "Finish the draft" in result.output,
        archive.exists(),
    ) == (1, True, False), result.output
