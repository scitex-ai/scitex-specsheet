"""Find managed reading sheets and read older pages from explicitly served folders."""

import fcntl
import html
import json
import os
import re
from pathlib import Path

from . import storage

SKIP = {"node_modules", "__pycache__", "src"}
MARK = storage.VIEWER_MARK
DEPTH = 6


def root():
    """The explicitly served folder or the SpecSheet library."""
    chosen = os.environ.get("SCITEX_SPECSHEET_ROOT")
    return Path(chosen).expanduser().resolve() if chosen else storage.library()


def _title(page):
    text = page.read_text(encoding="utf-8", errors="replace")
    if MARK not in text:
        return None
    found = re.search(r"<title>(.*?)</title>", text, flags=re.DOTALL)
    detail = re.search(r'<small title="(.*?)"', text, flags=re.DOTALL)
    parts = [html.unescape(m.group(1)).strip() for m in (found, detail) if m]
    return " ".join(" / ".join(parts).split()) or page.parent.name


def _add(found, sheet, base):
    page = sheet / "index.html"
    title = _title(page)
    relative = sheet.relative_to(base).as_posix()
    if title:
        found.append((page.stat().st_mtime, {"folder": relative, "title": title}))


def _sheet(folder, base):
    """The real folder of a listed sheet, or None."""
    if folder == "." and (base / "src").is_dir() and (base / "index.html").is_file():
        return base
    parts = Path(folder).parts
    if not parts or Path(folder).is_absolute() or ".." in parts:
        return None
    named = base / folder
    sheet = named.resolve()
    linked = len(parts) == 1 and named.is_symlink()
    if (
        not (linked or sheet.is_relative_to(base))
        or not (sheet / "index.html").is_file()
    ):
        return None
    return sheet


def sheets(base=None):
    """List the explicitly served sheet first, then other sheets newest first."""
    base = base or root()
    found = []
    if not base.is_dir():
        return found
    # A link at the top of the folder is a sheet the owner added by name.
    for link in base.iterdir():
        if (
            link.is_symlink()
            and (link / "index.html").is_file()
            and (link / "src").is_dir()
        ):
            _add(found, link, base)
    for here, folders, files in os.walk(base):
        depth = len(Path(here).relative_to(base).parts)
        has_src = "src" in folders
        kept = Path(here) / ".scitex" / "specsheet" / "page"
        # Not through a link: the sheet must be really inside the folder that is served.
        if (
            (kept / "index.html").is_file()
            and (kept / "src").is_dir()
            and kept.resolve().is_relative_to(base)
        ):
            _add(found, kept, base)
        folders[:] = (
            []
            if depth >= DEPTH
            else [f for f in folders if f not in SKIP and not f.startswith(".")]
        )
        if has_src and "index.html" in files:
            _add(found, Path(here), base)
    found.sort(key=lambda pair: (pair[1]["folder"] != ".", -pair[0]))
    return [item for _, item in found]


def file_of(folder, name, base=None):
    """The path of a sheet's page or asset, or None if it is not inside that sheet."""
    base = base or root()
    sheet = _sheet(folder, base)
    if sheet is None:
        return None
    path = (sheet / name).resolve()
    inside = path == sheet / "index.html" or path.is_relative_to(sheet / "src")
    return path if inside and path.is_file() else None


def _notes_paths(sheet):
    """Return the local log and the older logs for a listed or directly served page."""
    from .pages import project

    sheet = Path(sheet).resolve()
    folder = project.legacy_repository(sheet)
    if folder is None and sheet.is_relative_to(storage.library()):
        managed = sheet.name == "page" and sheet.parent.parent == storage.library()
        kept = sheet.parent if managed else sheet
        return None, (
            storage.home() / "notes" / f"{kept.name}.jsonl",
            kept / "notes.jsonl",
        )
    folder = folder or project.repository(sheet)
    kept = folder / storage.PROJECT_DIR
    if kept.resolve() != kept:
        raise ValueError(f"{kept}: use real directories for .scitex/specsheet")
    legacy = storage.legacy_sheet_dir(folder)
    return kept / "notes.jsonl", (
        storage.home() / "notes" / f"{legacy.name}.jsonl",
        legacy / "notes.jsonl",
    )


def _read_notes(path):
    if path is None or not path.is_file():
        return []
    with path.open(encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        return [json.loads(line) for line in handle if line.strip()]


def _row_scope(scope):
    """Identify the parties, project and note space independently of the film."""
    try:
        parts = json.loads(scope)
    except (TypeError, ValueError):
        return None
    if (
        not isinstance(parts, list)
        or len(parts) not in (3, 4)
        or not all(isinstance(value, str) for value in parts)
    ):
        return None
    return parts[:2] + parts[3:]


def notes(sheet, scope, *, across_films=False):
    """Read the old history and the local log, counting their common prefix once."""
    local, previous = _notes_paths(sheet)
    old = next((path for path in previous if path.is_file()), None)
    prior = _read_notes(old)
    current = _read_notes(local)
    shared = 0
    for older, newer in zip(prior, current):
        if older != newer:
            break
        shared += 1
    space = _row_scope(scope) if across_films else None
    return [
        r["item"]
        for r in prior + current[shared:]
        if r["scope"] == scope
        or (
            space is not None
            and r["item"].get("kind") in ("confirm", "item", "text")
            and isinstance(r["item"].get("row"), str)
            and _row_scope(r["scope"]) == space
        )
    ]


def add_note(sheet, scope, item, *, delivery=None):
    """Append to the project log, accepting a retried delivery only once."""
    path, _ = _notes_paths(sheet)
    if path is None:
        raise ValueError("Open or build the original repository to save notes.")
    path.parent.mkdir(parents=True, exist_ok=True)

    def no_links(name, flags):
        return os.open(name, flags | os.O_NOFOLLOW, 0o600)

    with open(path, "a+b", opener=no_links) as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        entry = {"scope": scope, "item": item}
        if delivery is not None:
            entry["delivery"] = delivery
            handle.seek(0)
            for line in handle:
                if not line.strip():
                    continue
                prior = json.loads(line)
                if prior.get("delivery") != delivery or prior["scope"] != scope:
                    continue
                if prior != entry:
                    raise ValueError(
                        "The note delivery key was reused for different text."
                    )
                return
        if handle.seek(0, os.SEEK_END):
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                handle.write(b"\n")
        record = json.dumps(entry, ensure_ascii=False)
        handle.write(record.encode("utf-8") + b"\n")
