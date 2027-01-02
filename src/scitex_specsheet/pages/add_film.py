"""Attach a finished film and connect its chapters to sheet rows."""

import json
import shutil
from collections import defaultdict
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from ..storage import english_name
from ._case import implementation_parts, japanese, read_object, require
from .columns import configured_columns
from .project import _config
from .readability import _files


def _chapters(path):
    chapters = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(chapters, list), f"{path}: expected a list of chapters")
    titles = set()
    previous = -1
    for index, chapter in enumerate(chapters):
        title = chapter.get("title") if isinstance(chapter, dict) else None
        require(
            isinstance(title, str) and title.strip(),
            f"Chapter {index + 1}: missing title",
        )
        require(title not in titles, f"Two chapters have the same title: {title}")
        titles.add(title)
        start = chapter.get("start")
        require(
            type(start) in (int, float)
            and previous < start < float("inf")
            and (index > 0 or start == 0),
            f"Chapter {title}: use increasing times in seconds, starting at zero",
        )
        previous = start
    return chapters, titles


def _row_links(rows, chapters, titles, overrides):
    by_ref = defaultdict(list)
    for row in rows:
        by_ref[str(row["ref"])].append(row)
    links = {}
    for override in overrides:
        title, separator, ref = override.rpartition("=")
        require(separator and title and ref, f"{override!r}: use --row 'TITLE=REF'")
        require(title in titles, f"No such chapter: {title}")
        require(title not in links, f"More than one --row for chapter: {title}")
        links[title] = ref
    placements = []
    for chapter in chapters:
        title = chapter["title"]
        original = chapter.get("ref")
        ref = links.get(title, "" if original is None else str(original))
        if not ref:
            continue
        require(ref in by_ref, f"Chapter {title}: the sheet has no row {ref}")
        require(len(by_ref[ref]) == 1, f"Chapter {title}: row {ref} is ambiguous")
        placements.append((by_ref[ref][0], chapter))
    require(
        placements, "No chapter belongs to a row. Assign one with --row 'TITLE=REF'."
    )
    return placements


def _write(path, video, target, case):
    with TemporaryDirectory(dir=path.parent, prefix=".add-film-") as directory:
        pending = Path(directory)
        draft = pending / "case.json"
        draft.write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        draft.chmod(path.stat().st_mode & 0o777)
        copy = pending / "film.mp4"
        shutil.copyfile(video, copy)
        backup = pending / "old.mp4"
        if target.exists():
            copy.chmod(target.stat().st_mode & 0o777)
            backup.hardlink_to(target)
        copy.replace(target)
        try:
            draft.replace(path)
        except OSError:
            if backup.exists():
                backup.replace(target)
            else:
                target.unlink()
            raise


def add_film(built, sheet, *, row_links=(), dry_run=False):
    """Import film.mp4 and chapters.json without editing reading records."""
    sheet = Path(sheet)
    if sheet.name == "src" and (sheet / "case.json").is_file():
        sheet = sheet.parent
    path, config = _files(sheet)
    require(not path.parent.is_symlink(), f"{path.parent}: use a real sheet directory")
    case = read_object(path)
    chapters, titles = _chapters(Path(built) / "chapters.json")
    placements = _row_links(case["rows"], chapters, titles, row_links)
    name = case.get("video") or "film.mp4"
    require(
        isinstance(name, str) and english_name(name) and name.lower().endswith(".mp4"),
        "The main video must have a local MP4 filename",
    )
    target = path.parent / name
    require(not target.is_symlink(), f"{target}: use a real sheet video")
    options = _config(config)
    require(
        name not in (options.get("links") or {}),
        f"{target}: the video is a configured link",
    )
    video = Path(built) / "film.mp4"
    require(
        video.is_file() and video.stat().st_size > 0, f"{video}: missing or empty film"
    )
    for row in case["rows"]:
        row["clips"] = [
            clip for clip in row.get("clips", []) if clip.get("video", name) != name
        ]
    remaining = [clip for _, _, clips in implementation_parts(case) for clip in clips]
    starts = {chapter["start"] for chapter in chapters}
    for clip in remaining:
        require(
            clip.get("video", name) != name or clip["start"] in starts,
            f"Clip {clip['id']}: the new film has no chapter at {clip['start']} seconds",
        )
    ids = {clip["id"] for clip in remaining}
    available = (f"c{i}" for i in count(1) if f"c{i}" not in ids)
    for row, chapter in placements:
        row["clips"].append(
            {
                "id": next(available),
                "start": chapter["start"],
                "title": chapter["title"],
            }
        )
    case["video"] = name
    case["chapters"] = [
        {key: chapter[key] for key in ("start", "title")} for chapter in chapters
    ]
    columns = case.get("columns", options.get("columns"))
    if columns is not None:
        require(isinstance(columns, list), "Columns must be an ordered list")
        if not any(
            isinstance(column, dict) and column.get("key") == "video"
            for column in columns
        ):
            label = "動画" if japanese(case) else "Video"
            case["columns"] = [
                *columns,
                {"key": "video", "label": label, "print": False},
            ]
        configured_columns({**case, "columns": case.get("columns", columns)})
    if not dry_run:
        _write(path, video, target, case)
    return len(placements), len(chapters)
