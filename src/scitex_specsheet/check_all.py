"""Check an explicit inventory and retain a local report."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import storage, verify, verify_sheet
from ._times import parse_iso_time

CHECK_ERRORS = (
    OSError,
    ValueError,
    RuntimeError,
    TypeError,
    KeyError,
    subprocess.SubprocessError,
)
SHEET_TYPES = {".html", ".pdf"}


def _entry(status, name, detail=""):
    return {"status": status, "name": name, "detail": detail}


def _path(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty file or directory path")
    return (root / Path(value).expanduser()).resolve()


def _listed(config, root):
    entries, stopped, active = [], set(), set()
    sheets = config.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        return [_entry("FAIL", "sheets.yaml", "no sheets listed")], stopped
    for i, item in enumerate(sheets, 1):
        name = f"entry {i}"
        try:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("name"), str)
                or not item["name"].strip()
            ):
                raise ValueError("give each sheet a name")
            name = item["name"].strip()
            if "stopped" in item:
                reason = item["stopped"]
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError("give a reason for stopped")
                if item.get("ours"):
                    stopped.add(_path(root, item["ours"]))
                entries.append(_entry("STOPPED", name, reason))
                continue
            ours = _path(root, item.get("ours"))
            active.add(ours)
            originals = item.get("originals")
            if not isinstance(originals, list) or not originals:
                raise ValueError("list at least one original")
            paths = [_path(root, value) for value in originals]
            if ours.suffix not in SHEET_TYPES or any(
                path.suffix not in {".md", ".pdf"} for path in paths
            ):
                raise ValueError(
                    "use an HTML or PDF sheet and Markdown or PDF originals"
                )
            for path in [ours, *paths]:
                if not path.is_file():
                    raise ValueError(f"missing file: {path.name}")
            record = verify_sheet(ours, paths)
            detail = (
                f"{len(record['findings'])} verification findings"
                if record["result"] != "PASS"
                else ""
            )
            entries.append(_entry(record["result"], name, detail))
        except CHECK_ERRORS as error:
            entries.append(_entry("FAIL", name, str(error)))
    return entries, stopped - active


def _looks_like_sheet(path):
    if path.suffix == ".html" and storage.VIEWER_MARK in path.read_text(
        encoding="utf-8"
    ):
        return True
    reader = verify.sheet_html if path.suffix == ".html" else verify.sheet_pdf
    _, _, findings = reader(path)
    if not any(item["kind"] == "no column" for item in findings):
        return True
    return bool(verify.cells_of(path))


def _scan(config, root, stopped):
    entries = []
    folders = config.get("scan", [])
    if not isinstance(folders, list):
        return [_entry("FAIL", "scan", "list the directories to scan")]
    seen = set(stopped)
    for value in folders:
        try:
            folder = _path(root, value)
            if not folder.is_dir():
                raise ValueError(f"missing scan folder: {folder.name}")
        except CHECK_ERRORS as error:
            entries.append(_entry("FAIL", "scan", str(error)))
            continue

        def inaccessible(error):
            entries.append(_entry("FAIL", folder.name, str(error)))

        for directory, dirs, names in os.walk(folder, onerror=inaccessible):
            dirs.sort()
            for filename in sorted(names):
                candidate = Path(directory) / filename
                if candidate.suffix not in SHEET_TYPES or candidate.is_symlink():
                    continue
                if candidate in seen:
                    continue
                seen.add(candidate)
                try:
                    if not _looks_like_sheet(candidate):
                        continue
                    reason, record = verify.saved_status(candidate)
                    if (
                        reason
                        or record.get("mode") != "sheet"
                        or record.get("starts_at")
                    ):
                        entries.append(
                            _entry(
                                "FAIL",
                                filename,
                                f"needs a full PASS ({reason or 'partial check'})",
                            )
                        )
                except CHECK_ERRORS as error:
                    entries.append(
                        _entry("FAIL", filename, f"could not inspect sheet: {error}")
                    )
    return entries


def _report_path():
    return storage.home() / "check-all.json"


def run():
    config_file = storage.home() / "sheets.yaml"
    try:
        config = yaml.safe_load(config_file.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("expected a mapping with a sheets list")
    except (OSError, ValueError, yaml.YAMLError) as error:
        entries = [_entry("FAIL", "sheets.yaml", str(error))]
    else:
        entries, stopped = _listed(config, config_file.parent)
        entries.extend(_scan(config, config_file.parent, stopped))

    report = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "entries": entries,
    }
    path = _report_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        dir=path.parent, prefix=".check-all-"
    ) as directory:
        draft = Path(directory) / path.name
        draft.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        draft.replace(path)
    return report


def last():
    try:
        report = json.loads(_report_path().read_bytes())
        timestamp = report["at"]
        if not isinstance(timestamp, str):
            raise ValueError("invalid report")
        stamp = parse_iso_time(timestamp)
        entries = report["entries"]
        if (
            stamp.tzinfo is None
            or not isinstance(entries, list)
            or not all(
                isinstance(item, dict)
                and all(
                    isinstance(item.get(key), str)
                    for key in ("status", "name", "detail")
                )
                and item["status"] in {"PASS", "FAIL", "STOPPED"}
                for item in entries
            )
        ):
            raise ValueError("invalid report")
    except FileNotFoundError as error:
        raise ValueError(
            "The sheet check has never run. Run sheet validate-all."
        ) from error
    except CHECK_ERRORS as error:
        raise ValueError(
            "The last sheet check report cannot be read. Run sheet validate-all."
        ) from error
    if datetime.now(timezone.utc) - stamp > timedelta(hours=26):
        entries.insert(0, _entry("FAIL", "last run", "older than 26 hours"))
    return report
