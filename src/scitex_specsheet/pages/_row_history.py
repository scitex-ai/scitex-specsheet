"""Warn about review records a newly built page can no longer show."""

import re
from html import unescape

import click

from ._table import row_keys
from .render import row_now


def warn_missing_rows(page, rows, aliases):
    """Check the row names on the page a build will replace."""
    if not page.is_file():
        return
    old = page.read_text(encoding="utf-8")
    previous = set(
        re.findall(
            r'^<article [^>]*\bdata-row="(spec-[a-f0-9]{12}(?:-\d+)?)"', old, re.MULTILINE
        )
    )
    version = re.search(r'<span class="version">([^<]*)</span>', old)
    version = unescape(version[1]).strip() if version else ""
    current = set(row_keys(rows))
    missing = sorted(
        name
        for name in previous - current
        if row_now({"row": name, "version": version}, aliases) not in current
    )
    if missing:
        click.echo(
            "Warning: former rows without a current name: "
            + ", ".join(missing)
            + ". Their ticks will not show. If a row was renamed, map it in src/row_was.json.",
            err=True,
        )
