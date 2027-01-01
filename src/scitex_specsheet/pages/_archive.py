"""Write handover archives and render the four-column proposal copy."""

import re
import zipfile

import click

from ..storage import english_name
from ._case import PICTURE, implementation_parts, require, say
from ._matching_lists import prepare_lists
from ._table import pictures
from ._wording import check_wording
from .columns import replace_anchor, technical_proposal
from .excerpts import excerpt_parts
from .proofs import _digest, check_proof_file_wording, export_names
from .quotes import CAPABILITY, COLUMNS, check_verbatim, picture_entries, source_label
from .render import WALKTHROUGH, outputs
from .result_links import LINK, local_name, result_files, wording_text
from .results import render_results

REVIEW_FILES = {"notes.jsonl", "row_was.json"}
REVIEW_MEDIA = (".mp4", ".vtt", ".srt", ".zip")


def _proposal_sources(case, src):
    names = {excerpt["document"] for _, _, excerpt in excerpt_parts(case)}
    names.update(name for name, _, _ in picture_entries(case))
    for _, key, _ in (*COLUMNS, CAPABILITY):
        entries = case.get(key) or []
        if not isinstance(entries, list):
            entries = [entries]
        names.update(entry["file"] if isinstance(entry, dict) else entry for entry in entries)
    for row in case["rows"]:
        names.update(row.get(key, "") for key in ("source", "proposal_source"))
    originals = {
        src / name for name in names
        if english_name(name) and (src / name).is_file() and not (src / name).is_symlink()
    }
    sizes = {path.stat().st_size for path in originals}
    digests = {_digest(path) for path in originals}
    return {path.name for path in originals} | {
        path.name for path in src.iterdir()
        if path not in originals and not path.is_symlink() and path.is_file()
        and path.stat().st_size in sizes and _digest(path) in digests
    }


def _omit_proposal_sources(proposal, sources):
    left_out = set()

    def without_link(match):
        name = local_name(match[2])
        if name not in sources:
            return match[0]
        left_out.add(name)
        return match[1]

    def without_picture(line):
        picture = PICTURE.fullmatch(line)
        if not picture or picture[2] not in sources:
            return line
        left_out.add(picture[2])
        return picture[1]

    def without_sources(value):
        if isinstance(value, str):
            return "\n".join(without_picture(line) for line in LINK.sub(without_link, value).split("\n"))
        if isinstance(value, list):
            return [without_sources(item) for item in value]
        if isinstance(value, dict):
            result = {**value}
            if "text" in value:
                result["text"] = without_sources(value["text"])
            if "files" in value:
                result["files"] = without_files(value["files"])
            return result
        return value

    def without_files(files):
        left_out.update(item["file"] for item in files if item["file"] in sources)
        return [item for item in files if item["file"] not in sources]

    for row in proposal["rows"]:
        for key in ("implementation", "proof"):
            if key in row:
                row[key] = without_sources(row[key])
        if "proof_files" in row:
            row["proof_files"] = without_files(row["proof_files"])
    return left_out


def export_proposal(case, src, archive):
    check_verbatim(case, src)
    proposal = render_results(technical_proposal(case, src), src)
    sources = _proposal_sources(case, src)
    left_out = _omit_proposal_sources(proposal, sources)
    normalized, _ = prepare_lists(proposal, proposal["columns"])
    linked = result_files(normalized, src, sharing=True, include_saved=False)
    check_proof_file_wording(normalized, src, include_saved=False)
    built = outputs(proposal, {}, client=True, result_names=linked)
    # The copy must also stay clear of review records in the reader's browser.
    page = built[WALKTHROUGH]
    if case.get("spec_text"):
        label = source_label(case)
        line = say(case.get("lang"), f"出典は{label}です。", f"Source: {label}.")
        page = replace_anchor(
            page,
            b"</header>",
            f'</header>\n<p id="quoted">{line}</p>'.encode(),
        )
    for script in (b"memo", b"marks"):
        anchor = rb'<script src="src/' + script + rb'\.js\?v=[0-9a-f]+"></script>'
        page = replace_anchor(page, re.compile(anchor), b"")
        del built[f"src/{script.decode()}.js"]
    built[WALKTHROUGH] = replace_anchor(
        page,
        b"</head>",
        b"<style>.party,#notebook{display:none!important}</style></head>",
    )
    check_wording(wording_text(built[WALKTHROUGH].decode("utf-8"), linked))
    shown, private = export_names(proposal)
    shown.extend(
        name
        for _, text, _ in implementation_parts(normalized)
        for name in pictures(text)
    )
    shown.extend(linked)
    for name in sorted(set(shown)):
        require(
            name not in sources and name.lower() not in REVIEW_FILES
            and not name.lower().endswith(REVIEW_MEDIA),
            f"{name}: remove the link to export a technical proposal. "
            "Source PDFs, review records, films, subtitles and ZIP files cannot be included.",
        )
    write_archive(archive, src, built, shown, private)
    for name in sorted(left_out):
        click.echo(f"Technical proposal: left out source document {name}", err=True)


def write_archive(archive, src, built, assets, private):
    names = [
        *(name.removeprefix("src/") for name in built if name.startswith("src/")),
        *dict.fromkeys(assets),
    ]
    for name in sorted(private.intersection(names)):
        raise ValueError(
            f"{name}: used elsewhere in the sheet; set documents share: true to export it"
        )
    for name in names:
        require(english_name(name), f"{name}: use an English file name in the ZIP")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as package:
        package.writestr(WALKTHROUGH, built[WALKTHROUGH])
        for name in names:
            if "src/" + name in built:  # without our comments
                package.writestr("src/" + name, built["src/" + name])
            else:
                package.write(src / name, "src/" + name)
