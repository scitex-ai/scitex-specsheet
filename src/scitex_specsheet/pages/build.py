"""Build or check an offline reading sheet. Python 3.10+, ffprobe, and ffmpeg for stills."""

import hashlib
import json
import re
import zipfile

import click

from ..storage import english_name
from . import checkitems
from ._case import (
    AGREEMENT_KINDS,
    AGREEMENT_STATES,
    REFERENCES,
    check_form,
    column_labels,
    implementation_parts,
    japanese,
    read_object,
    require,
)
from ._case_fields import unknown_fields
from ._credit import check_credit_icon
from ._excerpt_html import shared_source_pdfs
from ._matching_lists import prepare_lists, report_statements
from ._media import STILL_OFFSET, check_picture, grab_still, is_jpeg_uri, media_info
from ._records import saved_records
from ._table import LAST_CHECK, TOGETHER, pictures
from ._wording import check_wording
from .columns import capability_file, configured_columns
from .excerpts import prepare_excerpts
from .proofs import check_proof_file_wording, check_proofs, export_names
from .quotes import check_verbatim, picture_entries, quote_report
from .result_links import result_files, wording_text
from .render import WALKTHROUGH, outputs, row_was
from .results import render_results


def fields(obj, names, where):
    require(isinstance(obj, dict), f"{where} must be a JSON object")
    for name in names.split():
        value = obj.get(name)
        require(
            isinstance(value, str) and value.strip(),
            f"{where}.{name} must be non-empty text",
        )


def check_proof(entry, where):
    proof = entry.get("proof", "")
    if not isinstance(proof, str):
        require(isinstance(proof, dict), f"{where}.proof must be text or an object")
        require(
            isinstance(proof.get("text", ""), str), f"{where}.proof.text must be text"
        )
        require(
            isinstance(proof.get("clips", []), list),
            f"{where}.proof.clips must be a list",
        )


def check_agreements(owner, where, standalone=False):
    entries = owner.get("agreed", [])
    require(isinstance(entries, list), f"{where}.agreed must be a list")
    for index, entry in enumerate(entries):
        place = f"{where}.agreed[{index}]"
        fields(entry, "kind state text", place)
        kinds = ("added",) if standalone else tuple(AGREEMENT_KINDS)
        require(entry["kind"] in kinds, f"{place}.kind must be {' or '.join(kinds)}")
        require(
            entry["state"] in AGREEMENT_STATES,
            f"{place}.state must be decided or proposed",
        )
        keys = ("date", "where", "implementation")
        for key in keys:
            require(isinstance(entry.get(key, ""), str), f"{place}.{key} must be text")
        if entry["state"] == "decided":
            fields(entry, "date where", place)
        require(
            isinstance(entry.get("clips", []), list), f"{place}.clips must be a list"
        )
        check_proof(entry, place)


def validate(case, src, *, replace_stills=False, check_ending="", report=False):
    fields(case, "client vendor project title date", "case")
    draft = case.get("draft", False)
    require(type(draft) is bool, "case.draft must be true or false")
    video = case.get("video", "")
    require(isinstance(video, str), "case.video must be text")
    if video:
        fields(case, "video", "case")
    column_labels(case)
    check_credit_icon(case, src)
    columns = configured_columns(case, src)
    capability = any(column["key"] == "capability" for column in columns or ())
    picture_entries(case)
    for key in ("tab", "version", "notes_mail", "notes_subject"):
        require(isinstance(case.get(key, ""), str), f"case.{key} must be text")
    require(
        not case.get("capability_label") or isinstance(case["capability_label"], str),
        "case.capability_label must be text",
    )
    require(
        isinstance(case.get("rows"), list) and case["rows"],
        "case.rows must be a non-empty list of row objects",
    )
    check_proofs(case, src, report=report)
    check_ending = check_ending or (case.get("proof_check") or {}).get("check_ending")
    case, _ = prepare_lists(case, columns)
    notes = case.get("notes", [])
    require(
        isinstance(notes, list) and all(isinstance(n, str) for n in notes),
        "case.notes must be a list of text notes",
    )
    require(
        case.get("order", "spec") in ("spec", "video", "stacked"),
        "order must be 'spec', 'video' or 'stacked'",
    )
    # The speed menu offers 0.25x to 4x in quarter steps.
    rate = case.get("default_rate", 1)
    require(
        type(rate) in (int, float)
        and 0.25 <= rate <= 4
        and float(rate * 4).is_integer(),
        f"default_rate must be 0.25 to 4 in steps of 0.25: {rate!r}",
    )
    # The fourth column is all or nothing: a row without it would read as a gap.
    old = [
        str(row.get("ref", i))
        for i, row in enumerate(case["rows"])
        if isinstance(row, dict) and "remaining" in row
    ]
    require(
        not old,
        f"write checks (a list of 〇〇した) instead of remaining on rows: {', '.join(old)}",
    )
    missing = [
        str(row.get("ref", i))
        for i, row in enumerate(case["rows"])
        if isinstance(row, dict)
        and "checks" not in row
        and not (
            row.get("statements") and len(row["statements"]) == len(row["proposal"])
        )
    ]
    require(
        not missing
        or not any("checks" in row for row in case["rows"] if isinstance(row, dict)),
        f"checks missing on rows: {', '.join(missing)}",
    )
    # Every tick records the version of the page it was made on.
    require(
        type(case.get("every_row", False)) is bool, "every_row must be true or false"
    )
    require(
        str(case.get("version") or "").strip()
        or not case.get("every_row")
        and not any(row.get("checks") for row in case["rows"] if isinstance(row, dict)),
        "version: needed when rows carry checks, so that each tick says which version it was made on",
    )
    lengths = {}

    def check_video(name):
        require(
            isinstance(name, str) and re.fullmatch(r"[\w-][\w.-]*\.mp4", name),
            f"{name!r}: name a local MP4 without spaces in case.json, for example demo.mp4",
        )
        if name not in lengths:
            path = src / name
            require(
                path.is_file() and not path.is_symlink(),
                f"{path}: provide a real MP4 file or correct the video name in case.json",
            )
            lengths[name] = media_info(path)

    if video:
        check_video(video)
    check_agreements(case, "case", standalone=True)
    ids = set()
    for i, row in enumerate(case["rows"]):
        fields(row, "group ref source spec status", f"row {i}")
        if draft or row.get("statements"):
            require(
                isinstance(row.get("implementation"), str),
                f"row {i}.implementation must be text",
            )
        else:
            fields(row, "implementation", f"row {i}")
        # The page holds the whole specification, also what our papers do not
        # answer: then proposal and proposal_source are both "", and the page shows a dash.
        unanswered = row.get("proposal") == "" and row.get("proposal_source") == ""
        if not unanswered:
            fields(row, "proposal_source", f"row {i}")
        # No proposal of ours exists (a commissioned job): the case names no proposal_text, quotes.py
        # then refuses any text here, and the page shows a dash.
        if not unanswered and ("proposal_text" in case or row.get("proposal") != ""):
            fields(row, "proposal", f"row {i}")
        if capability and "capability_link" in row:
            capability_file(row, src, case.get("documents"))
        if row.get("capability"):
            fields(row, "capability capability_source", f"row {i}")
        require(
            isinstance(row.get("clips", [] if not video else None), list),
            f"row {i}.clips must be a list",
        )
        checks = row.get("checks", [])
        done = (
            r"\S(.*\S)?[ただ]" if japanese(case) and not check_ending else r"\S(.*\S)?"
        )
        require(
            isinstance(checks, list)
            and all(isinstance(c, str) and re.fullmatch(done, c) for c in checks),
            f"row {i}.checks: a list of short items worded as done (「〇〇した」 in Japanese): {checks!r}",
        )
        require(
            len(set(checks)) == len(checks)
            and LAST_CHECK not in checks
            and TOGETHER not in checks,
            f"row {i}.checks: no repeated item, and 「{LAST_CHECK}」 and 「{TOGETHER}」 are added for you",
        )
        # Approval is given by voice in the meeting; the page never shows a control
        # for it, so a case must not ask for one.
        require(
            row.get("accept", False) is False,
            f"row {i}.accept: approval controls were removed",
        )
        check_agreements(row, f"row {i}")
        if not isinstance(row.get("proof"), list):
            check_proof(row, f"row {i}")
    for where, text, clips in implementation_parts(case):
        check_pictures(text, src, where)
        for clip in clips:
            require(video, f"{where}.clips: set the main video before adding clips")
            fields(clip, "id title", f"{where}.clip")
            key = clip["id"]
            require(
                re.fullmatch(r"[a-zA-Z0-9_-]+", key) and key not in ids,
                f"clip id: {key}",
            )
            ids.add(key)
            if not replace_stills and "thumb" in clip:
                require(
                    is_jpeg_uri(clip["thumb"]),
                    f"clip thumb must be a data:image/jpeg URI: {key}",
                )
            name = clip.get("video", video)
            check_video(name)
            t = clip.get("start")
            require(
                type(t) in (int, float) and 0 <= t < lengths[name][0],
                f"clip {key}: set start to a time in seconds within {name}",
            )
    require(ids or not video, "at least one clip is required")
    # Switched on by each case once its texts are in the form.
    require(
        case.get("implementation_form") in (None, "state"),
        'implementation_form must be "state"',
    )
    if case.get("implementation_form"):
        check_form(case["rows"])
    if "chapters" in case:
        require(video, "case.chapters: set the main video first")
        chapters = case["chapters"]
        require(isinstance(chapters, list) and chapters, "chapters")
        previous = -1
        for i, chapter in enumerate(chapters):
            fields(chapter, "title", f"chapter {i}")
            t = chapter.get("start")
            require(
                type(t) in (int, float)
                and previous < t < lengths[video][0]
                and (i > 0 or t == 0),
                f"chapter time: {i}",
            )
            previous = t
        starts = {item["start"] for item in chapters}
        for _, _, clips in implementation_parts(case):
            for clip in clips:
                if clip.get("video", video) == video:
                    require(
                        clip["start"] in starts, f"chapter missing for {clip['id']}"
                    )
    return {name: values[1] for name, values in lengths.items()}


def check_pictures(text, src, where):
    """Every ![…](…) must be a picture in src/; a web address or a missing file stops the build."""
    require(
        len(re.findall(r"!\[[^\]\n]*\]\(", text)) == len(pictures(text)),
        f"{where}: a picture stands on its own line as ![説明](src/name.png), png, jpg or svg",
    )
    for name in pictures(text):
        path = src / name
        require(
            path.is_file() and not path.is_symlink(),
            f"{where}: missing or linked picture: src/{name}",
        )
        try:
            check_picture(path, name)
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error


def media_manifest(src, names):
    """Record each referenced MP4 once, including supplements, without loading it all."""
    digests = {}
    for name in sorted(names):
        digest = hashlib.sha256()
        with (src / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digests[name] = digest.hexdigest()
    return (json.dumps(digests, ensure_ascii=False, indent=2) + "\n").encode()


def run(folder, build=False, *, strict_fields=False, warn_links=True):
    """Build or check a page."""
    src = folder / "src"
    require(
        not src.is_symlink() and not (src / "case.json").is_symlink(), "linked source"
    )
    case = read_object(src / "case.json")
    diagnostics = list(unknown_fields(case))
    if strict_fields:
        require(not diagnostics, "\n".join(diagnostics))
    for diagnostic in diagnostics:
        click.echo(f"Warning: {diagnostic}", err=True)
    ending = checkitems.ending_for(folder)
    rates = validate(case, src, check_ending=ending, report=build)
    linked = result_files(case, src, strict=not build, warn=warn_links)
    case = render_results(case, src)
    excerpts, references, cutouts = prepare_excerpts(
        case,
        src,
        on_new_source=(lambda name: click.echo(f"New source document: {name}"))
        if build
        else None,
    )
    files = {"src/media.sha256.json": media_manifest(src, rates)}
    if references:
        files[f"src/{REFERENCES}"] = (json.dumps(references, indent=2) + "\n").encode()
    if build and references:
        click.echo("PDF cut-outs: " + (", ".join(sorted(cutouts)) or "none"))
    files.update(
        outputs(
            case,
            rates,
            saved_records(src),
            row_was(src, case["rows"]),
            src=src,
            check_ending=ending,
            excerpts=excerpts,
            warn_lists=build,
            result_names=linked,
        )
    )
    for name in files:
        require(not (folder / name).is_symlink(), f"linked output: {name}")
    for name, data in files.items():
        path = folder / name
        if build:
            path.write_bytes(data)
        if name == "src/media.sha256.json":
            require(
                path.is_file(),
                f"{path}: check the recordings and run scitex-specsheet page build FOLDER again.",
            )
            require(
                path.read_bytes() == data,
                "recording changed since build: check main and supplemental videos",
            )
        else:
            actual = path.read_bytes() if path.is_file() else None
            if name == WALKTHROUGH and actual is not None:
                # Saved attachments can disappear without changing the sheet.
                index = rb'<script type="application/json" id="resultLinkFiles">[^<]*</script>'
                actual, data = re.sub(index, b"", actual), re.sub(index, b"", data)
            require(
                actual == data,
                f"{path}: missing or stale. Run scitex-specsheet page build FOLDER again.",
            )
    report_statements(case["rows"])
    if build and case.get("spec_text"):
        click.echo(quote_report(case, src)[1])
    return len(case["rows"])


def stills(folder):
    """Write clip["thumb"] for every clip into src/case.json and return the clip count."""
    src = folder / "src"
    path = src / "case.json"
    require(not src.is_symlink() and not path.is_symlink(), "linked source")
    case = read_object(path)
    validate(case, src, replace_stills=True, check_ending=checkitems.ending_for(folder))
    result_files(case, src, warn=True)
    clips = [clip for _, _, clips in implementation_parts(case) for clip in clips]
    lengths = {}
    for clip in clips:
        name = clip.get("video", case["video"])
        if name not in lengths:
            lengths[name] = media_info(src / name)[0]
        # Stay inside the clip and the video: a short last clip must not fail.
        later = [
            c["start"]
            for c in clips
            if c.get("video", case["video"]) == name and c["start"] > clip["start"]
        ]
        end = min(later + [lengths[name]])
        seconds = max(clip["start"], min(clip["start"] + STILL_OFFSET, end - 0.1))
        clip["thumb"] = grab_still(src / name, seconds)
    path.write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(clips)


def lint(folder, internal=False):
    """Check without writing; a client-facing page also fails on internal wording."""
    ending = checkitems.ending_for(folder)
    if ending and (folder / WALKTHROUGH).is_file():
        src = folder / "src"
        case = read_object(src / "case.json")
        if isinstance(case.get("rows"), list):
            check_proofs(case, src)
        checkitems.check(folder / WALKTHROUGH, ending)
    count = run(folder, strict_fields=True)
    if not internal:
        src = folder / "src"
        case = read_object(src / "case.json")
        html = (folder / WALKTHROUGH).read_text(encoding="utf-8")
        check_wording(wording_text(html, result_files(case, src)))
        check_proof_file_wording(case, src)
        check_verbatim(case, src)
    return count


def export(folder, archive, attachments=()):
    """Package a linted viewer locally without drafts, generator inputs or the element selector."""
    src = folder / "src"
    attachments = tuple(attachments)
    for index, name in enumerate(attachments):
        require(
            english_name(name)
            and name.endswith((".srt", ".vtt"))
            and name not in attachments[:index],
            f"{name!r}: use a unique subtitle filename such as captions.vtt with --include",
        )
        require(
            (src / name).is_file() and not (src / name).is_symlink(),
            f"{src / name}: put a real subtitle file in src/ or omit this --include",
        )
    case = read_object(src / "case.json")
    require(
        case.get("draft") is not True,
        "Finish the draft answers and video, set draft to false in case.json, and rebuild before exporting.",
    )
    count = run(folder, warn_links=False)
    ending = checkitems.ending_for(folder)
    rates = validate(case, src, check_ending=ending)
    linked = result_files(case, src, sharing=True, warn=True)
    rendered = render_results(case, src)
    excerpts, _, _ = prepare_excerpts(rendered, src)
    built = outputs(
        rendered,
        rates,
        saved_records(src),
        was=row_was(src, case["rows"]),
        client=True,
        src=src,
        check_ending=ending,
        excerpts=excerpts,
        result_names=linked,
    )
    html = built[WALKTHROUGH]
    check_wording(wording_text(html.decode("utf-8"), linked))
    check_proof_file_wording(case, src)
    check_verbatim(case, src)
    media = read_object(src / "media.sha256.json")
    case, _ = prepare_lists(case, configured_columns(case, src))
    shown = [
        name for _, text, _ in implementation_parts(case) for name in pictures(text)
    ]
    shown += [
        n
        for c in saved_records(src)
        if c["kind"] == "text"
        for n in pictures(c["text"])
        if (src / n).is_file() and not (src / n).is_symlink()
    ]
    if any(
        column["key"] == "capability" for column in configured_columns(case, src) or ()
    ):
        shown.extend(
            capability_file(row, src, case.get("documents"))
            for row in case["rows"]
            if "capability_link" in row
        )
    proof_shown, proof_private = export_names(case)
    shown.extend(shared_source_pdfs(excerpts, case.get("documents")))
    shown.extend(linked)
    if "credit_icon" in case:
        shown.append(case["credit_icon"])
    names = [
        *(name.removeprefix("src/") for name in built if name.startswith("src/")),
        *media,
        *dict.fromkeys([*shown, *proof_shown]),
        *attachments,
    ]
    for name in sorted(proof_private.intersection(names)):
        raise ValueError(
            f"{name}: used elsewhere in the sheet; set documents share: true to export it"
        )
    for name in names:
        require(english_name(name), f"{name}: use an English file name in the ZIP")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as package:
        package.writestr(WALKTHROUGH, html)
        for name in names:
            if "src/" + name in built:  # without our comments
                package.writestr("src/" + name, built["src/" + name])
            else:
                package.write(src / name, "src/" + name)
    return count
