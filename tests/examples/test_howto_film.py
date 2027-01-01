"""Check that the how-to steps have narration in both languages."""

import json
from pathlib import Path


def test_each_howto_step_has_narration_in_both_languages():
    # Arrange
    root = Path(__file__).resolve().parents[2]
    storyboard = root / "scripts" / "howto_film" / "narration.json"

    # Act
    data = json.loads(storyboard.read_text(encoding="utf-8"))

    # Assert
    assert (
        len(data["sentences"]["ja"])
        == len(data["sentences"]["en"])
        == len(data["captions"])
        == 12
    )
