"""Fast CLI discovery check through the supported Python module entry point."""

import json
import subprocess
import sys

import pytest


@pytest.mark.smoke
def test_cli_discovers_public_apis():
    # Arrange
    command = [sys.executable, "-m", "scitex_specsheet", "list-python-apis", "--json"]
    # Act
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=10)
    # Assert
    assert {"verify_sheet", "verify_quotes", "why_not"} <= set(json.loads(result.stdout))
