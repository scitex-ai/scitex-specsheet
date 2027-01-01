"""Check row names used by the rendered sheet."""

import json

from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.render import page_file, row_was


def test_english_memo_reports_failed_shared_delivery():
    # Arrange
    warning = 'const sendFailed = "Could not save to the shared place.";'

    # Act
    script = page_file("memo.js", "en")

    # Assert
    assert warning in script


def test_row_was_preserves_an_older_version_mapping(tmp_path):
    # Arrange
    rows = [{"ref": "1", "spec": "Show the number."}, {"ref": "2", "spec": "Print it."}]
    first, second = row_keys(rows)
    aliases = {first: {"v1": second}}
    (tmp_path / "row_was.json").write_text(json.dumps(aliases), encoding="utf-8")

    # Act
    result = row_was(tmp_path, rows, "v2")

    # Assert
    assert result == aliases


def test_row_was_keeps_an_existing_direct_alias(tmp_path):
    # Arrange
    rows = [{"ref": "1", "spec": "Show the number."}, {"ref": "2", "spec": "Print it."}]
    first, second = row_keys(rows)
    aliases = {first: second}
    (tmp_path / "row_was.json").write_text(json.dumps(aliases), encoding="utf-8")

    # Act
    result = row_was(tmp_path, rows, "v2")

    # Assert
    assert result == aliases
