"""Paths for files owned by SpecSheet."""

import hashlib
import os
import re
import unicodedata
from pathlib import Path

# These fixes preserve existing successful checks, including PDF anchors.
VERIFIER_VERSION_ALIASES = {
    "b637bf961e349f21": "8877c56c64c44fcf",
    "a76c6599fac0a4b2": "8877c56c64c44fcf",
    "af1d4887dba2ee4f": "8877c56c64c44fcf",
    "9f09f456ac02dd93": "f50e0802d3bed114",
    "6188745cab1e648e": "f50e0802d3bed114",
    "eaadd5028b812762": "f50e0802d3bed114",
    "44e4f75d4d11e48f": "f50e0802d3bed114",
}


PROJECT_DIR = Path(".scitex/specsheet")


VIEWER_MARK = 'id="notebook"'


def home():
    return (
        Path(os.environ.get("SCITEX_SPECSHEET_DIR") or "~/.scitex/specsheet")
        .expanduser()
        .resolve()
    )


def library():
    return home() / "library"


def english_name(name):
    """Use ASCII file names so they can be typed and shared across systems."""
    return (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", name) is not None
    )


def library_name(folder):
    """Stable English index name for a repository or standalone page."""
    folder = Path(folder).resolve()
    ascii_name = (
        unicodedata.normalize("NFKD", folder.name).encode("ascii", "ignore").decode()
    )
    stem = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:60] or "sheet"
    digest = hashlib.sha256(os.fsencode(folder)).hexdigest()[:16]
    return f"{stem}-{digest}"


def legacy_sheet_dir(folder):
    """The old managed directory, for reading pre-existing sheets and notes."""
    return library() / library_name(folder)
