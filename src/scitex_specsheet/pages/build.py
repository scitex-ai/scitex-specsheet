"""Build or check an offline reading sheet. Python 3.10+, ffprobe, and ffmpeg for stills."""

import base64
import hashlib
import json
import math
import re
import subprocess
import zipfile
from fractions import Fraction

from ..storage import english_name
from . import checkitems
from ._case import (
    AGREEMENT_KINDS, AGREEMENT_STATES, check_form, column_labels,
    implementation_parts, japanese, read_object, require,
)
from ._table import LAST_CHECK, TOGETHER, pictures
from .quotes import check_verbatim, picture_entries
from .render import WALKTHROUGH, outputs, row_was
from .results import render_results


def fields(obj, names, where):
    require(isinstance(obj, dict), f"{where} must be a JSON object")
    for name in names.split():
        value = obj.get(name)
        require(isinstance(value, str) and value.strip(), f"{where}.{name} must be non-empty text")


def media_info(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_type,duration,avg_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    streams = json.loads(result.stdout)["streams"]
    advice = "Use a playable MP4 with a video stream, duration, and frame rate."
    require(streams and streams[0]["codec_type"] == "video", f"{path}: no video. {advice}")
    try:
        seconds = float(streams[0].get("duration") or 0)
        rate = float(Fraction(streams[0].get("avg_frame_rate") or 0))
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"{path}: invalid video metadata. {advice}") from error
    require(math.isfinite(seconds) and seconds > 0, f"{path}: invalid duration. {advice}")
    require(rate > 0, f"{path}: invalid frame rate. {advice}")
    return seconds, rate


JPEG_URI = "data:image/jpeg;base64,"


def is_jpeg_uri(value):
    if not (isinstance(value, str) and value.startswith(JPEG_URI)):
        return False
    try:
        return (
            base64.b64decode(value[len(JPEG_URI) :], validate=True)[:2] == b"\xff\xd8"
        )
    except ValueError:
        return False


# Wording that must not reach the client: internal labels, and our own test
# results presented as tallies.
INTERNAL_MARKERS = (
    "社内確認用",
    "社内試作版",
    "共有不可",
    "社内限定",
    "社内試験",
    "当社試験",
)
OWN_TALLY = re.compile(
    r"\d+\s*件(?:すべて|全て|とも|中\s*\d+\s*件)?\s*(?:が|を)?\s*(?:合格|成功|通過|パス)"
)


def check_wording(text):
    found = [m for m in INTERNAL_MARKERS if m in text] + OWN_TALLY.findall(text)
    require(
        not found,
        f"review internal wording: {', '.join(found)} "
        "(a count the client gave is fine: quote it as theirs, or rephrase; "
        "--internal only for a working copy)",
    )


def check_proof(entry, where):
    proof = entry.get("proof", "")
    if not isinstance(proof, str):
        require(isinstance(proof, dict), f"{where}.proof must be text or an object")
        require(isinstance(proof.get("text", ""), str), f"{where}.proof.text must be text")
        require(isinstance(proof.get("clips", []), list), f"{where}.proof.clips must be a list")


def check_agreements(owner, where, standalone=False):
    entries = owner.get("agreed", [])
    require(isinstance(entries, list), f"{where}.agreed must be a list")
    for index, entry in enumerate(entries):
        place = f"{where}.agreed[{index}]"
        fields(entry, "kind state text", place)
        kinds = ("added",) if standalone else tuple(AGREEMENT_KINDS)
        require(entry["kind"] in kinds, f"{place}.kind must be {' or '.join(kinds)}")
        require(entry["state"] in AGREEMENT_STATES, f"{place}.state must be decided or proposed")
        keys = ("date", "where", "implementation")
        for key in keys:
            require(isinstance(entry.get(key, ""), str), f"{place}.{key} must be text")
        if entry["state"] == "decided":
            fields(entry, "date where", place)
        require(isinstance(entry.get("clips", []), list), f"{place}.clips must be a list")
        check_proof(entry, place)


def validate(case, src, *, replace_stills=False, check_ending=""):
    fields(case, "client vendor project title date", "case")
    draft = case.get("draft", False)
    require(type(draft) is bool, "case.draft must be true or false")
    if not draft or case.get("video") != "":
        fields(case, "video", "case")
    column_labels(case)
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
    notes = case.get("notes", [])
    require(isinstance(notes, list) and all(isinstance(n, str) for n in notes), "case.notes must be a list of text notes")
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
        if isinstance(row, dict) and "checks" not in row
    ]
    require(
        len(missing) in (0, len(case["rows"])),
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

    if case["video"]:
        check_video(case["video"])
    check_agreements(case, "case", standalone=True)
    ids = set()
    for i, row in enumerate(case["rows"]):
        fields(row, "group ref source spec status", f"row {i}")
        if draft:
            require(isinstance(row.get("implementation"), str), f"row {i}.implementation must be text")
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
        if row.get("capability"):
            fields(row, "capability capability_source", f"row {i}")
        require(isinstance(row.get("clips"), list), f"row {i}.clips must be a list")
        checks = row.get("checks", [])
        done = r"\S(.*\S)?[ただ]" if japanese(case) and not check_ending else r"\S(.*\S)?"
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
        check_proof(row, f"row {i}")
    for where, text, clips in implementation_parts(case):
        check_pictures(text, src, where)
        for clip in clips:
            require(case["video"], f"{where}.clips: set the main video before adding clips")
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
            name = clip.get("video", case["video"])
            check_video(name)
            t = clip.get("start")
            require(
                type(t) in (int, float) and 0 <= t < lengths[name][0],
                f"clip {key}: set start to a time in seconds within {name}",
            )
    require(ids or draft and not case["video"], "at least one clip is required")
    # Switched on by each case once its texts are in the form.
    require(
        case.get("implementation_form") in (None, "state"),
        'implementation_form must be "state"',
    )
    if case.get("implementation_form"):
        check_form(case["rows"])
    if "chapters" in case:
        require(case["video"], "case.chapters: set the main video first")
        chapters = case["chapters"]
        require(isinstance(chapters, list) and chapters, "chapters")
        previous = -1
        for i, chapter in enumerate(chapters):
            fields(chapter, "title", f"chapter {i}")
            t = chapter.get("start")
            require(
                type(t) in (int, float)
                and previous < t < lengths[case["video"]][0]
                and (i > 0 or t == 0),
                f"chapter time: {i}",
            )
            previous = t
        starts = {item["start"] for item in chapters}
        for _, _, clips in implementation_parts(case):
            for clip in clips:
                if clip.get("video", case["video"]) == case["video"]:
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
        data = path.read_bytes()
        kind = name.rsplit(".", 1)[1]
        fine = (
            data[:8] == b"\x89PNG\r\n\x1a\n"
            if kind == "png"
            else data[:2] == b"\xff\xd8"
            if kind != "svg"
            else b"<svg" in data[:2000] and b"<script" not in data.lower()
        )
        require(fine, f"{where}: src/{name} is not a plain {kind} picture")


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


def saved_records(src):
    """Ticks and changed items saved with 共有用に保存 and kept in version control as src/records.json:
    every reader of the next build sees them. The notes in that
    file are left out on purpose: they can be internal, and the page goes to the client."""
    path = src / "records.json"
    if not path.exists():
        return []
    require(not path.is_symlink(), "linked records.json")
    data = read_object(path)
    require(
        isinstance(data, dict)
        and data.get("format") == "specsheet-notes/v2"
        and isinstance(data.get("checks"), list)
        and all(isinstance(c, dict) for c in data["checks"]),
        "records.json: use the file made by 共有用に保存",
    )
    keys = {
        "confirm": (
            "kind",
            "row",
            "item",
            "party",
            "on",
            "list",
            "section",
            "date",
            "version",
        ),
        "item": ("kind", "row", "op", "text", "from", "party", "date", "version"),
        "text": ("kind", "row", "text", "from", "party", "date", "version"),
    }
    require(
        all(isinstance(c.get("kind"), str) and c["kind"] in keys for c in data["checks"]),
        "records.json: use the original shared records export; a check has an unknown kind",
    )
    return [{k: c[k] for k in keys[c["kind"]] if k in c} for c in data["checks"]]


def run(folder, build=False):
    """Build or check a page."""
    src = folder / "src"
    require(
        not src.is_symlink() and not (src / "case.json").is_symlink(), "linked source"
    )
    case = read_object(src / "case.json")
    ending = checkitems.ending_for(folder)
    rates = validate(case, src, check_ending=ending)
    case = render_results(case, src)
    files = {"src/media.sha256.json": media_manifest(src, rates)}
    files.update(
        outputs(case, rates, saved_records(src), row_was(src, case["rows"]), src=src, check_ending=ending)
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
            require(
                path.is_file() and path.read_bytes() == data,
                f"{path}: missing or stale. Run scitex-specsheet page build FOLDER again.",
            )
    return len(case["rows"])


# A print-only still per clip, taken this far into the clip.
STILL_OFFSET = 1.5
STILL_WIDTH = 480


def grab_still(video, seconds):
    """One JPEG frame as a data URI, scaled to STILL_WIDTH px wide."""
    jpg = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-ss",
            str(seconds),
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            f"scale={STILL_WIDTH}:-2",
            "-q:v",
            "5",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout
    require(jpg[:2] == b"\xff\xd8", f"no frame at {seconds} s: {video}")
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode()


def stills(folder):
    """Write clip["thumb"] for every clip into src/case.json and return the clip count."""
    src = folder / "src"
    path = src / "case.json"
    require(not src.is_symlink() and not path.is_symlink(), "linked source")
    case = read_object(path)
    validate(case, src, replace_stills=True, check_ending=checkitems.ending_for(folder))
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
        checkitems.check(folder / WALKTHROUGH, ending)
    count = run(folder)
    if not internal:
        check_wording((folder / WALKTHROUGH).read_text(encoding="utf-8"))
        # The 仕様 column must be the client's specification verbatim.
        check_verbatim(
            read_object(folder / "src/case.json"),
            folder / "src",
        )
    return count


def export(folder, archive, attachments=()):
    """Package a linted viewer locally without drafts, generator inputs or the element selector."""
    src = folder / "src"
    attachments = tuple(attachments)
    for index, name in enumerate(attachments):
        require(
            english_name(name) and name.endswith((".srt", ".vtt")) and name not in attachments[:index],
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
    count = run(folder)
    ending = checkitems.ending_for(folder)
    rates = validate(case, src, check_ending=ending)
    built = outputs(
        render_results(case, src),
        rates,
        saved_records(src),
        was=row_was(src, case["rows"]),
        client=True,
        src=src,
        check_ending=ending,
    )
    html = built[WALKTHROUGH]
    check_wording(html.decode("utf-8"))
    check_verbatim(read_object(src / "case.json"), src)
    media = read_object(src / "media.sha256.json")
    shown = [name for _, text, _ in implementation_parts(case) for name in pictures(text)]
    shown += [
        n
        for c in saved_records(src)
        if c["kind"] == "text"
        for n in pictures(c["text"])
        if (src / n).is_file() and not (src / n).is_symlink()
    ]
    names = [
        *(name.removeprefix("src/") for name in built if name.startswith("src/")),
        *media,
        *dict.fromkeys(shown),
        *attachments,
    ]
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
