import os
from contextlib import contextmanager

import pytest


@pytest.fixture
def scoped_environment():
    @contextmanager
    def apply(**updates):
        previous = {name: os.environ.get(name) for name in updates}
        try:
            for name, value in updates.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = str(value)
            yield
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    return apply


@pytest.fixture(autouse=True)
def specsheet_home(tmp_path, scoped_environment):
    home = tmp_path / "specsheet"
    with scoped_environment(SCITEX_SPECSHEET_DIR=home):
        yield home
