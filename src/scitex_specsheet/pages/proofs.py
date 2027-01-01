"""Validate evidence attached to individual promises and whole rows."""

import hashlib
import os
import re
import subprocess
import unicodedata
from functools import lru_cache
from html import escape
from itertools import zip_longest
from pathlib import Path

import click

from ..storage import english_name
from ._case import PICTURE, TASK, require, say
from ._matching_lists import BULLET, points, statement_positions
from ._media import check_picture
from ._wording import check_wording, completed_forms, loose_match
from .result_links import result_files, words_only

PICTURES = {".png", ".jpg", ".jpeg", ".svg"}
TEXT_FILES = {".csv", ".txt"}


def is_text_file(name):
    return Path(name).suffix.lower() in TEXT_FILES


def read_proof_text(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp932")
        except UnicodeDecodeError:
            raise ValueError(f"{path.name}: use UTF-8 or CP932 text") from None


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


def check_proof_file_wording(case, src):
    result_files(case, src, wording=True)
    names = {
        item["file"]
        for row in case["rows"]
        for _, files, _ in proof_files(row)
        for item in files
        if is_text_file(item["file"])
    }
    for name in sorted(names):
        try:
            check_wording(read_proof_text(src / name))
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from None


def export_names(case):
    """Return the visible files and the supporting files barred from the ZIP."""
    documents = case.get("documents")
    shown, private = set(), set()
    for number, row in enumerate(case["rows"], 1):
        for _, files, picture in proof_files(row):
            for item in files:
                name = item["file"]
                share = document_settings(documents, name).get("share")
                require(
                    not is_text_file(name) or share is True,
                    f"{row.get('ref', number)}: set documents share: true to export {name}",
                )
                require(
                    not picture or share is not False,
                    f"{row.get('ref', number)}: {name} is in proof_files but has share: false",
                )
                (shown if picture or share is True else private).add(name)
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
    text = is_text_file(name)
    if not pdf and not text and suffix not in PICTURES:
        yield f"{name}: use a {'picture' if picture else 'PDF, picture'}, CSV or TXT"
        return
    if picture and not isinstance(item.get("caption", ""), str):
        yield f"{name}: caption must be text"
    page = item.get("page")
    valid_page = type(page) is int and page > 0
    if pdf and not valid_page:
        yield f"{name}: page must be an integer starting at 1"
    if not pdf and "page" in item:
        yield f"{name}: {'text files' if text else 'pictures'} must not have a page"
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
    if text:
        try:
            read_proof_text(path)
        except (OSError, ValueError) as error:
            yield str(error)
    elif not pdf:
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


def render_sources(proof, lang, shared, documents=None):
    links = []
    for item in proof.get("files", []):
        name = item["file"]
        if is_text_file(name):
            links.append(f"<li>{text_file_link(name)}</li>")
            continue
        title = document_settings(documents, name).get("label")
        label = escape(title if isinstance(title, str) and title.strip() else name)
        page = item.get("page")
        if page is not None:
            label += say(lang, f" {page} ページ", f", page {page}")
        if name in shared:
            fragment = f"#page={page}" if page is not None else ""
            label = f'<a href="src/{escape(name, quote=True)}{fragment}">{label}</a>'
        links.append(f"<li>{label}</li>")
    return f'<ul class="proofSources">{"".join(links)}</ul>' if links else ""


def text_file_link(name):
    label = escape(name)
    return f'<a class="proofFile" href="src/{label}" target="_blank" rel="noopener">{label}</a>'


def _has_proof(item, text):
    return bool(text.strip() or (isinstance(item, dict) and item.get("files")))


def _proposal_points(source):
    items = points(source)
    if items is not None:
        return items
    if not isinstance(source, str) or not source.strip():
        return []
    if any(
        re.match(r"(?:[-*](?:[ \t]|$)|・)", line.strip())
        for line in source.splitlines()
    ):
        return None
    return [source.strip()]


def _work_lines(source):
    if isinstance(source, list):
        for number, item in enumerate(source, 1):
            if isinstance(item, str):
                yield number, item.strip(), True
    elif isinstance(source, str):
        for number, line in enumerate(source.splitlines(), 1):
            line = line.strip()
            bullet = BULLET.fullmatch(line)
            yield number, bullet[1] if bullet else line, bullet is not None


def _is_tick(text):
    return bool(re.match(r"\[[ xX]\]", text))


def _waiting(text, pending):
    return pending is not None and unicodedata.normalize("NFKC", text).startswith(
        unicodedata.normalize("NFKC", pending.strip())
    )


def _wrong_dash(text):
    return text in {"-", "–", "―", "ー", "－"}


def _check_points(row, proposal, implementation, proof, pending, needs_proof):
    counts = {"proposal": len(proposal), "implementation": len(implementation)}
    if isinstance(proof, list) or proof is None:
        counts["proof"] = len(proof or [])
    if "checks" in row:
        checks = row["checks"]
        counts["checks"] = len(checks) if isinstance(checks, list) else 0
    if len(set(counts.values())) != 1:
        yield ", ".join(f"{name} {count}" for name, count in counts.items())
    if proof is None and not needs_proof:
        return
    if not isinstance(proof, list):
        text = proof.get("text", "") if isinstance(proof, dict) else proof
        has_clips = isinstance(proof, dict) and bool(proof.get("clips"))
        if not (isinstance(text, str) and _has_proof(proof, text) or has_clips):
            yield "proof: provide a nonempty whole-row proof or one entry per point"
        elif isinstance(text, str):
            text = text.strip()
            if _wrong_dash(text):
                yield "proof: write — for a dash"
            elif any(re.match(r"\[[xX]\]", work) for work in implementation) and (
                _waiting(text, pending) or (pending is not None and text == "—")
            ):
                yield "proof: [x] needs proof"
        return
    for index, (item, work) in enumerate(zip_longest(proof, implementation), 1):
        if item is None:
            continue
        text = item.get("text", "") if isinstance(item, dict) else item
        if not isinstance(text, str):
            continue
        state = work[1].lower() if isinstance(work, str) and _is_tick(work) else ""
        present = _has_proof(item, text)
        text = text.strip()
        if _wrong_dash(text):
            yield f"proof[{index}]: write — for a dash"
            continue
        if pending is None:
            if not present:
                yield f"proof[{index}]: use nonempty proof or —"
            continue
        waiting = _waiting(text, pending)
        if state == "x" and (waiting or text == "—" or not present):
            yield f"proof[{index}]: [x] needs proof"
        elif state == " " and not waiting:
            yield f"proof[{index}]: [ ] must begin with {pending!r}"
        elif not state and (waiting or not present):
            yield f"proof[{index}]: unmarked work needs proof or —"


def _without_note(text, notes):
    return next(
        (text.removesuffix(note).rstrip() for note in notes if text.endswith(note)),
        text,
    )


def _wording_parts(text):
    text = re.sub(r"\s+", "", text).removesuffix("。")
    separator = note_start = len(text)
    depth = opening = 0
    for index, char in enumerate(text):
        if char == "（":
            if depth == 0:
                opening = index
            depth += 1
        elif char == "）" and depth:
            depth -= 1
            if depth == 0 and index == len(text) - 1:
                note_start = opening
        elif char == "：" and depth == 0 and separator == len(text):
            separator = index
    body = text[:note_start]
    return body[:separator].removesuffix("。"), body[separator:], text[note_start:]


def _same_wording(promise, tick):
    proposed, detail, note = _wording_parts(promise)
    done, actual_detail, actual_note = _wording_parts(tick)
    if (detail, note) != (actual_detail, actual_note):
        return False, False
    forms = completed_forms(proposed)
    if done in forms:
        return True, False
    # がない may be a godan ending or a noun followed by が and ない.
    fallback = not forms or proposed.endswith("がない")
    return fallback and loose_match(proposed, done), fallback


def _check_wording(row, promises, work, ending, notes, review):
    checks = row.get("checks")
    for index, ((place, promise), item) in enumerate(zip(promises, work)):
        mark = TASK.fullmatch(item) if isinstance(item, str) else None
        if not mark or not isinstance(promise, str):
            continue
        tick = words_only(mark[2])
        # A note shared with the promise is part of its wording.
        bare = (
            tick
            if _wording_parts(promise)[2] == _wording_parts(tick)[2]
            else _without_note(tick, notes)
        )
        same, uncertain = _same_wording(promise, bare)
        if not same:
            yield f"proposal[{place}] {promise!r} does not match implementation[{index + 1}] {tick!r}"
        elif uncertain:
            review.append(
                f"proposal[{place}] {promise!r} → implementation[{index + 1}] {tick!r}"
            )
        if ending and isinstance(checks, list) and index < len(checks):
            check = checks[index]
            if check not in (bare + ending, tick + ending):
                yield f"proposal[{place}]: checks[{index + 1}] {check!r} does not match tick {tick!r} + {ending!r}"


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


def check_proofs(case, src, *, report=False):
    """Collect proof faults before build or lint is allowed to proceed."""
    setting = case.get("proof_check")
    enabled = isinstance(setting, dict)
    faults = []
    review = []
    pending = None
    ticks_only = False
    wording, ending, notes = None, None, []
    if "proof_check" in case:
        if not enabled:
            faults.append("proof_check must be an object")
        else:
            pending = setting.get("pending")
            ticks_only = setting.get("ticks_only", False)
            wording, ending = setting.get("wording"), setting.get("check_ending")
            notes = setting.get("tick_notes", [])
            if "wording" in setting and wording != "ja":
                faults.append('proof_check.wording: only "ja" is supported')
            if "check_ending" in setting and not (
                isinstance(ending, str) and ending.strip()
            ):
                faults.append("proof_check.check_ending must be nonempty text")
                ending = None
            if not isinstance(notes, list) or not all(
                isinstance(note, str) and re.fullmatch(r"（[^（）]+）", note)
                for note in notes
            ):
                faults.append("proof_check.tick_notes must be a list of notes in （…）")
                notes = []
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
        try:
            statements = statement_positions(row)
        except ValueError as error:
            faults.append(f"{ref}: {error}")
            statements = set()
        if "sha256" in row and (
            enabled or isinstance(proof, list) or "proof_files" in row
        ):
            faults.append(f"{ref}: set sha256 only under documents")
        if isinstance(proof, dict) and "files" in proof and "sha256" in proof:
            faults.append(f"{ref}: proof: set sha256 only under documents")
        if enabled:
            proposed = _proposal_points(row.get("proposal"))
            if proposed is None:
                faults.append(
                    f"{ref}: proposal cannot be counted: use one list, and mark "
                    "lines without a promise in statements"
                )
            promises = [
                (index, item)
                for index, item in enumerate(proposed or [], 1)
                if index not in statements
            ]
            implementation = []
            for line, work, point in _work_lines(row.get("implementation")):
                if re.match(r"\[[^\[\]]?\]", work) and not _is_tick(work):
                    faults.append(f"{ref}: implementation line {line}: unknown mark")
                if point or _is_tick(work):
                    implementation.append(work)
            needs_proof = (
                proposed is None or bool(promises) or any(map(_is_tick, implementation))
            )
            faults.extend(
                f"{ref}: {fault}"
                for fault in _check_points(
                    row, promises, implementation, proof, pending, needs_proof
                )
            )
            if wording == "ja":
                row_review = []
                faults.extend(
                    f"{ref}: {fault}"
                    for fault in _check_wording(
                        row, promises, implementation, ending, notes, row_review
                    )
                )
                review.extend(f"{ref}: {pair}" for pair in row_review)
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
    if report and review:
        click.echo(f"Read these pairs yourself ({len(review)}):\n" + "\n".join(review))
