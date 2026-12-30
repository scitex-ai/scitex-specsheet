"""Command line: ``scitex-specsheet <noun> <verb>``."""

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import click

from . import __version__, source, verify_quotes, verify_sheet
from .verify import saved_status, show

FILE = click.Path(exists=True, dir_okay=False, path_type=Path)


def _local_time(stamp):
    return (
        datetime.fromisoformat(stamp)
        .astimezone()
        .isoformat(sep=" ", timespec="seconds")
    )


def _missing_file(error, action):
    if error.filename in ("pdftotext", "pdfimages"):
        return f"{error.filename} was not found. Install Poppler for PDF {action}."
    if error.filename in ("ffmpeg", "ffprobe"):
        return f"{error.filename} was not found. Install FFmpeg and try again."
    return str(error)


def _missing_module(error):
    return click.ClickException(
        f"Missing Python module {error.name}. Reinstall scitex-specsheet with its dependencies."
    )


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__)
def main():
    """Verify sheets against a specification or open reading sheets."""


@main.group()
def sheet():
    """Work with a finished sheet (HTML or PDF)."""


@sheet.command("verify")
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


@sheet.command("status")
@click.argument("ours", type=FILE)
def sheet_status(ours):
    """Say whether OURS, as it is now, has a valid pass."""
    try:
        reason, record = saved_status(ours)
    except OSError as error:
        raise click.ClickException(
            f"{error}. Check that the sheet and its saved verification files are readable."
        )
    click.echo(reason or "PASS")
    if reason:
        click.echo("Run scitex-specsheet sheet verify SHEET ORIGINAL... to check again.", err=True)
        sys.exit(1)
    if record.get("mode") == "quotes":
        click.echo("This pass covers only the quoted text.", err=True)
    if start := record.get("starts_at"):
        click.echo(f"Verification started at {start!r}.", err=True)


@sheet.command("check-all")
@click.option("--last", is_flag=True, help="Read the last stored report.")
def sheet_check_all(last):
    """Verify every listed sheet and check saved passes in scan directories."""
    from . import check_all

    try:
        report = check_all.last() if last else check_all.run()
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Check run {_local_time(report['at'])}")
    for entry in report["entries"]:
        detail = f" ({entry['detail']})" if entry["detail"] else ""
        click.echo(f"{entry['status']} {entry['name']}{detail}")
    if any(entry["status"] == "FAIL" for entry in report["entries"]):
        raise click.exceptions.Exit(1)


@sheet.command("new")
@click.argument("folder", type=click.Path(file_okay=False, path_type=Path))
@click.argument("original", type=FILE)
def sheet_new(folder, original):
    """Start a verified sheet with unanswered rows from ORIGINAL.pdf."""
    from .pages import new, project

    try:
        page, rows, headings = new.create(folder, original)
    except FileNotFoundError as error:
        raise click.ClickException("Check the original PDF path and install Poppler (pdftotext and pdfimages).") from error
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise click.ClickException(str(error)) from error
    try:
        project.index_project(page)
    except OSError as error:
        click.echo(f"Could not list the page in the library ({error}). Open the page directly.", err=True)
    if not headings:
        click.echo("No headings found. Used one row per readable page.")
    click.echo(f"New sheet: {rows} rows, full verification PASS")
    click.echo(f"Open {page / 'index.html'}")


@sheet.command("add")
@click.argument("folder", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--library",
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory under the SpecSheet home (default: library).",
)
@click.option("--name", default="", help="English name for the library entry.")
def sheet_add(folder, library, name):
    """List a built sheet in the SpecSheet library."""
    from . import storage

    try:
        from .pages import project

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


@main.group()
def page():
    """Build and check reading sheets."""


def _page(action, *args):
    folder, *rest = args
    try:
        from .pages import build, project

        work = (
            project.page_for(folder)
            if action in {"lint", "export", "play"}
            else project.prepare(folder, clean=action == "run")
        )
        if action == "play":
            from .pages import play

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


FOLDER = click.Path(exists=True, file_okay=False, path_type=Path)


@page.command("build")
@click.argument("folder", type=FOLDER)
def page_build(folder):
    """Build a sheet inside FOLDER and list it in the library."""
    rows, work = _page("run", folder, True)
    click.echo(f"build OK: {rows} rows")
    click.echo(f"Open {work / 'index.html'}")


@page.command("lint")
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


@page.command("export")
@click.argument("folder", type=FOLDER)
@click.option("--zip", "archive", type=click.Path(path_type=Path), required=True)
@click.option(
    "--include", "attachments", multiple=True, help="An SRT or VTT file in src/."
)
def page_export(folder, archive, attachments):
    """Pack the page to hand over."""
    from .storage import english_name

    if not english_name(archive.name):
        raise click.ClickException(
            f"{archive.name!r}: choose a name without spaces such as reading-sheet.zip"
        )
    if archive.exists() or archive.is_symlink():
        raise click.ClickException(f"{archive}: already exists. Choose a new path with --zip.")
    if not archive.parent.is_dir():
        raise click.ClickException(f"{archive.parent}: choose an existing folder for --zip.")
    rows, _ = _page("export", folder, archive, attachments)
    click.echo(f"export OK: {rows} rows")


@page.command("stills")
@click.argument("folder", type=FOLDER)
def page_stills(folder):
    """Add one still picture per clip to case.json, for printing."""
    clips, _ = _page("stills", folder)
    click.echo(f"stills OK: {clips} clips")


@page.command("play")
@click.argument("folder", type=FOLDER)
def page_play(folder):
    """Check offline video links and chapters at desktop and phone widths."""
    reports, _ = _page("play", folder)
    for width, clips, chapters in reports:
        click.echo(f"PASS {width}px: {clips} clips, {chapters} chapters")


@page.command("read")
@click.argument("folder", type=FOLDER)
@click.option("--strict", is_flag=True, help="Exit with status 1 if readability hints are found.")
def page_read(folder, strict):
    """Suggest readability improvements without changing the sheet."""
    from .pages import readability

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


@page.command("look")
@click.argument("folder", type=FOLDER)
def page_look(folder):
    """Measure readability on paper and at desktop and phone widths."""
    from .pages import look, project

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


@main.group()
@click.option("--store", type=click.Path(file_okay=False, path_type=Path), help="Use a different local version store.")
@click.pass_context
def version(ctx, store):
    """Keep, compare and restore local page versions."""
    from .storage import home

    ctx.obj = store or home() / "versions"


def _version(store, action, *args):
    from .versions import Store

    try:
        if action == "keep" and store.expanduser().resolve().is_relative_to(args[1].resolve()):
            raise ValueError("Put the version store outside the folder being kept.")
        operation = getattr(Store(store, create=action == "keep"), action)
        result = operation(*args)
        return list(result) if action in {"listing", "diff"} else result
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise click.ClickException(str(error)) from error


@version.command("keep")
@click.argument("name")
@click.argument("folder", type=FOLDER)
@click.option("--why", required=True, help="Reason for keeping this version.")
@click.pass_obj
def version_keep(store, name, folder, why):
    """Keep a snapshot of FOLDER."""
    revision, changed = _version(store, "keep", name, folder, why)
    click.echo(f"{'Kept' if changed else 'Already kept'} {revision[:12]}")


@version.command("list")
@click.argument("name")
@click.pass_obj
def version_list(store, name):
    """List versions and locally recorded recipient marks."""
    for revision, metadata, notices in _version(store, "listing", name):
        kept = _local_time(metadata["kept_at"])
        click.echo(
            f"{revision[:12]} {metadata['label']} | kept {kept} | {metadata['why']}"
        )
        for mark in notices:
            click.echo(f"  Sent to {mark['to']} ({mark['at']})")


@version.command("diff")
@click.argument("name")
@click.argument("old")
@click.argument("new")
@click.pass_obj
def version_diff(store, name, old, new):
    """Show changed sentences by row."""
    lines = _version(store, "diff", name, old, new)
    for line in lines or ["No row text changed."]:
        click.echo(line)


@version.command("restore")
@click.argument("name")
@click.argument("revision")
@click.argument("target", type=click.Path(file_okay=False, path_type=Path))
@click.pass_obj
def version_restore(store, name, revision, target):
    """Restore a version to a new folder and verify its video hashes."""
    click.echo(f"Restored {_version(store, 'restore', name, revision, target)}")


@version.command("sent")
@click.argument("name")
@click.argument("revision")
@click.option("--to", required=True, help="Recipient label to record.")
@click.option("--at", required=True, help="ISO date or date and time of the handover.")
@click.pass_obj
def version_sent(store, name, revision, to, at):
    """Record a handover locally."""
    _version(store, "sent", name, revision, to, at)
    click.echo("Recorded the handover locally.")


@main.group()
def spec():
    """Look at an original specification."""


@spec.command("inspect")
@click.argument("pdf", type=FILE)
def spec_inspect(pdf):
    """Print what can be read from PDF, and which pages hold pictures.

    Requires Poppler (pdftotext and pdfimages).
    """
    # Pass an absolute path so Poppler treats a leading hyphen as a file name.
    pdf = pdf.absolute()
    try:
        text = source.running_text(pdf)
        pictures = source.picture_pages(pdf)
    except FileNotFoundError as error:
        raise click.ClickException(_missing_file(error, "inspection"))
    except subprocess.CalledProcessError as error:
        detail = error.stderr or ""
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        message = f"{pdf.name}: could not inspect PDF"
        if detail.strip():
            message += f"\n{detail.strip()}"
        raise click.ClickException(message)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        raise click.ClickException(str(error))
    click.echo(text)
    click.echo(f"pages with pictures: {pictures or 'none'}", err=True)


@main.group()
def gui():
    """The web screen."""


@gui.command("serve")
@click.argument("folder", type=click.Path(exists=True, file_okay=False), required=False)
@click.option("--port", type=click.IntRange(0, 65_535), default=8052, show_default=True)
@click.option(
    "--host", default="127.0.0.1", show_default=True, help="One address to listen on."
)
@click.option(
    "--client",
    "clients",
    multiple=True,
    help="An address that may connect (repeatable).",
)
def gui_serve(folder, port, host, clients):
    """Show the library or open a reading sheet or collection at FOLDER.

    On the first visit, use http://127.0.0.1:8052/?key=KEY with the default
    host and port. Read KEY from access.key under the SpecSheet home
    (~/.scitex/specsheet by default), or from SCITEX_SPECSHEET_KEY_FILE
    if it is set.
    """
    try:
        from ._django.standalone import serve

        serve(port, folder=folder, host=host, clients=clients)
    except ModuleNotFoundError as error:
        raise _missing_module(error)
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error))
