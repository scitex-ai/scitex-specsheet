import pytest


@pytest.fixture(autouse=True)
def specsheet_home(tmp_path, monkeypatch):
    home = tmp_path / "specsheet"
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(home))
    return home
