"""Read the shared review records used by local and exported pages."""

from ._case import read_object, require


def latest_text_edits(records):
    """Select the same edit per row as the reader, in timestamp order."""
    edits = (
        record
        for record in records
        if record.get("kind") == "text" and isinstance(record.get("row"), str)
    )
    return {
        record["row"]: record
        for record in sorted(edits, key=lambda record: str(record.get("date", "")))
    }.values()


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
        all(
            isinstance(c.get("kind"), str) and c["kind"] in keys for c in data["checks"]
        ),
        "records.json: use the original shared records export; a check has an unknown kind",
    )
    return [{k: c[k] for k in keys[c["kind"]] if k in c} for c in data["checks"]]
