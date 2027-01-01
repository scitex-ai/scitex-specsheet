"""Sheet verification and library commands."""

import subprocess
import sys
from pathlib import Path

import click

from .. import verify_quotes, verify_sheet
from ..pages._case_fields import SOURCE_KINDS
from ..verify import saved_status, show
from .common import (
    FILE,
    _alias,
    _json,
    _json_option,
    _missing_file,
    _missing_module,
    _mutation_options,
)
from .reports import sheet_check_all, sheet_table


@click.group()
def sheet():
    """Work with a finished sheet (HTML or PDF)."""


@sheet.command("validate", epilog="\b\nExample:\n  $ scitex-specsheet sheet validate draft-sheet/.scitex/specsheet/page/index.html spec.pdf")
@click.argument("ours", type=FILE)
@click.argument("originals", type=FILE, nargs=-1, required=True)
@click.option("--quotes-only", is_flag=True, help="Check the quotes, not completeness.")
@click.option(
    "--from",
    "start",
    default="",
    help="Start at text that occurs exactly once in the originals.",
)
def sheet_verify(ours, originals, quotes_only, start):
    """Compare a sheet (HTML or PDF) with originals (PDF or Markdown).

    Full verification requires a column title such as Specification and a
    printed version, for example: version v1.0 2030-01-01 09:00.

    PDF originals require Poppler (pdftotext and pdfimages).
    """
    try:
        record = (verify_quotes if quotes_only else verify_sheet)(
            ours, originals, start
        )
    except FileNotFoundError as error:
        detail = _missing_file(error, "verification")
        raise click.ClickException(f"FAIL: not examined: {detail}")
    except (
        ValueError,
        KeyError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as error:
        raise click.ClickException(f"FAIL: not examined: {error}")
    for item in record["findings"]:
        click.echo(show(item))
    click.echo(f"{record['result']}: {ours.name}, {len(record['findings'])} findings")
    sys.exit(record["result"] != "PASS")


@sheet.command("status", epilog="\b\nExample:\n  $ scitex-specsheet sheet status draft-sheet/.scitex/specsheet/page/index.html")
@click.argument("ours", type=FILE)
@_json_option
def sheet_status(ours, as_json):
    """Say whether OURS, as it is now, has a valid pass."""
    try:
        reason, record = saved_status(ours)
    except OSError as error:
        raise click.ClickException(
            f"{error}. Check that the sheet and its saved verification files are readable."
        )
    if as_json:
        _json({"valid": reason is None, "reason": reason, "record": record})
        sys.exit(bool(reason))
    click.echo(reason or "PASS")
    if reason:
        click.echo("Run scitex-specsheet sheet validate SHEET ORIGINAL... to check again.", err=True)
        sys.exit(1)
    if record.get("mode") == "quotes":
        click.echo("This pass covers only the quoted text.", err=True)
    if start := record.get("starts_at"):
        click.echo(f"Verification started at {start!r}.", err=True)


sheet.add_command(sheet_check_all)
sheet.add_command(sheet_table)


@sheet.command("create", epilog="\b\nExample:\n  $ scitex-specsheet sheet create draft-sheet spec.pdf")
@click.argument("folder", type=click.Path(file_okay=False, path_type=Path))
@click.argument("original", type=FILE)
@click.option(
    "--form",
    type=click.Choice(["technical-proposal"]),
    help="Use the four-column technical proposal form.",
)
@click.option(
    "--source-kind",
    type=click.Choice(SOURCE_KINDS),
    help="Describe the original PDF as a specification or a public notice.",
)
@_mutation_options
def sheet_new(folder, original, dry_run=False, form=None, source_kind=None):
    """Start a verified sheet with unanswered rows from ORIGINAL.pdf."""
    if dry_run:
        click.echo(f"Would create {folder} from {original}")
        return
    from ..pages import new, project

    try:
        page, rows, headings, pending = new.create(
            folder, original, form=form, source_kind=source_kind or ""
        )
    except FileNotFoundError as error:
        raise click.ClickException(
            "Check the original PDF path and install Poppler (pdftotext and pdfimages)."
        ) from error
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise click.ClickException(str(error)) from error
    try:
        project.index_project(page)
    except OSError as error:
        click.echo(
            f"Could not list the page in the library ({error}). Open the page directly.",
            err=True,
        )
    if not headings:
        click.echo("No headings found. Used one row per readable page.")
    if pending:
        pages = ", ".join(map(str, pending))
        click.echo(
            f"New sheet: {rows} rows, readable text verified. Compare PDF pages {pages} by hand."
        )
    else:
        click.echo(f"New sheet: {rows} rows, full verification PASS")
    click.echo(f"Open {page / 'index.html'}")


@sheet.command("add", epilog="\b\nExample:\n  $ scitex-specsheet sheet add reading-sheet --name sample")
@click.argument("folder", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--library",
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory under the SpecSheet home (default: library).",
)
@click.option("--name", default="", help="English name for the library entry.")
@_mutation_options
def sheet_add(folder, library, name, dry_run):
    """List a built sheet in the SpecSheet library."""
    from .. import storage

    if dry_run:
        click.echo(f"Would list {folder} in {library or storage.library()}"
                   + (f" as {name}" if name else " under its default name"))
        return

    try:
        from ..pages import project

        target = project.add(
            folder,
            library or storage.library(),
            name or storage.library_name(project.repository(folder)),
        )
    except ModuleNotFoundError as error:
        raise _missing_module(error)
    except ValueError as error:
        raise click.ClickException(str(error))
    except (OSError, RuntimeError) as error:
        raise click.ClickException(
            f"{error} Check the sheet files and use a writable library."
        )
    click.echo(str(target))


_alias(sheet, "verify", sheet_verify)
_alias(sheet, "check-all", sheet_check_all)
_alias(sheet, "new", sheet_new, original_options_only=True)
