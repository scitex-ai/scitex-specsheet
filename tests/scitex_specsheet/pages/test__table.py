"""Check the line above the table about missing text and unanswered clauses."""

import json

import pytest
import test_build
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet.pages._table import quote_line, row_keys

job = test_build.job


def quoted_case(folder, lang="en", original="1. Show the number.", **extra):
    (folder / "spec.md").write_text(original + "\n", encoding="utf-8")
    row = {"ref": "1.", "spec": "Show the number.", "implementation": "Shown."}
    return {
        "lang": lang,
        "source_kind": "specification",
        "spec_text": "spec.md",
        "rows": [row],
        **extra,
    }


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_a_complete_answered_sheet_has_no_line_above_the_table(tmp_path, lang):
    # Arrange
    case = quoted_case(tmp_path, lang)
    # Act
    line = quote_line(case, tmp_path)
    # Assert
    assert line == ""


@pytest.mark.parametrize(
    "lang,words", [("en", "The table omits"), ("ja", "表にない文字")]
)
def test_a_left_out_part_is_named_in_red(tmp_path, lang, words):
    # Arrange
    case = quoted_case(tmp_path, lang, "1. Show the number. Print a receipt.")
    # Act
    line = quote_line(case, tmp_path)
    # Assert
    assert "class=short" in line and words in line


@pytest.mark.parametrize(
    "lang,words",
    [
        ("en", "Items our documents do not answer: 1 (rows marked Open)."),
        ("ja", "当社の書類に答えのない項目：1 件（「未対応」の行）。"),
    ],
)
def test_an_unanswered_clause_is_the_only_statement(tmp_path, lang, words):
    # Arrange
    case = quoted_case(tmp_path, lang, proposal_text="proposal.md")
    # Act
    line = quote_line(case, tmp_path)
    # Assert
    assert line == f'<p id="quoted" class=short>{words}</p>'


def test_the_build_reports_the_quotation_check_and_the_page_does_not(job):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    text = "\n".join(f"{row['ref']} {row['spec']}" for row in case["rows"])
    (job / "src/spec.md").write_text(text + "\n", encoding="utf-8")
    path.write_text(json.dumps({**case, "spec_text": "spec.md", "source_kind": "specification"}), encoding="utf-8")
    words = "The specification column is the whole original"
    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])
    # Assert
    page = (job / "index.html").read_text(encoding="utf-8")
    assert (result.exit_code, words in result.output, words in page) == (
        0,
        True,
        False,
    ), result.output


def test_row_keys_keep_their_old_values_and_count_equal_rows():
    # Arrange
    row = {"ref": "1", "spec": "Show the number."}

    # Act
    keys = row_keys([row, {**row, "item": 3}, row])

    # Assert
    assert keys == ["spec-2565cdfc89df", "spec-2565cdfc89df-2", "spec-2565cdfc89df-3"]


@pytest.mark.parametrize(
    "lang,kind,words",
    [
        ("en", "notice", "Source: public notice. The quoted text was checked against the original."),
        ("ja", "notice", "出典は公告です。引用した本文を原本と照合しました。"),
        ("en", "", "Source: registered document. The quoted text was checked against the original."),
        ("ja", "", "出典は登録された文書です。引用した本文を原本と照合しました。"),
    ],
)
def test_only_a_declared_specification_can_claim_completeness(tmp_path, lang, kind, words):
    # Arrange
    case = quoted_case(tmp_path, lang, source_kind=kind)
    # Act
    line = quote_line(case, tmp_path)
    # Assert
    assert line == f'<p id="quoted" class=short>{words}</p>'
