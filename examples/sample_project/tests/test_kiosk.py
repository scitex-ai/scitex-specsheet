import runpy
from pathlib import Path

KIOSK = runpy.run_path(str(Path(__file__).parents[1] / "src" / "kiosk.py"))


def test_the_number_goes_up_by_one():
    assert KIOSK["next_number"](11) == 12
