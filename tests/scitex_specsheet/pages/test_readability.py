"""Readability hints apply to the checked-in case, before any build."""

import json

import pytest
import yaml
from click.testing import CliRunner

from scitex_specsheet._cli import main


def write_case(folder, rows, limits=None, *, notes=()):
    kept = folder / ".scitex/specsheet"
    kept.mkdir(parents=True, exist_ok=True)
    (kept / "case.json").write_text(
        json.dumps({"rows": rows, "notes": list(notes)}), encoding="utf-8"
    )
    if limits is not None:
        (kept / "config.yaml").write_text(
            yaml.safe_dump({"readability": limits}), encoding="utf-8"
        )
    return kept


LONG_ROW = {
    "spec": "Show a number.",
    "status": "shown",
    "implementation": "## Done\n- Will add a result at localhost.\n- See ~/draft and 85cfe9a0babc.\n"
    + "This sentence is longer than the configured limit.",
    "checks": ["The screen was visible"],
}


@pytest.mark.parametrize("strict", [False, True])
def test_read_reports_hints_and_only_strict_mode_fails(tmp_path, strict):
    # Arrange
    kept = write_case(
        tmp_path,
        [LONG_ROW] * 5,
        {
            "max_rows": 4,
            "max_points": 1,
            "max_answer_chars": 25,
            "max_sentence_chars": 20,
        },
    )
    flags = ["--strict"] if strict else []
    # Act
    result = CliRunner().invoke(main, ["page", "read", *flags, str(tmp_path)])
    # Assert
    categories = (
        "rows",
        "points",
        "characters",
        "sentence",
        "hash",
        "local address",
        "home path",
        "plan",
        "repeated check",
    )
    assert (
        result.exit_code,
        all(category in result.output for category in categories),
        (kept / "page").exists(),
        "85cfe9a0babc" in result.output,
    ) == (int(strict), True, False, False), result.output


@pytest.mark.parametrize("status", [[], 3])
def test_read_names_a_row_with_a_non_text_status(tmp_path, status):
    # Arrange
    write_case(
        tmp_path, [{"status": status, "implementation": "Will check the display."}]
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])
    # Assert
    assert (result.exit_code, result.output.strip()) == (
        1,
        "Error: Row 1.status must be text",
    ), result.exception


def test_read_understands_japanese_and_honors_documented_row_exception(tmp_path):
    # Arrange
    row = {"implementation": "## 実装済み\n- 確認する予定です。\n- 値を表示した。"}
    write_case(
        tmp_path,
        [row, {**row, "read_exception": "The exact list is required."}],
        {"max_points": 1},
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])
    # Assert
    assert (
        result.exit_code,
        "Row 1" in result.output
        and "plan" in result.output
        and "points" in result.output,
        "Row 2" in result.output,
    ) == (0, True, False), result.output


def test_read_is_quiet_for_a_short_standalone_case(tmp_path):
    # Arrange
    source = tmp_path / "src"
    source.mkdir()
    (source / "case.json").write_text(
        '{"rows": [{"implementation": "Shows the number."}]}'
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert (result.exit_code, "No readability hints" in result.output) == (0, True)


def test_read_ignores_original_words_and_short_proof_commit_ids(tmp_path):
    # Arrange
    write_case(
        tmp_path,
        [
            {
                "spec": "As needed inspect localhost, ~/private and f02cafe20cba.",
                "implementation": "The indicator works.",
                "proof": "cfe9a0b and cfe9a0b1234",
            }
        ],
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert (result.exit_code, "No readability hints" in result.output) == (0, True)


@pytest.mark.parametrize(
    "proof, expected",
    [
        ("report.pdf", True),
        ({"text": "[report.pdf](src/report.pdf)"}, True),
        (["`src/report.pdf`", "The queue number was visible."], True),
        ("The queue number was visible in [report.pdf](src/report.pdf).", False),
        ("[The display showed A012](src/report.pdf)", False),
    ],
)
def test_read_hints_when_proof_only_names_a_file(tmp_path, proof, expected):
    # Arrange
    write_case(tmp_path, [{"ref": "1.1", "proof": proof}])

    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])

    # Assert
    assert ("Row 1.1: proof only names a file" in result.output) is expected


@pytest.mark.parametrize(
    "heading", ["実装したこと", "対応したこと", "確かめたこと", "確認したこと"]
)
def test_read_recognizes_japanese_done_headings(tmp_path, heading):
    # Arrange
    write_case(tmp_path, [{"implementation": f"## {heading}\n- 画面は対応予定。"}])
    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])
    # Assert
    assert "a plan appears" in result.output


@pytest.mark.parametrize("bullet", ["- ", "・", "・\u3000"])
def test_read_distinguishes_checkbox_states_and_reports_vague_words(tmp_path, bullet):
    # Arrange
    write_case(
        tmp_path,
        [
            {"implementation": f"## 実装したこと\n{bullet}[ ] 画面は対応予定。"},
            {"implementation": f"{bullet}[X] 画面は対応予定。"},
            {
                "implementation": "適宜、適切に表示。 Review as appropriate and as needed in due course."
            },
        ],
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])
    # Assert
    assert (
        "Row 1 implementation: contains an open task box." in result.output,
        "Row 1 implementation: a plan" in result.output,
        "Row 2 implementation: a plan" in result.output,
        all(
            word in result.output
            for word in (
                "適宜",
                "適切に",
                "as appropriate",
                "as needed",
                "in due course",
            )
        ),
    ) == (True, False, True, True), result.output


@pytest.mark.parametrize(
    "row,note",
    [
        ({"status": "implemented"}, "The indicator is a prototype."),
        ({"implementation": "**状態：実装した**"}, "表示器は試作です。"),
        ({"implementation": "**Status: Implemented**"}, "This is a prototype."),
        ({"status": "実装済み"}, "表示器はプロトタイプです。"),
    ],
)
def test_read_reports_implemented_rows_with_prototype_notes(tmp_path, row, note):
    # Arrange
    write_case(tmp_path, [row], notes=[note])
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert (result.exit_code, "Row 1: marked implemented" in result.output) == (
        1,
        True,
    ), result.output


def test_read_accepts_a_prototype_row_with_prototype_notes(tmp_path):
    # Arrange
    write_case(tmp_path, [{"status": "prototype"}], notes=["This is a prototype."])
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    "row,notes,label",
    [
        ({"implementation": "Use the DRAFT [route] here."}, [], "Row 1"),
        ({"checks": ["A draft [route] was checked."]}, [], "Row 1"),
        ({}, ["Consult the draft [route]."], "Note 1"),
    ],
)
def test_read_flags_configured_words_without_echoing_them(tmp_path, row, notes, label):
    # Arrange
    write_case(tmp_path, [row], {"forbidden_words": ["draft [route]"]}, notes=notes)
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert (
        result.exit_code,
        f"{label}: contains wording listed in readability.forbidden_words"
        in result.output,
        "draft [route]" in result.output.casefold(),
    ) == (1, True, False), result.output


def test_read_treats_forbidden_words_as_literals(tmp_path):
    # Arrange
    write_case(
        tmp_path,
        [{"implementation": "Use the draft r."}],
        {"forbidden_words": ["draft [route]"]},
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert result.exit_code == 0, result.output


def test_read_ignores_forbidden_words_in_original_spec(tmp_path):
    # Arrange
    write_case(
        tmp_path,
        [{"spec": "Keep the draft [route]."}],
        {"forbidden_words": ["draft [route]"]},
    )
    # Act
    result = CliRunner().invoke(main, ["page", "read", "--strict", str(tmp_path)])
    # Assert
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("words", ["draft", ["  "], [8], None])
def test_read_names_invalid_forbidden_words_configuration(tmp_path, words):
    # Arrange
    write_case(tmp_path, [{}], {"forbidden_words": words})
    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])
    # Assert
    assert (result.exit_code, result.output.strip()) == (
        1,
        "Error: config.yaml readability.forbidden_words must be a list of nonempty text",
    ), result.output


@pytest.mark.parametrize("proof_setting,expected", [({}, False), (None, True)])
def test_read_point_limit_depends_on_proof_check(tmp_path, proof_setting, expected):
    # Arrange
    row = {"ref": "2.4a", "implementation": "- As needed.\n" * 8}
    kept = write_case(tmp_path, [row])
    (kept / "case.json").write_text(
        json.dumps({"rows": [row], "proof_check": proof_setting})
    )

    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])

    # Assert
    assert (
        "8 points exceeds the per-answer limit of 5." in result.output,
        "vague wording: as needed" in result.output,
    ) == (expected, True)


@pytest.mark.parametrize("proof_setting,expected", [({}, False), (None, True)])
def test_read_open_check_hint_uses_row_ref(tmp_path, proof_setting, expected):
    # Arrange
    row = {"ref": "2.4a", "implementation": "- [ ] Check display."}
    kept = write_case(tmp_path, [row])
    (kept / "case.json").write_text(
        json.dumps({"rows": [row], "proof_check": proof_setting})
    )

    # Act
    result = CliRunner().invoke(main, ["page", "read", str(tmp_path)])

    # Assert
    assert (
        "Row 2.4a implementation: contains an open task box." in result.output
    ) is expected
