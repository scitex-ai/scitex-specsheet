"""Inventory and history reports for the command line."""

import json
from pathlib import Path
from subprocess import SubprocessError

import click
import yaml

from .. import check_all
from .._times import parse_iso_time


@click.command("validate-all", epilog="\b\nExample:\n  $ scitex-specsheet sheet validate-all --last")
@click.option("--last", is_flag=True, help="Read the last stored report.")
def sheet_check_all(last):
    """Verify every listed sheet and check saved passes in scan directories."""
    try:
        report = check_all.last() if last else check_all.run()
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from error
    stamp = parse_iso_time(report["at"]).astimezone().isoformat(sep=" ", timespec="seconds")
    click.echo(f"Check run {stamp}")
    for entry in report["entries"]:
        detail = f" ({entry['detail']})" if entry["detail"] else ""
        click.echo(f"{entry['status']} {entry['name']}{detail}")
    if any(entry["status"] == "FAIL" for entry in report["entries"]):
        raise click.exceptions.Exit(1)


@click.command("show-table", epilog="\b\nExample:\n  $ scitex-specsheet sheet show-table --json")
@click.option("--json", "as_json", is_flag=True, help="Output JSON.")
def sheet_table(as_json):
    """Show saved results for the sheets in the local inventory."""
    try:
        rows = check_all.table()
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise click.ClickException(f"Could not read sheets.yaml: {error}") from error
    if as_json:
        click.echo(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    columns = {
        "name": "Name", "file": "File", "number": "Version", "stamp": "Stamp",
        "specification": "Specification version", "result": "Result", "checked": "Last checked",
    }
    click.echo("\t".join(columns.values()))
    for row in rows:
        click.echo("\t".join(
            str(row[key]).replace("\t", r"\t").replace("\r", r"\r").replace("\n", r"\n")
            if row[key] is not None else "-" for key in columns
        ))


@click.command("page", epilog="\b\nExample:\n  $ scitex-specsheet version page sample history.html")
@click.argument("name")
@click.argument("output", type=click.Path(dir_okay=False, path_type=Path))
@click.pass_obj
def version_page(store, name, output):
    """Write the kept versions and row changes as one HTML page."""
    from ..versions import Store

    try:
        count = Store(store, create=False).write_page(name, output)
    except (OSError, ValueError, RuntimeError, SubprocessError) as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Wrote {count} versions to {output}")
