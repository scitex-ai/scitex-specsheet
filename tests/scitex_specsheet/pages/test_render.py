"""Check row names used by the rendered sheet."""

import json

import pytest

from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.render import row_was


def test_row_was_rejects_redirecting_a_current_row(tmp_path):
    # Arrange
    rows = [{"ref": "1", "spec": "Show the number."}, {"ref": "2", "spec": "Print it."}]
    first, second = row_keys(rows)
    (tmp_path / "row_was.json").write_text(
        json.dumps({first: second}), encoding="utf-8"
    )

    # Act
    failure = pytest.raises(ValueError, match=f"{first} still belongs to a current row")

    # Assert
    with failure:
        row_was(tmp_path, rows)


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
