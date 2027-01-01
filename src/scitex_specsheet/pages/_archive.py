"""Write handover archives and render the four-column proposal copy."""

import re
import zipfile

from ..storage import english_name
from ._case import implementation_parts, require
from ._matching_lists import prepare_lists
from ._table import pictures
from ._wording import check_wording
from .columns import replace_anchor, technical_proposal
from .proofs import check_proof_file_wording, export_names
from .quotes import check_verbatim
from .render import WALKTHROUGH, outputs
from .result_links import result_files, wording_text
from .results import render_results

REVIEW_FILES = {"notes.jsonl", "row_was.json"}
REVIEW_MEDIA = (".mp4", ".vtt", ".srt", ".zip")


def export_proposal(case, src, archive):
    check_verbatim(case, src)
    proposal = render_results(technical_proposal(case, src), src)
    normalized, _ = prepare_lists(proposal, proposal["columns"])
    linked = result_files(normalized, src, sharing=True, include_saved=False)
    for name in linked:
        require(
            name.lower() not in REVIEW_FILES
            and not name.lower().endswith(REVIEW_MEDIA),
            f"{name}: remove the link to export a technical proposal. "
            "Review records, films, subtitles and ZIP files cannot be included.",
        )
    check_proof_file_wording(normalized, src, include_saved=False)
    built = outputs(proposal, {}, client=True, result_names=linked)
    # The copy must also stay clear of review records in the reader's browser.
    page = built[WALKTHROUGH]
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
    write_archive(archive, src, built, shown, private)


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
