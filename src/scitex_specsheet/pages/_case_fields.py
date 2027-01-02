"""Report ignored case fields without printing their values."""

from difflib import get_close_matches

from ._case import require

CASE = frozenset(
    """
    agreed capability_label capability_open capability_text chapters client column_labels
    columns credit_icon date default_rate documents draft every_row film_parts implementation_form
    lang note_tools notes notes_mail notes_scope notes_subject order project proof_check
    proposal_text results rows show_status source_kind spec_pictures spec_text tab title vendor version video
    """.split()
)
SOURCE_KINDS = ("specification", "notice")
ROW = frozenset(
    """
    accept agreed capability capability_link capability_source checks clips excerpts
    group implementation item proof proof_files proposal proposal_source read_exception ref
    remaining result show_quote source spec spec_table statements status
    """.split()
)
CLIP = frozenset(("id", "start", "thumb", "title", "video"))
PROOF = frozenset(("clips", "files", "text"))
FILE = frozenset(("caption", "file", "page", "sha256"))


def required_text(obj, names, where):
    require(isinstance(obj, dict), f"{where} must be a JSON object")
    for name in names.split():
        value = obj.get(name)
        require(
            isinstance(value, str) and value.strip(),
            f"{where}.{name} must be non-empty text",
        )


def row_item(row, where):
    """Validate and return the optional local item number."""
    item = row.get("item")
    if "item" in row:
        require(
            type(item) is int and item >= 1, f"{where}.item must be an integer from 1"
        )
    return item


def _records(value, where):
    if isinstance(value, list):
        for index, item in enumerate(value, 1):
            if isinstance(item, dict):
                yield item, f"{where}[{index}]"


def _unknown(obj, known, where):
    for name in obj:
        if name in known or name.startswith("_"):
            continue
        close = get_close_matches(name, sorted(known), n=1, cutoff=0.72)
        hint = f". Did you mean {close[0]}?" if close else ""
        yield f"{where}.{name}: unknown, ignored{hint}"


def _evidence(owner, place):
    for clip, where in _records(owner.get("clips"), f"{place}.clips"):
        yield from _unknown(clip, CLIP, where)
    for file, where in _records(owner.get("proof_files"), f"{place}.proof_files"):
        yield from _unknown(file, FILE, where)
    proof = owner.get("proof")
    proofs = (
        [(proof, f"{place}.proof")]
        if isinstance(proof, dict)
        else _records(proof, f"{place}.proof")
    )
    for item, where in proofs:
        yield from _unknown(item, PROOF, where)
        for clip, clip_where in _records(item.get("clips"), f"{where}.clips"):
            yield from _unknown(clip, CLIP, clip_where)
        for file, file_where in _records(item.get("files"), f"{where}.files"):
            yield from _unknown(file, FILE, file_where)


def unknown_fields(case):
    yield from _unknown(case, CASE, "case")
    for row, where in _records(case.get("rows"), "case.rows"):
        yield from _unknown(row, ROW, where)
        yield from _evidence(row, where)
        for entry, place in _records(row.get("agreed"), f"{where}.agreed"):
            yield from _evidence(entry, place)
    for entry, where in _records(case.get("agreed"), "case.agreed"):
        yield from _evidence(entry, where)
