"""Start a verified draft from the text of an original PDF."""

import json
import re
import shutil
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path
from statistics import median

from .._pdf import load_pymupdf
from .. import source, storage, verify
from . import build
from ._case import require, say
from ._case_fields import SOURCE_KINDS
from .columns import form_columns

NUMBERED = re.compile(
    r"^(?:\d+(?:\.\d+)+\s+\S|\d+[.)．、][ \t]*\S|第\s*[一二三四五六七八九十百\d]+\s*[章節条項])"
)
MEASUREMENT = re.compile(
    r"^\d+[.,]\d+\s*(?:%|°[CF]|(?:s|ms|µs|μs|sec|seconds?|min|kg|g|mg|mm|cm|m|"
    r"km|mL|L|V|mV|A|mA|W|kW|Pa|kPa|Hz|kHz|MHz|dB|N)(?=\s|$|[/,;)]))"
)
PLAIN_HEADING = re.compile(r"^(\d+)\s+(.+)")
BULLET = re.compile(r"^(?:[•●▪◆□○■・◦①-⑳]|[-*]\s|[（(]\s*\d+\s*[)）]|[A-Za-z]\s*[)）])")
END = re.compile(r"[。.!?！？][”’」』\"']*$")


def _latin_or_number(character):
    return character.isdecimal() or (
        character.isalpha() and "LATIN" in unicodedata.name(character, "")
    )


def _flow(lines, heading=False):
    text = lines[0]
    for index, (previous, following) in enumerate(zip(lines, lines[1:])):
        if (
            (index == 0 and (heading or len(previous) <= 25))
            or END.search(previous)
            or BULLET.match(following)
        ):
            separator = "\n"
        elif (
            (word := previous.rstrip("%)]}:;,"))
            and _latin_or_number(word[-1])
            and _latin_or_number(following[0])
        ):
            separator = " "
        else:
            separator = ""
        text += separator + following
    return text


def _in_table(box, lines, tables):
    center = (box[1] + box[3]) / 2
    left = (box[0] + box[2]) / 2
    if any(x0 <= left <= x1 and y0 <= center <= y1 for x0, y0, x1, y1 in tables):
        return True
    return any(
        other != box
        and (other[2] <= box[0] or other[0] >= box[2])
        and abs((other[1] + other[3]) / 2 - center) <= 2
        for other, _, _, _ in lines
    )


def _headings(document):
    signatures = set()
    plain = []
    for page_number, page in enumerate(document, 1):
        lines = list(source.page_lines(page))
        if not lines:
            continue
        typical = median([size for _, _, size, _ in lines])
        tables = (
            [table.bbox for table in page.find_tables().tables]
            if page.get_drawings()
            else []
        )
        for box, text, size, _ in lines:
            label = text.strip()
            if MEASUREMENT.match(label) or _in_table(box, lines, tables):
                continue
            signature = (page_number, verify.squeeze(label))
            if NUMBERED.match(label) or (len(label) <= 100 and size >= typical + 2):
                signatures.add(signature)
                continue
            match = PLAIN_HEADING.fullmatch(label)
            if match and len(verify.squeeze(label)) <= 25 and not END.search(label):
                plain.append((int(match[1]), signature))
    expected = 1
    for number, signature in plain:
        if number == expected:
            signatures.add(signature)
            expected += 1
    return signatures


def _rows(original, source_kind):
    pymupdf = load_pymupdf()

    readings, unread = verify.original([original])
    picture_kinds = {"picture", "no text"}
    blocked = {finding["kind"] for finding in unread} - picture_kinds
    if blocked:
        kinds = ", ".join(sorted(blocked))
        raise ValueError(
            f"{original.name}: cannot verify the complete PDF text ({kinds}). Use a readable text PDF."
        )
    reading = readings["content order"]
    raw = [
        line.strip()
        for line in source.running_text(original, raw=True).splitlines()
        if verify.squeeze(line)
    ]
    require(
        reading.text == verify.squeeze("".join(raw)),
        f"{original.name}: the original readers disagree about the text",
    )
    with pymupdf.open(original) as document:
        headings = _headings(document)
    located = []
    offset = 0
    for line in raw:
        normalized = verify.squeeze(line)
        page = int(reading.place(offset).rsplit(" p.", 1)[1].split()[0])
        offset += len(normalized)
        located.append((page, line, (page, normalized) in headings))
    found = any(starts for _, _, starts in located)
    sections = []
    for page, line, starts in located:
        if starts or not sections or (not found and page != sections[-1][0]):
            sections.append((page, starts, []))
        sections[-1][2].append(line)
    require(sections, f"{original.name}: no readable specification text")
    lang = "ja" if re.search(r"[\u3040-\u30ff]", reading.text) else "en"
    label = {
        "specification": say(lang, "仕様書", "Specification"),
        "notice": say(lang, "公告", "Public notice"),
        "": say(lang, "原本", "Source document"),
    }[source_kind]
    rows = [
        {
            "group": say(lang, f"{page}ページ", f"Page {page}"),
            "ref": lines[0][:25],
            "source": f"{label} p.{page}",
            "spec": _flow(lines, heading),
            "proposal_source": "",
            "proposal": "",
            "status": "unanswered",
            "implementation": "",
            "clips": [],
        }
        for page, heading, lines in sections
    ]
    pending = sorted({finding["page"] for finding in unread})
    return rows, found, lang, pending


def create(folder, original, *, form=None, source_kind=""):
    """Render and verify the draft before storing it in a fresh sheet directory."""
    folder = Path(folder).resolve()
    original = Path(original).resolve()
    require(original.suffix.lower() == ".pdf", "Choose the original PDF file.")
    kept = folder / storage.PROJECT_DIR
    require(
        kept.resolve() == kept, f"{kept}: use real directories for .scitex/specsheet"
    )
    for path in (folder / "case.json", folder / "src/case.json", kept / "case.json"):
        require(
            not (path.exists() or path.is_symlink()),
            f"{path}: already exists. Choose a fresh folder.",
        )
    require(
        not kept.exists() or kept.is_dir() and not any(kept.iterdir()),
        f"{kept}: already contains files. Choose a fresh folder.",
    )
    require(
        source_kind in ("", *SOURCE_KINDS), "Source kind must be specification or notice."
    )
    rows, headings, lang, pending = _rows(original, source_kind)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    case = {
        "draft": True,
        "lang": lang,
        "client": say(lang, "発注側", "Requester"),
        "vendor": say(lang, "実装側", "Implementation"),
        "project": say(lang, "初回の仕様確認", "Specification review"),
        "title": say(lang, "読み合わせ資料", "Reading sheet"),
        "date": stamp,
        "version": f"version v0.1 {stamp}",
        "video": "",
        "columns": form_columns(lang, form),
        "spec_text": {"file": "original.pdf", "raw": True},
        **({"source_kind": source_kind} if source_kind else {}),
        "rows": rows,
    }
    kept.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=kept.parent, prefix=".new-sheet-") as staging:
        draft = Path(staging) / "sheet"
        page = draft / "page"
        src = page / "src"
        src.mkdir(parents=True)
        case_file = draft / "case.json"
        case_file.write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        shutil.copyfile(original, draft / "original.pdf")
        for name in ("case.json", "original.pdf"):
            shutil.copyfile(draft / name, src / name)
        build.run(page, True)
        result = verify.validate(
            "sheet", page / "index.html", [draft / "original.pdf"], keep=False
        )
        require(
            all(
                finding["kind"] in {"picture", "no text"}
                and finding.get("page") in pending
                for finding in result["findings"]
            ),
            "The generated sheet did not match the original. No case was installed.",
        )
        # A nonempty destination cannot be replaced by a directory rename.
        draft.rename(kept)
    return kept / "page", len(rows), headings, pending
