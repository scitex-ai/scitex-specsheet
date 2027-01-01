"""Exercise the example setup instructions using a locally built wheel."""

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
    shutil.copytree(
        ROOT / "src", checkout / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    instructions = (
        (checkout / "README.md")
        .read_text(encoding="utf-8")
        .split("### Get the examples", 1)[1]
    )
    block = re.search(r"```bash\n(.*?)```", instructions, re.DOTALL)
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    env = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": os.pathsep.join(site.getsitepackages()),
        "PIP_NO_INDEX": "1",
        "PIP_FIND_LINKS": str(wheels),
        "PIP_NO_DEPS": "1",
        "PIP_IGNORE_INSTALLED": "1",
        "PIP_NO_CACHE_DIR": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-build-isolation",
            "-w",
            str(wheels),
            ".",
        ],
        cwd=checkout,
        env=env,
        check=True,
        timeout=90,
    )
    # Act
    setup = block[1].split("git clone", 1)[0] + 'printf "%s\\n" "$release"\n'
    result = subprocess.run(
        ["bash", "-eu"],
        input=setup,
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    release = result.stdout.strip().splitlines()[-1:]
    # Assert
    assert (
        result.returncode,
        (checkout / "specsheet-env/bin/scitex-specsheet").is_file(),
        release,
    ) == (
        0,
        True,
        [
            next(wheels.glob("*.whl"))
            .name.removeprefix("scitex_specsheet-")
            .removesuffix("-py3-none-any.whl")
        ],
    ), result.stdout + result.stderr
