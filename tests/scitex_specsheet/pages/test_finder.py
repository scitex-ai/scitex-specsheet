import json

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.finder import find


def make_case(folder, pages, *, documents=None):
    src = folder / "src"
    src.mkdir()
    path = src / "case.json"
    case = {
        "documents": {"manual.pdf": {}} if documents is None else documents,
        "rows": [{"ref": "1.1", "spec": "Open the green lid."}],
    }
    path.write_text(json.dumps(case), encoding="utf-8")
    with load_pymupdf().open() as document:
        for words in pages:
            document.new_page().insert_text((40, 60), words)
        document.save(src / "manual.pdf")
    return path


def test_preview_does_not_write_case(tmp_path):
    # Arrange
    path = make_case(tmp_path, ["Open the green lid."])
    before = path.read_bytes()

    # Act
    result = CliRunner().invoke(main, ["page", "find-quotes", str(tmp_path)])

    # Assert
    assert (result.exit_code, result.output.strip(), path.read_bytes()) == (
        0,
        "Row 1.1 (spec): manual.pdf page 1\nWould add 1 excerpt.",
        before,
    )


@pytest.mark.parametrize("flags,written", [([], False), (["--write"], True)])
def test_json_reports_quote_count_and_findings(tmp_path, flags, written):
    # Arrange
    path = make_case(tmp_path, ["Open the green lid."])
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"].append({"ref": "1.2", "spec": "Close the yellow lid."})
    path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    result = CliRunner().invoke(
        main, ["page", "find-quotes", str(tmp_path), "--json", *flags]
    )
    saved = json.loads(path.read_text(encoding="utf-8"))

    # Assert
    assert (
        result.exit_code,
        json.loads(result.output),
        "excerpts" in saved["rows"][0],
    ) == (
        0,
        {
            "count": 1,
            "matches": [
                {"row": "1.1", "column": "spec", "file": "manual.pdf", "pages": [1]}
            ],
            "findings": ["Row 1.2 (spec): quote not found"],
            "write": written,
        },
        written,
    )


def test_write_keeps_quote_parts_in_page_order(tmp_path):
    # Arrange
    path = make_case(tmp_path, ["Open the", "green lid."])

    # Act
    find(tmp_path, write=True)
    row = json.loads(path.read_text(encoding="utf-8"))["rows"][0]

    # Assert
    assert row["excerpts"] == [
        {
            "column": "spec",
            "document": "manual.pdf",
            "parts": [
                {"page": 1, "quote": "Open the"},
                {"page": 2, "quote": "green lid."},
            ],
        }
    ]


@pytest.mark.parametrize(
    "pages,reason",
    [
        (["Open the green lid.", "Open the green lid."], "quote occurs more than once"),
        (["", "Close the yellow lid."], "pages without text: manual.pdf page 1"),
        (["Close the yellow lid."], "quote not found"),
    ],
)
def test_reports_uncertain_rows(tmp_path, pages, reason):
    # Arrange
    path = make_case(tmp_path, pages)
    before = path.read_bytes()

    # Act
    matches, findings = find(tmp_path, write=True)

    # Assert
    assert (matches, findings, path.read_bytes()) == (
        [],
        [f"Row 1.1 (spec): {reason}"],
        before,
    )
