"""Check an explicit inventory and retain a local report."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from glob import escape, glob
from pathlib import Path

import yaml

from . import storage, verify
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


def _newest(root, value):
    path = _path(root, value)
    if path.is_file() or not any(sign in value for sign in "*?["):
        return path
    pattern = Path(value).expanduser()
    absolute = str(pattern) if pattern.is_absolute() else f"{escape(str(root))}/{pattern}"
    matches = (Path(name) for name in glob(absolute))
    files = [file for file in matches if file.is_file()]
    if not files:
        raise ValueError(f"no files match: {value}")
    return max(files, key=lambda file: (file.stat().st_mtime_ns, str(file))).resolve()


def _check_scope(item):
    mode, start = item.get("mode", "sheet"), item.get("start", "")
    if mode not in ("sheet", "quotes"):
        raise ValueError("use sheet or quotes for mode")
    if not isinstance(start, str):
        raise ValueError("give start as text from the originals")
    return mode, start


def _result(record):
    status = record["result"]
    if status == "PASS" and (record.get("mode") == "quotes" or record.get("starts_at")):
        return "PARTIAL"
    return status


def _built_notes(item, root, ours):
    if "built" not in item:
        return None
    built = _path(root, item["built"])
    beside = Path(str(ours) + ".settled.json")
    if beside.is_file():
        return beside
    if built.is_file() and verify.digest(built) == verify.digest(ours):
        return Path(str(built) + ".settled.json")
    return beside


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
                    try:
                        stopped.add(_newest(root, item["ours"]))
                    except ValueError:
                        pass
                entries.append(_entry("STOPPED", name, reason))
                continue
            ours = _newest(root, item.get("ours"))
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
            mode, start = _check_scope(item)
            notes = _built_notes(item, root, ours)
            record = verify.validate(mode, ours, paths, start, notes=notes)
            status = _result(record)
            scope = "quotes only" if mode == "quotes" else ""
            if start:
                scope = ", ".join(filter(None, (scope, f"from {start!r}")))
            findings = f"{len(record['findings'])} verification findings" if status == "FAIL" else ""
            detail = "; ".join(filter(None, (findings, scope)))
            entries.append(_entry(status, name, detail))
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


def _config():
    path = storage.home() / "sheets.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("expected a mapping with a sheets list")
    return config, path.parent


def run():
    try:
        config, root = _config()
    except (OSError, ValueError, yaml.YAMLError) as error:
        entries = [_entry("FAIL", "sheets.yaml", str(error))]
    else:
        entries, stopped = _listed(config, root)
        entries.extend(_scan(config, root, stopped))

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
                and item["status"] in {"PASS", "PARTIAL", "FAIL", "STOPPED"}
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


def _table_row(item, root, index):
    row = dict(name=f"entry {index}", file=None, number=None, stamp=None,
               specification=None, result="UNCHECKED", checked=None)
    try:
        if not isinstance(item, dict):
            raise ValueError("give each sheet a name and file")
        row.update(name=item.get("name") or row["name"], file=item.get("ours"))
        if "stopped" in item:
            row["result"] = "STOPPED"
        if not row["file"] and row["result"] == "STOPPED":
            return row
        ours = _newest(root, row["file"])
        row["file"] = str(ours)
        if not ours.is_file():
            if row["result"] != "STOPPED":
                row["result"] = "MISSING"
            return row
        saved = verify.store() / f"{verify.digest(ours)}.json"
        if not saved.is_file():
            return row
        record = verify._read_saved_record(saved)
        printed = record.get("version") or {}
        row.update(number=printed.get("number"), stamp=printed.get("stamp"),
                   specification=printed.get("specification"), checked=record["time"])
        if row["result"] != "STOPPED":
            mode, start = _check_scope(item)
            if (record.get("mode"), record.get("starts_at") or "") == (mode, start):
                row["result"] = _result(record)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        if row["result"] != "STOPPED":
            row["result"] = f"ERROR: {error}"
    return row


def table():
    """Return one row per configured sheet using the saved record for its bytes."""
    config, root = _config()
    sheets = config.get("sheets")
    if not isinstance(sheets, list):
        raise ValueError("list sheets in sheets.yaml")
    return [_table_row(item, root, index) for index, item in enumerate(sheets, 1)]
