"""Reading-sheet build, check and export commands."""

import subprocess
from pathlib import Path

import click

from .common import (
    FOLDER,
    _alias,
    _json,
    _json_option,
    _missing_file,
    _missing_module,
    _mutation_options,
)


@click.group()
def page():
    """Build and check reading sheets."""


def _page(action, *args):
    folder, *rest = args
    try:
        from ..pages import build, project

        work = (
            project.page_for(folder)
            if action in {"lint", "export", "play"}
            else project.prepare(folder, clean=action == "run")
        )
        if action == "play":
            from ..pages import play

            return play.check(work), work
        result = getattr(build, action)(work, *rest)
        if action == "stills":
            project.keep_case(work)
        if action == "run":
            try:
                project.index_project(work)
            except OSError as error:
                click.echo(
                    f"Could not list the page in the library ({error}). Open the page directly.",
                    err=True,
                )
        return result, work
    except ModuleNotFoundError as error:
        raise _missing_module(error)
    except FileNotFoundError as error:
        detail = _missing_file(error, "source checks")
        if detail == str(error):
            detail = f"{detail}. Restore the missing file or choose the correct folder."
        raise click.ClickException(detail)
    except subprocess.CalledProcessError as error:
        tool = error.cmd[0]
        if tool == "ffprobe":
            raise click.ClickException(
                f"{error.cmd[-1]}: could not read the video. "
                "Check that the MP4 files in case.json play and replace any damaged file."
            ) from error
        fix = (
            "Check that the MP4 files in case.json play and that clip times are within the video."
            if tool == "ffmpeg"
            else "Open the source PDF to check it or replace it with a readable copy."
        )
        detail = error.stderr or ""
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        reason = detail.strip().splitlines()[0] if detail.strip() else "could not read the input"
        raise click.ClickException(f"{tool}: {reason}. {fix}")
    except subprocess.TimeoutExpired as error:
        raise click.ClickException(
            f"{error.cmd[0]} took too long. Check the input file and try again."
        )
    except KeyError as error:
        raise click.ClickException(
            f"{folder}: missing field {error.args[0]!r}. Check case.json and the sheet data files."
        )
    except (TypeError, AttributeError, IndexError):
        raise click.ClickException(
            f"{folder}: invalid sheet data. Check the field types in case.json "
            "and restore any damaged page files before trying again."
        )
    except UnicodeError as error:
        raise click.ClickException(
            f"{error}. Save the input text files as UTF-8 and try again."
        )
    except (OSError, RuntimeError) as error:
        raise click.ClickException(
            f"{error}. Check that the input and output directories are writable."
        )
    except ValueError as error:
        raise click.ClickException(str(error))


@page.command("build", epilog="\b\nExample:\n  $ scitex-specsheet page build reading-sheet")
@click.argument("folder", type=FOLDER)
@_mutation_options
def page_build(folder, dry_run):
    """Build a sheet inside FOLDER and list it in the library."""
    if dry_run:
        click.echo(f"Would build {folder} and list it in the library")
        return
    rows, work = _page("run", folder, True)
    click.echo(f"build OK: {rows} rows")
    click.echo(f"Open {work / 'index.html'}")


@page.command("lint", epilog="\b\nExample:\n  $ scitex-specsheet page lint reading-sheet")
@click.argument("folder", type=FOLDER)
@click.option(
    "--internal",
    is_flag=True,
    help="Allow internal wording and skip verbatim quote checks on a working copy.",
)
def page_lint(folder, internal):
    """Check the built page and its quotes without writing."""
    rows, _ = _page("lint", folder, internal)
    click.echo(f"lint OK: {rows} rows")


@page.command(
    "add-film",
    epilog="\b\nExample:\n  $ scitex-specsheet page add-film film/built reading-sheet --row 'Demo=1.2'",
)
@click.argument("built", type=FOLDER)
@click.argument("sheet", type=FOLDER)
@click.option(
    "--row",
    "row_links",
    multiple=True,
    metavar="TITLE=REF",
    help="Assign a chapter to a sheet row. Repeat as needed.",
)
@_mutation_options
def page_add_film(built, sheet, row_links, dry_run):
    """Add a finished film and chapter links to SHEET."""
    from ..pages.add_film import add_film

    try:
        placed, total = add_film(built, sheet, row_links=row_links, dry_run=dry_run)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise click.ClickException(str(error)) from error
    verb = "would stand" if dry_run else "stand"
    click.echo(f"{placed} of {total} chapters {verb} in rows")


@page.command("export", epilog="\b\nExample:\n  $ scitex-specsheet page export reading-sheet --zip reading-sheet.zip")
@click.argument("folder", type=FOLDER)
@click.option("--zip", "archive", type=click.Path(path_type=Path), required=True)
@click.option(
    "--include", "attachments", multiple=True, help="An SRT or VTT file in src/."
)
@click.option(
    "--form",
    type=click.Choice(["technical-proposal"]),
    help="Prepare a four-column technical proposal for print and handover.",
)
@_mutation_options
def page_export(folder, archive, attachments, dry_run, form=None):
    """Pack the page to hand over."""
    from ..storage import english_name

    if not english_name(archive.name):
        raise click.ClickException(
            f"{archive.name!r}: choose a name without spaces such as reading-sheet.zip"
        )
    if archive.exists() or archive.is_symlink():
        raise click.ClickException(f"{archive}: already exists. Choose a new path with --zip.")
    if not archive.parent.is_dir():
        raise click.ClickException(f"{archive.parent}: choose an existing folder for --zip.")
    if dry_run:
        click.echo(f"Would export {folder} to {archive}")
        return
    rows, _ = _page("export", folder, archive, attachments, form)
    click.echo(f"export OK: {rows} rows")


@page.command("extract-stills", epilog="\b\nExample:\n  $ scitex-specsheet page extract-stills reading-sheet")
@click.argument("folder", type=FOLDER)
def page_stills(folder):
    """Add one still picture per clip to case.json, for printing."""
    clips, _ = _page("stills", folder)
    click.echo(f"stills OK: {clips} clips")


@page.command("play", epilog="\b\nExample:\n  $ scitex-specsheet page play reading-sheet")
@click.argument("folder", type=FOLDER)
def page_play(folder):
    """Check offline video links and chapters at desktop and phone widths."""
    reports, _ = _page("play", folder)
    for width, clips, chapters in reports:
        click.echo(f"PASS {width}px: {clips} clips, {chapters} chapters")


@page.command(
    "find-quotes",
    epilog="\b\nExample:\n  $ scitex-specsheet page find-quotes reading-sheet --spec manual.pdf --json",
)
@click.argument("folder", type=FOLDER)
@click.option(
    "--spec", multiple=True, help="Search this source PDF for specification text."
)
@click.option(
    "--proposal", multiple=True, help="Search this source PDF for proposal text."
)
@click.option("--write", is_flag=True, help="Write the matches to case.json.")
@_json_option
def page_find_quotes(folder, spec, proposal, write, as_json):
    """Find missing excerpts in local PDFs. Preview the matches by default."""
    from ..pages.finder import find

    try:
        matches, findings = find(folder, write=write, spec=spec, proposal=proposal)
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from error
    if as_json:
        _json(
            {
                "count": len(matches),
                "matches": matches,
                "findings": findings,
                "write": write,
            }
        )
        return
    for match in matches:
        pages = ", ".join(map(str, match["pages"]))
        label = "page" if len(match["pages"]) == 1 else "pages"
        click.echo(
            f"Row {match['row']} ({match['column']}): {match['file']} {label} {pages}"
        )
    for finding in findings:
        click.echo(finding)
    count = len(matches)
    click.echo(
        f"{'Added' if write else 'Would add'} {count} {'excerpt' if count == 1 else 'excerpts'}."
    )


@page.command("read", epilog="\b\nExample:\n  $ scitex-specsheet page read reading-sheet")
@click.argument("folder", type=FOLDER)
@click.option("--strict", is_flag=True, help="Exit with status 1 if readability hints are found.")
def page_read(folder, strict):
    """Suggest readability improvements without changing the sheet."""
    from ..pages import readability

    try:
        hints = readability.read(folder)
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from error
    for hint in hints:
        click.echo(hint)
    if not hints:
        click.echo("No readability hints.")
    if strict and hints:
        raise click.exceptions.Exit(1)


@page.command("look", epilog="\b\nExample:\n  $ scitex-specsheet page look reading-sheet")
@click.argument("folder", type=FOLDER)
def page_look(folder):
    """Measure readability on paper and at desktop and phone widths."""
    from ..pages import look, project

    click.echo("Pictures are not measured.")
    try:
        findings = look.check(project.page_for(folder))
    except (OSError, ValueError, RuntimeError) as error:
        raise click.ClickException(str(error)) from error
    for finding in findings:
        click.echo(finding)
    if findings:
        raise click.exceptions.Exit(1)
    click.echo("PASS: no layout findings on paper or screen.")


_alias(page, "stills", page_stills)
