"""Check invented specification numbers against the words under them."""

import pytest

from scitex_specsheet.pages.quotes import check_verbatim


def case_with_spec(tmp_path, original, rows):
    (tmp_path / "spec.md").write_text(original, encoding="utf-8")
    return {"spec_text": "spec.md", "rows": rows}


@pytest.mark.parametrize(
    "ref,original,words",
    [
        ("5(1)", "5 Display\n(1) Show the number.", "Show the number."),
        (
            "4.(1)・1",
            "4. Display\n(1) Screen\n・1 Show the number.",
            "Show the number.",
        ),
        ("5(1)", "５ Display\n（１） Show ２ digits.", "Show ２ digits."),
        (
            "10.1①",
            "10. Display\n1 Screen\n① Show the number.",
            "10. Display\n1 Screen\n① Show the number.",
        ),
    ],
)
def test_verbatim_accepts_joined_numbers(tmp_path, ref, original, words):
    # Arrange
    case = case_with_spec(tmp_path, original, [{"ref": ref, "spec": words}])
    # Act
    count = check_verbatim(case, tmp_path)
    # Assert
    assert count == 1


@pytest.mark.parametrize(
    "ref,original,words,error",
    [
        (
            "5(1)",
            "5 Display\n6 Printer\n(1) Print a receipt.",
            "Print a receipt.",
            "ref is not a number",
        ),
        (
            "10.1①",
            "10. Display\nA note.\n1 Screen\n① Show the number.",
            "10. Display\nA note.\n1 Screen\n① Show the number.",
            "ref is not a number",
        ),
        (
            "5(1)",
            "５ Display\n（１） Show ２ digits.",
            "Show 2 digits.",
            "differs from spec",
        ),
        (
            "5.1",
            "5 Display\n① Show the number.",
            "Show the number.",
            "ref is not a number",
        ),
    ],
)
def test_verbatim_rejects_a_wrong_number_or_changed_quote(
    tmp_path, ref, original, words, error
):
    # Arrange
    case = case_with_spec(tmp_path, original, [{"ref": ref, "spec": words}])
    # Act
    failure = pytest.raises(ValueError, match=error)
    # Assert
    with failure:
        check_verbatim(case, tmp_path)


def test_verbatim_accepts_continued_rows_in_order(tmp_path):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "5 Display\nShow the number.\nSet the timer.\n6 Print a receipt.",
        [
            {"ref": "5", "spec": words}
            for words in ("Show the number.", "Set the timer.")
        ],
    )
    # Act
    count = check_verbatim(case, tmp_path)
    # Assert
    assert count == 2


@pytest.mark.parametrize(
    "original,ref,quotes,expected_hint",
    [
        (
            "5 Display\nShow the number.",
            "5",
            ("Show the number.", "Show the number."),
            "",
        ),
        ("| 3.1 | Show the number. |", "3.1", ("Show the number.",), "Hint"),
        ("第3条 表示する。", "第3条", ("表示する。",), "Hint"),
        (
            "See 3.1 for display.\nShow the number.",
            "3.1",
            ("Show the number.",),
            "Hint",
        ),
        ("Section 3.\n1 Show the number.", "3.1", ("Show the number.",), "Hint"),
    ],
)
def test_verbatim_keeps_legacy_rows(
    tmp_path, capsys, original, ref, quotes, expected_hint
):
    # Arrange
    case = case_with_spec(
        tmp_path, original, [{"ref": ref, "spec": words} for words in quotes]
    )
    # Act
    count = check_verbatim(case, tmp_path)
    hint = capsys.readouterr().err.partition(": ")[0]
    # Assert
    assert (count, hint) == (len(quotes), expected_hint)


@pytest.mark.parametrize(
    "quotes",
    [
        ("Set the timer.", "Show the number."),
        ("Show the number.", "Print a receipt."),
        ("Show the number.", "Light the lamp.", "Show the number.", "Set the timer."),
    ],
)
def test_verbatim_hints_for_legacy_rows_outside_their_place(tmp_path, capsys, quotes):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "5 Display\nShow the number.\nSet the timer.\nLight the lamp.\n6 Print a receipt.",
        [{"ref": "5", "spec": words} for words in quotes],
    )
    # Act
    count = check_verbatim(case, tmp_path)
    hints = capsys.readouterr().err
    # Assert
    assert (count, hints.count("continued spec is out of order")) == (len(quotes), 1)


@pytest.mark.parametrize("second", ["Show the number.", "Print a receipt."])
def test_verbatim_rejects_a_joined_number_outside_its_place(tmp_path, second):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "5 Display\n(1) Screen\nShow the number.\nSet the timer.\n6 Print a receipt.",
        [{"ref": "5(1)", "spec": words} for words in ("Set the timer.", second)],
    )
    # Act
    failure = pytest.raises(ValueError, match="continued spec is out of order")
    # Assert
    with failure:
        check_verbatim(case, tmp_path)


def test_verbatim_reads_the_requested_list_item(tmp_path):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "4. Display\n(1) Screen\n• Show the number.\n• Set the timer.\n• Light the lamp.",
        [{"ref": "4.(1)", "item": 3, "spec": "Light the lamp."}],
    )
    # Act
    count = check_verbatim(case, tmp_path)
    # Assert
    assert count == 1


def test_verbatim_rejects_the_wrong_list_item(tmp_path):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "4.(1) Screen\n• Show the number.\n• Set the timer.\n• Light the lamp.",
        [{"ref": "4.(1)", "item": 2, "spec": "Light the lamp."}],
    )
    # Act
    failure = pytest.raises(ValueError, match="spec does not match list item 2")
    # Assert
    with failure:
        check_verbatim(case, tmp_path)


def test_verbatim_hints_when_the_list_cannot_be_read(tmp_path, capsys):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "5 Display\nShow the number.",
        [{"ref": "5", "item": 1, "spec": "Show the number."}],
    )
    # Act
    result = check_verbatim(case, tmp_path), capsys.readouterr().err
    # Assert
    assert result == (1, "Hint: row 5: could not read a list for item 1 in spec.md\n")


@pytest.mark.parametrize("item", [0, -1, True, "1", 1.5, None])
def test_verbatim_rejects_an_invalid_item(tmp_path, item):
    # Arrange
    case = case_with_spec(
        tmp_path,
        "5 Display\n• Show the number.",
        [{"ref": "5", "item": item, "spec": "Show the number."}],
    )
    # Act
    failure = pytest.raises(ValueError, match="item")
    # Assert
    with failure:
        check_verbatim(case, tmp_path)
