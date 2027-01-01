"""Keep local page versions in a bare Git store, with videos stored by content."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from difflib import SequenceMatcher
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

from ._times import parse_iso_time
from .pages._case import require
from .pages.project import page_for
from .verify import printed_version

SERIES = re.compile(r"[a-z0-9][a-z0-9-]*")
VIDEO = {".mp4", ".webm", ".mov", ".m4v", ".mkv", ".avi", ".ogv"}
HASH = re.compile(r"[0-9a-f]{64}")
BLOCK = {"div", "p", "li", "br", "h4"}
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


def _local_input(path):
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")


def _copy_hash(source, output=None):
    digest = hashlib.sha256()
    with _local_input(source) as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            if output is not None:
                output.write(block)
    return digest.hexdigest()


def _relative(value):
    name = PurePosixPath(value)
    require(
        bool(name.parts)
        and not name.is_absolute()
        and not any(part in {"..", ".git"} for part in name.parts)
        and name.as_posix() == value,
        f"Unsafe snapshot path: {value!r}",
    )
    return name


def _selected_entries(folder, only):
    entries = set()
    for name in {"index.html", *only}:
        entry = folder / _relative(name)
        require(
            entry.is_file() and entry.resolve() == entry,
            f"{name}: choose a file inside the page folder without links.",
        )
        entries.add(entry)
        entries.update(
            parent
            for parent in entry.parents
            if parent.is_relative_to(folder) and parent != folder
        )
    return sorted(entries)


class Store:
    def __init__(self, directory, create=False):
        path = Path(directory).expanduser()
        require(not path.is_symlink(), "Choose a real version store directory.")
        self.path = path.resolve()
        if create and (
            not self.path.exists()
            or self.path.is_dir()
            and not any(self.path.iterdir())
        ):
            self.path.mkdir(parents=True, exist_ok=True)
            self.git("init", "--bare", "--quiet")
        require(
            (self.path / "HEAD").is_file(),
            "No version store found. Use version keep first.",
        )
        require(
            self.git("rev-parse", "--is-bare-repository").strip() == b"true"
            and Path(os.fsdecode(self.git("rev-parse", "--absolute-git-dir").strip()))
            == self.path,
            "Choose a dedicated bare version store.",
        )

    def git(self, *args, data=None, index=None, optional=False):
        env = os.environ.copy()
        for key in tuple(env):
            if key.startswith("GIT_"):
                env.pop(key)
        env.update(
            GIT_AUTHOR_NAME="SpecSheet",
            GIT_COMMITTER_NAME="SpecSheet",
            GIT_AUTHOR_EMAIL="specsheet@localhost",
            GIT_COMMITTER_EMAIL="specsheet@localhost",
        )
        if index is not None:
            env["GIT_INDEX_FILE"] = str(index)
        result = subprocess.run(
            ["git", "-C", str(self.path), *args],
            input=data,
            env=env,
            capture_output=True,
            timeout=120,
        )
        if result.returncode and optional:
            return None
        if result.returncode:
            detail = result.stderr.decode("utf-8", "replace").strip()
            raise ValueError(f"Local version store operation failed ({detail})")
        return result.stdout

    def object(self, data):
        return self.git("hash-object", "-w", "--stdin", data=data).decode().strip()

    def ref(self, name):
        value = self.git("rev-parse", "--verify", name, optional=True)
        return value.decode().strip() if value else ""

    def update(self, ref, new, previous):
        self.git("update-ref", ref, new, previous or "0" * len(new))

    @staticmethod
    def series(name):
        require(
            SERIES.fullmatch(name),
            "Use lowercase a-z, numbers and hyphens for a version name.",
        )
        return f"refs/specsheet/series/{name}"

    def _metadata(self, version):
        return json.loads(self.git("show", f"{version}:manifest.json"))

    def _media(self, path):
        directory = self.path / "media"
        require(not directory.is_symlink(), "The video store must be a real folder.")
        directory.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory, prefix=".video-") as work:
            staged = Path(work) / "video"
            with staged.open("wb") as handle:
                digest = _copy_hash(path, handle)
            target = directory / digest
            try:
                target.hardlink_to(staged)
            except FileExistsError:
                require(
                    _copy_hash(target) == digest,
                    "The existing video hash does not match its stored name.",
                )
        return digest

    def keep(self, name, folder, why, only=()):
        ref = self.series(name)
        require(why.strip(), "Give the reason with --why.")
        folder = Path(folder).expanduser().absolute()
        require(
            folder.is_dir() and folder.resolve() == folder,
            "Use a real page folder without links.",
        )
        folder = page_for(folder)
        require(folder.resolve() == folder, "Use a real page folder without links.")
        require(
            not self.path.is_relative_to(folder),
            "Put the version store outside the folder being kept.",
        )
        entries = _selected_entries(folder, only) if only else sorted(folder.rglob("*"))
        for entry in entries:
            _relative(entry.relative_to(folder).as_posix())
            require(
                not entry.is_symlink()
                and entry.resolve().is_relative_to(folder)
                and (entry.is_file() or entry.is_dir()),
                f"{entry.name}: links, special files and paths outside the folder are refused",
            )
        previous = self.ref(ref)
        files, videos, directories = {}, {}, []
        for entry in entries:
            name_in_tree = entry.relative_to(folder).as_posix()
            if entry.is_dir():
                directories.append(name_in_tree)
            elif entry.suffix.lower() in VIDEO:
                videos[name_in_tree] = self._media(entry)
            else:
                with _local_input(entry) as handle:
                    mode = (
                        "100755"
                        if os.fstat(handle.fileno()).st_mode & 0o111
                        else "100644"
                    )
                    files[name_in_tree] = [mode, self.object(handle.read())]

        require("index.html" in files, "No index.html. Run `page build` first.")
        inventory = {"files": files, "videos": videos, "directories": directories}
        prior = self._metadata(previous) if previous else {}
        if all(prior.get(key) == data for key, data in inventory.items()):
            return previous, False
        stamp = printed_version(folder / "index.html")
        label = (
            " ".join(value for value in (stamp.get("number"), stamp["stamp"]) if value)
            if stamp
            else ""
        )
        metadata = self.object(
            json.dumps({**inventory, "why": why.strip(), "label": label}).encode()
        )
        with tempfile.TemporaryDirectory(dir=self.path, prefix=".index-") as work:
            index = Path(work) / "index"
            self.git("read-tree", "--empty", index=index)
            entries = [f"100644 {metadata}\tmanifest.json\0"]
            entries.extend(
                f"{mode} {oid}\tsnapshot/{path}\0"
                for path, (mode, oid) in files.items()
            )
            self.git(
                "update-index",
                "-z",
                "--index-info",
                data="".join(entries).encode(),
                index=index,
            )
            tree = self.git("write-tree", index=index).decode().strip()
        parent = ["-p", previous] if previous else []
        commit = (
            self.git("commit-tree", tree, *parent, "-m", "Keep page version")
            .decode()
            .strip()
        )
        self.update(ref, commit, previous)
        return commit, True

    def history(self, name):
        ref = self.series(name)
        tip = self.ref(ref)
        if not tip:
            return []
        return self.git("rev-list", tip).decode().splitlines()

    def find(self, name, version):
        require(version.strip(), "Give a version ID or an unambiguous printed version.")
        history = self.history(name)
        matches = [ref for ref in history if ref.startswith(version)]
        if not matches:
            matches = [
                ref for ref in history if version in self._metadata(ref)["label"]
            ]
        require(
            len(matches) == 1,
            f"Expected one version matching {version!r}; found {len(matches)}. "
            f"Use a version ID from 'scitex-specsheet version list {name}'. "
            "Pass the same --store option if you specified one.",
        )
        return matches[0]

    def _notice(self, version):
        current = self.ref(f"refs/specsheet/sent/{version}")
        return current, json.loads(
            self.git("cat-file", "blob", current)
        ) if current else []

    def listing(self, name):
        for version in self.history(name):
            metadata = self._metadata(version)
            metadata["kept_at"] = (
                self.git("show", "-s", "--format=%cI", version).decode().strip()
            )
            yield version, metadata, self._notice(version)[1]

    def sent(self, name, version, recipient, at):
        require(recipient.strip(), "Give the recipient with --to.")
        try:
            parse_iso_time(at)
        except ValueError as error:
            raise ValueError("Use an ISO date or date and time with --at.") from error
        revision = self.find(name, version)
        previous, records = self._notice(revision)
        mark = {"to": recipient.strip(), "at": at}
        if mark not in records:
            updated = self.object(
                json.dumps([*records, mark], ensure_ascii=False).encode()
            )
            self.update(f"refs/specsheet/sent/{revision}", updated, previous)

    def restore(self, name, version, target):
        revision = self.find(name, version)
        target = Path(target).expanduser().absolute()
        require(
            not (target.exists() or target.is_symlink()),
            f"{target.name}: restore destination already exists",
        )
        require(
            target.parent.resolve() == target.parent,
            "Choose a destination without linked parent directories.",
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        manifest = self._metadata(revision)
        require(
            not (self.path / "media").is_symlink(),
            "The video store must be a real folder.",
        )
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".restore-") as work:
            draft = Path(work) / "page"
            draft.mkdir()
            for directory in manifest["directories"]:
                (draft / _relative(directory)).mkdir(parents=True, exist_ok=True)
            for path, (mode, _) in manifest["files"].items():
                restored = draft / _relative(path)
                restored.parent.mkdir(parents=True, exist_ok=True)
                restored.write_bytes(self.git("show", f"{revision}:snapshot/{path}"))
                if mode == "100755":
                    restored.chmod(restored.stat().st_mode | 0o111)
            for path, digest in manifest["videos"].items():
                require(HASH.fullmatch(digest), f"{path}: invalid stored video hash")
                restored = draft / _relative(path)
                restored.parent.mkdir(parents=True, exist_ok=True)
                source = self.path / "media" / digest
                require(
                    source.is_file() and not source.is_symlink(),
                    f"{path}: stored video hash object is missing",
                )
                with restored.open("wb") as handle:
                    require(
                        _copy_hash(source, handle) == digest,
                        f"{path}: stored video hash does not match",
                    )
            target.mkdir()
            draft.rename(target)
        return target

    def diff(self, name, old, new):
        first, second = (self.find(name, version) for version in (old, new))
        before, after = (
            _sentences(self.git("show", f"{version}:snapshot/index.html").decode())
            for version in (first, second)
        )
        for row, changes in _changes(before, after):
            yield f"Row {row[0]}"
            yield from (f"{sign} {line}" for sign, line in changes)

    def write_page(self, name, out):
        """Write all versions and adjacent text changes to a standalone HTML file."""
        history = list(self.listing(name))
        require(history, f"No kept versions for {name}. Use version keep first.")
        sections, newer = [], None
        for version, metadata, notices in history:
            rows = (
                _sentences(self.git("show", f"{version}:snapshot/index.html").decode())
                if "index.html" in metadata["files"]
                else None
            )
            if newer is not None:
                sections.append(_history_section(*newer, rows))
            newer = version, metadata, notices, rows
        sections.append(_history_section(*newer, first=True))
        title = f"Version history for {escape(name)}"
        page = (
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{title}</title><style>"
            "body{font:1rem/1.55 system-ui,sans-serif;margin:2rem auto;max-width:60rem;"
            "padding:0 1rem;overflow-wrap:anywhere}section{border-top:1px solid}"
            "del,ins{display:block}del::before{content:'− '}ins::before{content:'+ '}"
            "</style></head><body>"
            f"<h1>{title}</h1>{''.join(sections)}</body></html>\n"
        )
        out = Path(out).expanduser()
        with tempfile.TemporaryDirectory(dir=out.parent, prefix=".history-") as work:
            draft = Path(work) / "history.html"
            draft.write_text(page, encoding="utf-8")
            out.hardlink_to(draft)
        return len(history)


def _changes(before, after):
    for row in dict.fromkeys([*before, *after]):
        old_lines, new_lines = before.get(row, []), after.get(row, [])
        changes = []
        for kind, i, j, k, stop in SequenceMatcher(
            None, old_lines, new_lines, autojunk=False
        ).get_opcodes():
            if kind != "equal":
                changes.extend(("-", line) for line in old_lines[i:j])
                changes.extend(("+", line) for line in new_lines[k:stop])
        if changes:
            yield row, changes


def _history_diff(before, after, first):
    if first:
        return "<p>First kept version.</p>"
    if before is None or after is None:
        return "<p>Row text comparison unavailable: a snapshot has no index.html.</p>"
    tags = {"-": "del", "+": "ins"}
    sections = []
    for (label, _), changes in _changes(before, after):
        sections.append(f"<h3>Row {escape(label)}</h3>")
        for sign, line in changes:
            tag = tags[sign]
            sections.append(f"<{tag}>{escape(line)}</{tag}>")
    return "".join(sections) or "<p>No row text changed.</p>"


def _history_section(version, metadata, notices, rows, before=None, *, first=False):
    kept = parse_iso_time(metadata["kept_at"]).astimezone().isoformat(sep=" ")
    sent = "".join(
        f"<li>{escape(mark['to'])} ({escape(mark['at'])})</li>" for mark in notices
    )
    label = escape(metadata["label"]) or "No printed version"
    return (
        f"<section><h2>{label}</h2><p><code>{escape(version)}</code>"
        f" · kept {escape(kept)}</p><p>{escape(metadata['why'])}</p>"
        + (f"<p>Sent to</p><ul>{sent}</ul>" if sent else "")
        + _history_diff(before, rows, first)
        + "</section>"
    )


class _PageRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.rows = []
        self.row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        role = self.stack[-1][1] if self.stack else ""
        classes = (attrs.get("class") or "").split()
        if tag == "article" and "again" not in classes:
            self.row = {"label": [], "body": []}
            self.rows.append(self.row)
        if (
            tag in {"script", "style", "template"}
            or "hidden" in attrs
            or "rowExcerpts" in classes
        ):
            role = "hidden"
        if self.row is not None and role != "hidden":
            if "cellBody" in classes:
                role = "body"
            if tag == "strong" and role != "body" and not self.row["label"]:
                role = "label"
            if role == "body" and tag in BLOCK:
                self.row["body"].append("\n")
        if tag not in VOID:
            self.stack.append((tag, role))

    def handle_endtag(self, tag):
        if (
            tag in BLOCK
            and self.row is not None
            and self.stack
            and self.stack[-1][1] == "body"
        ):
            self.row["body"].append("\n")
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag == "article":
            self.row = None

    def handle_data(self, data):
        if self.row is not None and self.stack and self.stack[-1][1] in self.row:
            self.row[self.stack[-1][1]].append(data)


def _sentences(html):
    parser = _PageRows()
    parser.feed(html)
    parser.close()
    result, counts = {}, {}
    for i, row in enumerate(parser.rows, 1):
        label = "".join(row["label"]).strip() or str(i)
        counts[label] = counts.get(label, 0) + 1
        parts = re.split(r"(?<=[。！？!?])|(?<=\.)(?=\s|$)|\n+", "".join(row["body"]))
        result[(label, counts[label])] = [
            " ".join(part.split()) for part in parts if part.strip()
        ]
    return result
