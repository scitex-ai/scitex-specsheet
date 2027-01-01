"""Prepare aligned rows for the opt-in column layout."""

import re

import click

from ._case import PICTURE, require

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


def implementation_points(source):
    if isinstance(source, str):
        source = "\n".join(
            line
            for line in source.splitlines()
            if line.strip() and line.strip() != "—" and not PICTURE.fullmatch(line)
        )
    return points(source)


def statement_positions(row):
    """Return declared one-based positions, checking the original proposal list."""
    positions = row.get("statements", [])
    require(
        isinstance(positions, list) and all(type(item) is int for item in positions),
        "statements must be a list of integers",
    )
    if "statements" in row:
        proposal = row.get("proposal")
        require(isinstance(proposal, list), "statements require a proposal list")
        require(
            all(1 <= item <= len(proposal) for item in positions),
            f"statements positions must be within 1 to {len(proposal)}: {positions}",
        )
        require(
            len(set(positions)) == len(positions), "statements has duplicate positions"
        )
    return set(positions)


def report_statements(rows):
    positions = [row["statements"] for row in rows if row.get("statements")]
    if positions:
        count = sum(map(len, positions))
        click.echo(
            f"Statements without a promise: {count} points in {len(positions)} rows"
        )


def prepare_lists(case, columns, *, warn=False):
    """Return legacy-compatible text and the indices of rows to align."""
    if (
        not columns
        and "proof_check" not in case
        and not any(
            isinstance(row, dict)
            and ("statements" in row or isinstance(row.get("proof"), list))
            for row in case["rows"]
        )
    ):
        return case, {}
    available = {column["key"] for column in columns or ()}
    aligned, rows = {}, []
    for index, row in enumerate(case["rows"]):
        if not isinstance(row, dict):
            rows.append(row)
            continue
        normalized = dict(row)
        if row.get("statements") and len(row["statements"]) == len(row["proposal"]):
            normalized.setdefault("implementation", "")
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
        proof = row.get("proof")
        work = implementation_points(row.get("implementation"))
        if row.get("statements"):
            aligned[index] = proposal
            continue
        if (
            {"proposal", "implementation", "proof"} <= available
            and proposal
            and work
            and isinstance(proof, list)
            and len(proposal) == len(work) == len(proof)
        ):
            aligned[index] = proposal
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
