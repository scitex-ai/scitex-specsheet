"""Developer commands for the bundled skills."""

from pathlib import Path

import click

from .common import _json, _json_option, _mutation_options

SKILL_DIR = Path(__file__).parents[1] / "_skills" / "scitex-specsheet"


@click.group()
def dev():
    """Work with the developer and agent interfaces."""


@dev.group()
def skills():
    """Read or install the bundled agent skills."""


@skills.command("list", epilog="\b\nExample:\n  $ scitex-specsheet dev skills list")
@_json_option
def skills_list(as_json):
    """List bundled skill pages."""
    names = sorted(path.name for path in SKILL_DIR.glob("*.md"))
    if as_json:
        _json(names)
    else:
        click.echo("\n".join(names))


@skills.command("get", epilog="\b\nExample:\n  $ scitex-specsheet dev skills get SKILL.md")
@click.argument("name")
@_json_option
def skills_get(name, as_json):
    """Print one bundled skill page."""
    pages = {path.name: path for path in SKILL_DIR.glob("*.md")}
    if name not in pages:
        raise click.ClickException(f"Unknown page {name!r}. Run `dev skills list` for names.")
    content = pages[name].read_text(encoding="utf-8")
    if as_json:
        _json({"name": name, "content": content})
    else:
        click.echo(content, nl=False)


@skills.command("install",
                epilog="\b\nExample:\n  $ scitex-specsheet dev skills install installed-skills")
@click.argument("destination", type=click.Path(file_okay=False, path_type=Path))
@_mutation_options
def skills_install(destination, dry_run):
    """Copy the bundled skills into a new directory."""
    from shutil import copytree

    if dry_run:
        click.echo(f"Would install skills in {destination}")
        return
    try:
        copytree(SKILL_DIR, destination)
    except OSError as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Installed skills in {destination}")
