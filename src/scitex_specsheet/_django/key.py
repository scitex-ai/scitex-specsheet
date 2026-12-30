"""The access key of the standalone screen: one random value in a file only its owner reads."""

import os
import secrets
from pathlib import Path

from .. import storage


def path() -> Path:
    chosen = os.environ.get("SCITEX_SPECSHEET_KEY_FILE")
    return Path(chosen).expanduser() if chosen else storage.home() / "access.key"


def load() -> str:
    """The key, created on first use with mode 0600."""
    advice = "Set SCITEX_SPECSHEET_KEY_FILE to a new file in a writable folder."
    try:
        file = path()
    except RuntimeError as error:
        raise ValueError(f"Could not resolve the access key path. {advice}") from error
    try:
        if file.exists() and not file.is_file():
            raise ValueError(f"{file}: the access key path must be a regular file. {advice}")
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(
                os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
            ) as out:
                out.write(secrets.token_urlsafe(32))
        file.chmod(0o600)
        value = file.read_text(encoding="utf-8").strip()
    except UnicodeError as error:
        raise ValueError(f"{file}: the access key is not readable as UTF-8. {advice}") from error
    except OSError as error:
        raise ValueError(f"{file}: could not use the access key file ({error.strerror}). {advice}") from error
    if not value:
        raise ValueError(f"{file}: the access key is empty. {advice}")
    return value
