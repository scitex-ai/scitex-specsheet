"""Command line: ``scitex-specsheet <noun> <verb>``."""

from pathlib import Path

import click

from . import __all__ as python_apis
from . import __version__
from ._commands.common import _json, _json_option, _mutation_options
from ._commands.dev import dev
from ._commands.gui import gui
from ._commands.mcp import mcp
from ._commands.page import page
from ._commands.sheet import sheet
from ._commands.spec import spec
from ._commands.version import _local_time, version

__all__ = ["_local_time", "main"]


class _RootGroup(click.Group):
    def format_help(self, ctx, formatter):
        formatter.write(self.help.splitlines()[0] + "\n\n")
        super().format_help(ctx, formatter)

    def format_help_text(self, ctx, formatter):
        formatter.write_paragraph()
        with formatter.indentation():
            formatter.write_text(self.help.split("\n", 1)[1].strip())


def _children(ctx):
    group = ctx.command
    if isinstance(group, click.Group):
        for name in group.list_commands(ctx):
            command = group.get_command(ctx, name)
            if not command.hidden:
                yield click.Context(command, parent=ctx, info_name=name)


def _command_tree(ctx):
    return {
        "help": ctx.command.get_short_help_str(),
        "subcommands": {child.info_name: _command_tree(child) for child in _children(ctx)},
    }


def _recursive_help(ctx):
    click.echo(ctx.get_help())
    for child in _children(ctx):
        click.echo()
        _recursive_help(child)


@click.group(cls=_RootGroup, invoke_without_command=True,
             help=(f"scitex-specsheet (v{__version__}) — build and verify reading sheets\n"
                   "Page builds look for .scitex/specsheet/config.yaml in the repository."),
             context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "-V", "--version")
@click.option("--help-recursive", is_flag=True, help="Show help for all commands.")
@_json_option
@click.pass_context
def main(ctx, help_recursive, as_json):
    if help_recursive or as_json:
        if ctx.invoked_subcommand:
            raise click.UsageError("Use these options without a command.")
        if help_recursive:
            _recursive_help(ctx)
        else:
            _json({"name": "scitex-specsheet", "version": __version__, **_command_tree(ctx)})
    elif ctx.invoked_subcommand is None:
        click.echo(ctx.get_help(), err=True)
        ctx.exit(2)


@main.command("list-python-apis", epilog="\b\nExample:\n  $ scitex-specsheet list-python-apis")
@_json_option
def list_python_apis(as_json):
    """List the public Python API."""
    if as_json:
        _json(python_apis)
    else:
        click.echo("\n".join(python_apis))


@main.command("print-shell-completion",
              epilog="\b\nExample:\n  $ scitex-specsheet print-shell-completion bash")
@click.argument("shell", type=click.Choice(["bash", "zsh", "fish"]))
def print_shell_completion(shell):
    """Print a Click completion script for the selected shell."""
    click.echo(_completion(shell))


def _completion(shell):
    from click.shell_completion import get_completion_class

    completion = get_completion_class(shell)
    return completion(main, {}, "scitex-specsheet", "_SCITEX_SPECSHEET_COMPLETE").source()


@main.command("install-shell-completion",
              epilog="\b\nExample:\n  $ scitex-specsheet install-shell-completion bash specsheet-completion.sh")
@click.argument("shell", type=click.Choice(["bash", "zsh", "fish"]))
@click.argument("destination", type=click.Path(dir_okay=False, path_type=Path))
@_mutation_options
def install_shell_completion(shell, destination, dry_run):
    """Write a completion script to a new file for your shell to source."""
    if dry_run:
        click.echo(f"Would write {shell} completion to {destination}")
        return
    try:
        contents = _completion(shell)
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(contents)
    except OSError as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Wrote {destination}. Load it from your shell configuration.")


for command in (sheet, page, version, spec, gui, mcp, dev):
    main.add_command(command)
