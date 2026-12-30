"""Exercise the checkout installation instructions without using an index."""

import os
import re
import shutil
import site
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    not all(find_spec(name) for name in ("ensurepip", "hatchling")),
    reason="offline installation test needs ensurepip and Hatchling",
)
def test_readme_installation_starts_the_console_command(tmp_path):
    # Arrange
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    for name in ("README.md", "LICENSE", "pyproject.toml"):
        shutil.copyfile(ROOT / name, checkout / name)
    shutil.copytree(ROOT / "src", checkout / "src", ignore=shutil.ignore_patterns("__pycache__"))
    instructions = (checkout / "README.md").read_text(encoding="utf-8").split("## Installation", 1)[1]
    block = re.search(r"```bash\n(.*?)```", instructions, re.DOTALL)
    assert block is not None
    env = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": os.pathsep.join(site.getsitepackages()),
        "PIP_NO_INDEX": "1",
        "PIP_NO_DEPS": "1",
        "PIP_NO_CACHE_DIR": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    # Act
    offline_block = block[1].replace("python -m pip install .", "python -m pip install --no-build-isolation .")
    result = subprocess.run(
        ["bash", "-eu"], input=offline_block, cwd=checkout, env=env,
        capture_output=True, text=True, check=False, timeout=90,
    )
    # Assert
    assert result.returncode == 0, result.stdout + result.stderr
    assert (checkout / ".venv/bin/scitex-specsheet").is_file()
    assert "scitex-specsheet, version" in result.stdout
