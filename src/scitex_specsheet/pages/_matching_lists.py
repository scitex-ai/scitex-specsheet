"""Prepare aligned rows for the opt-in column layout."""

import re

import click

from ._case import require

BULLET = re.compile(r"(?:[-*][ \t]+|・\s*)(\S.*)")
FIELDS = ("proposal", "implementation", "checks")


def points(source):
    """Recognize a flat bullet list without interpreting paragraphs."""
    if isinstance(source, list):
        return source
    if not isinstance(source, str):
        return None
    lines = source.strip().splitlines()
    matches = [BULLET.fullmatch(line) for line in lines]
    if lines and all(matches):
        return [match[1] for match in matches]
    return None


def prepare_lists(case, columns, *, warn=False):
    """Return legacy-compatible text and the indices of rows to align."""
    if not columns:
        return case, {}
    available = {column["key"] for column in columns}
    aligned, rows = {}, []
    for index, row in enumerate(case["rows"]):
        if not isinstance(row, dict):
            rows.append(row)
            continue
        normalized = dict(row)
        for field in FIELDS[:2]:
            source = row.get(field)
            if not isinstance(source, list):
                continue
            require(
                all(
                    isinstance(item, str)
                    and item.strip()
                    and len(item.splitlines()) == 1
                    for item in source
                ),
                f"{row.get('ref', index)}: {field} must contain a single line of text per item",
            )
            normalized[field] = "\n".join(
                ("- " if field == "implementation" else "") + item for item in source
            )
        rows.append(normalized)
        proposal, implementation, checks = (points(row.get(field)) for field in FIELDS)
        if any(items is None for items in (proposal, implementation, checks)):
            continue
        counts = (len(proposal), len(implementation), len(checks))
        if len(set(counts)) != 1:
            if warn:
                click.echo(
                    f"Warning: {row.get('ref', index)}: "
                    + ", ".join(
                        f"{field} {count}" for field, count in zip(FIELDS, counts)
                    )
                )
        elif proposal and set(FIELDS) <= available:
            aligned[index] = proposal
    return {**case, "rows": rows}, aligned
