from datetime import datetime

import pytest
from scitex_specsheet._times import parse_iso_time


@pytest.mark.parametrize(
    ("stamp", "expected"),
    [
        ("2030-01-01T00:00:00Z", "2030-01-01T00:00:00+00:00"),
        ("2030-01-01T00:00:00+09:00", "2030-01-01T00:00:00+09:00"),
    ],
)
def test_parse_iso_time_preserves_offset(stamp, expected):
    # Arrange
    expected_time = datetime.fromisoformat(expected)
    # Act
    parsed = parse_iso_time(stamp)
    # Assert
    assert parsed.isoformat() == expected_time.isoformat()


def test_parse_iso_time_rejects_invalid_text():
    # Arrange
    stamp = "invalid"
    # Act
    # Assert
    with pytest.raises(ValueError):
        parse_iso_time(stamp)
