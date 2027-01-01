"""Validate evidence attached to individual promises and whole rows."""

import hashlib
import os
import re
import subprocess
from functools import lru_cache
from html import escape
from itertools import zip_longest
from pathlib import Path

from ..storage import english_name
from ._case import PICTURE, TASK, require, say
from ._matching_lists import implementation_points, points
from ._media import check_picture

PICTURES = {".png", ".jpg", ".jpeg", ".svg"}


def document_settings(documents, name):
    settings = documents.get(name) if isinstance(documents, dict) else None
    return settings if isinstance(settings, dict) else {}


def proof_files(row):
    """Yield row files with their one-based positions."""
    proof = row.get("proof")
    if isinstance(proof, list):
        for index, item in enumerate(proof, 1):
            if isinstance(item, dict):
                yield f"proof[{index}].files", item.get("files", []), False
    if isinstance(proof, dict) and "files" in proof:
        yield "proof.files", proof["files"], False
    if "proof_files" in row:
        yield "proof_files", row["proof_files"], True


def export_names(case):
    """Return the visible files and the supporting files barred from the ZIP."""
    documents = case.get("documents")
    shown, private = set(), set()
    for row in case["rows"]:
        for _, files, picture in proof_files(row):
            for item in files:
                name = item["file"]
                allowed = (
                    picture or document_settings(documents, name).get("share") is True
                )
                (shown if allowed else private).add(name)
    return sorted(shown), private


def _pages(path):
    try:
        run = subprocess.run(
            ["pdfinfo", str(path.resolve())],
            capture_output=True,
            text=True,
            env={**os.environ, "LC_ALL": "C"},
            check=True,
            timeout=30,
        )
    except FileNotFoundError:
        raise ValueError("install pdfinfo from Poppler to check PDF pages") from None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ValueError(f"pdfinfo could not read {path.name}") from None
    page_count = re.search(r"^Pages:\s+(\d+)$", run.stdout, re.MULTILINE)
    require(page_count, f"pdfinfo did not report a page count for {path.name}")
    return int(page_count[1])


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_file(item, picture, src, documents, pages, digest):
    if not isinstance(item, dict):
        yield "use an object with a file name"
        return
    if "sha256" in item:
        yield "set sha256 only under documents"
    name = item.get("file")
    if not english_name(name):
        yield "use a local filename in src/ without a path or link"
        return
    path = src / name
    suffix = Path(name).suffix
    pdf = suffix.lower() == ".pdf" and not picture
    if not pdf and suffix not in PICTURES:
        yield f"{name}: use a {'picture' if picture else 'PDF or picture'}"
        return
    if picture and not isinstance(item.get("caption", ""), str):
        yield f"{name}: caption must be text"
    page = item.get("page")
    valid_page = type(page) is int and page > 0
    if pdf and not valid_page:
        yield f"{name}: page must be an integer starting at 1"
    if not pdf and "page" in item:
        yield f"{name}: pictures must not have a page"
    if path.is_symlink() or not path.is_file():
        yield f"{name}: file is missing or linked in src/"
        return
    if pdf and valid_page:
        try:
            count = pages(path)
            if page > count:
                yield f"{name}: page {page} is outside 1 to {count}"
        except ValueError as error:
            yield str(error)
    if not pdf:
        try:
            check_picture(path, name)
        except ValueError as error:
            yield str(error)
    settings = document_settings(documents, name)
    if not picture or "sha256" in settings:
        recorded = settings.get("sha256")
        try:
            present = digest(path)
        except OSError as error:
            yield f"{name}: could not read the file ({error.strerror})"
            return
        if not isinstance(recorded, str) or not re.fullmatch(
            r"[0-9a-fA-F]{64}", recorded
        ):
            yield f'{name}: set documents["{name}"].sha256 to {present}'
        elif recorded.lower() != present:
            yield f"{name}: sha256 differs, recorded {recorded}, present {present}"


def render_sources(proof, lang, shared):
    links = []
    for item in proof.get("files", []):
        name = item["file"]
        label = escape(name)
        page = item.get("page")
        if page is not None:
            label += say(lang, f" {page} ページ", f", page {page}")
        if name in shared:
            fragment = f"#page={page}" if page is not None else ""
            label = f'<a href="src/{escape(name, quote=True)}{fragment}">{label}</a>'
        links.append(f"<li>{label}</li>")
    return f'<ul class="proofSources">{"".join(links)}</ul>' if links else ""


def _has_proof(item, text):
    return bool(text.strip() or (isinstance(item, dict) and item.get("files")))


def _check_points(row, proof, pending):
    proposal = points(row.get("proposal")) or []
    implementation = implementation_points(row.get("implementation")) or []
    if not proposal and "checks" not in row and proof is None:
        return
    counts = {"proposal": len(proposal), "implementation": len(implementation)}
    if isinstance(proof, list) or proof is None:
        counts["proof"] = len(proof or [])
    if "checks" in row:
        checks = row["checks"]
        counts["checks"] = len(checks) if isinstance(checks, list) else 0
    if len(set(counts.values())) != 1:
        yield ", ".join(f"{name} {count}" for name, count in counts.items())
    if not isinstance(proof, list):
        text = proof.get("text", "") if isinstance(proof, dict) else proof
        has_clips = isinstance(proof, dict) and bool(proof.get("clips"))
        if not (isinstance(text, str) and _has_proof(proof, text) or has_clips):
            yield "proof: provide a nonempty whole-row proof or one entry per point"
        return
    for index, (item, work) in enumerate(zip_longest(proof, implementation), 1):
        if item is None:
            continue
        text = item.get("text", "") if isinstance(item, dict) else item
        if not isinstance(text, str):
            continue
        mark = TASK.fullmatch(work) if isinstance(work, str) else None
        state = mark[1].lower() if mark else ""
        present = _has_proof(item, text)
        text = text.strip()
        if pending is None:
            if not present:
                yield f"proof[{index}]: use nonempty proof or —"
            continue
        waiting = text.startswith(pending)
        if state == "x" and (waiting or text == "—" or not present):
            yield f"proof[{index}]: [x] needs proof"
        elif state == " " and not waiting:
            yield f"proof[{index}]: [ ] must begin with {pending!r}"
        elif not state and (waiting or not present):
            yield f"proof[{index}]: unmarked work needs proof or —"


def _check_ticks(source):
    if isinstance(source, list):
        source = "\n".join(f"- {item}" for item in source)
    if not isinstance(source, str):
        return
    for number, line in enumerate(source.splitlines(), 1):
        line = line.strip()
        if line and not (
            line == "—"
            or PICTURE.fullmatch(line)
            or (line.startswith("- ") and TASK.fullmatch(line[2:]))
        ):
            yield f"implementation line {number}: use - [x], - [ ], a picture or —"


def check_proofs(case, src):
    """Collect proof faults before build or lint is allowed to proceed."""
    setting = case.get("proof_check")
    enabled = isinstance(setting, dict)
    faults = []
    pending = None
    ticks_only = False
    if "proof_check" in case:
        if not enabled:
            faults.append("proof_check must be an object")
        else:
            pending = setting.get("pending")
            ticks_only = setting.get("ticks_only", False)
            if "pending" in setting and not (
                isinstance(pending, str) and pending.strip()
            ):
                faults.append("proof_check.pending must be nonempty text")
                pending = None
            if type(ticks_only) is not bool:
                faults.append("proof_check.ticks_only must be true or false")
    documents = case.get("documents")
    pages, digest = lru_cache(None)(_pages), lru_cache(None)(_digest)
    for number, row in enumerate(case["rows"], 1):
        if not isinstance(row, dict):
            continue
        ref, proof = row.get("ref", number), row.get("proof")
        if "sha256" in row and (
            enabled or isinstance(proof, list) or "proof_files" in row
        ):
            faults.append(f"{ref}: set sha256 only under documents")
        if isinstance(proof, dict) and "files" in proof and "sha256" in proof:
            faults.append(f"{ref}: proof: set sha256 only under documents")
        if enabled:
            faults.extend(
                f"{ref}: {fault}" for fault in _check_points(row, proof, pending)
            )
        if ticks_only is True:
            faults.extend(
                f"{ref}: {fault}" for fault in _check_ticks(row.get("implementation"))
            )
        if isinstance(proof, list):
            for index, item in enumerate(proof, 1):
                if not isinstance(item, (str, dict)) or (
                    isinstance(item, dict) and not isinstance(item.get("text", ""), str)
                ):
                    faults.append(
                        f"{ref}: proof[{index}]: use text or an object with text and files"
                    )
                if isinstance(item, dict) and "sha256" in item:
                    faults.append(
                        f"{ref}: proof[{index}]: set sha256 only under documents"
                    )
        for place, files, picture in proof_files(row):
            if not isinstance(files, list):
                faults.append(f"{ref}: {place} must be a list")
                continue
            for index, item in enumerate(files, 1):
                faults.extend(
                    f"{ref}: {place}[{index}]: {fault}"
                    for fault in _check_file(
                        item, picture, src, documents, pages, digest
                    )
                )
    require(not faults, "Proof checks failed:\n" + "\n".join(faults))
