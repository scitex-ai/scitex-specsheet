"""Local snapshot and history commands."""

import subprocess
from pathlib import Path

import click

from .._times import parse_iso_time
from .common import FOLDER, _json, _json_option, _mutation_options
from .reports import version_page


def _local_time(stamp):
    return parse_iso_time(stamp).astimezone().isoformat(sep=" ", timespec="seconds")


@click.group()
@click.option("--store", type=click.Path(file_okay=False, path_type=Path), help="Use a different local version store.")
@click.pass_context
def version(ctx, store):
    """Keep, compare and restore local page versions."""
    from ..storage import home

    ctx.obj = store or home() / "versions"


def _version(store, action, *args):
    from ..versions import Store

    try:
        if action == "keep" and store.expanduser().resolve().is_relative_to(args[1].resolve()):
            raise ValueError("Put the version store outside the folder being kept.")
        operation = getattr(Store(store, create=action == "keep"), action)
        result = operation(*args)
        return list(result) if action in {"listing", "diff"} else result
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise click.ClickException(str(error)) from error


@version.command("keep", epilog="\b\nExample:\n  $ scitex-specsheet version keep sample reading-sheet/.scitex/specsheet/page --why 'Initial example'")
@click.argument("name")
@click.argument("folder", type=FOLDER)
@click.option("--why", required=True, help="Reason for keeping this version.")
@click.option("--only", multiple=True, metavar="FILE", help="Keep this relative file along with index.html. Repeat for more files.")
@click.pass_obj
def version_keep(store, name, folder, why, only):
    """Keep a snapshot of FOLDER."""
    revision, changed = _version(store, "keep", name, folder, why, only)
    click.echo(f"{'Kept' if changed else 'Already kept'} {revision[:12]}")


@version.command("list", epilog="\b\nExample:\n  $ scitex-specsheet version list sample")
@click.argument("name")
@_json_option
@click.pass_obj
def version_list(store, name, as_json):
    """List versions and locally recorded recipient marks."""
    versions = _version(store, "listing", name)
    if as_json:
        _json([{"revision": rev, "metadata": meta, "notices": marks}
               for rev, meta, marks in versions])
        return
    for revision, metadata, notices in versions:
        kept = _local_time(metadata["kept_at"])
        click.echo(
            f"{revision[:12]} {metadata['label']} | kept {kept} | {metadata['why']}"
        )
        for mark in notices:
            click.echo(f"  Sent to {mark['to']} ({mark['at']})")


@version.command("diff", epilog="\b\nExample:\n  $ scitex-specsheet version diff sample FIRST SECOND")
@click.argument("name")
@click.argument("old")
@click.argument("new")
@_json_option
@click.pass_obj
def version_diff(store, name, old, new, as_json):
    """Show changed sentences by row."""
    lines = _version(store, "diff", name, old, new)
    if as_json:
        _json(lines)
        return
    for line in lines or ["No row text changed."]:
        click.echo(line)


@version.command("restore", epilog="\b\nExample:\n  $ scitex-specsheet version restore sample REVISION restored")
@click.argument("name")
@click.argument("revision")
@click.argument("target", type=click.Path(file_okay=False, path_type=Path))
@_mutation_options
@click.pass_obj
def version_restore(store, name, revision, target, dry_run):
    """Restore a version to a new folder and verify its video hashes."""
    if dry_run:
        click.echo(f"Would restore {name} {revision} from {store} to {target}")
        return
    click.echo(f"Restored {_version(store, 'restore', name, revision, target)}")


@version.command("sent", epilog="\b\nExample:\n  $ scitex-specsheet version sent sample REVISION --to Example --at 2030-01-01")
@click.argument("name")
@click.argument("revision")
@click.option("--to", required=True, help="Recipient label to record.")
@click.option("--at", required=True, help="ISO date or date and time of the handover.")
@click.pass_obj
def version_sent(store, name, revision, to, at):
    """Record a handover locally."""
    _version(store, "sent", name, revision, to, at)
    click.echo("Recorded the handover locally.")


version.add_command(version_page)
