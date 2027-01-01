"""Shared Click options, argument types and error messages."""

import json
from copy import copy
from pathlib import Path

import click

FILE = click.Path(exists=True, dir_okay=False, path_type=Path)
FOLDER = click.Path(exists=True, file_okay=False, path_type=Path)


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


def _json(data):
    click.echo(json.dumps(data, ensure_ascii=False, indent=2))


def _json_option(command):
    return click.option("--json", "as_json", is_flag=True, help="Output JSON.")(command)


def _mutation_options(command):
    command = click.option(
        "-y", "--yes", is_flag=True, expose_value=False,
        help="Accept without prompting (the command is noninteractive).",
    )(command)
    return click.option(
        "--dry-run", is_flag=True, help="Show the planned action without writing.",
    )(command)


def _alias(group, name, command, *, original_options_only=False):
    alias = copy(command)
    alias.name = name
    alias.hidden = True
    alias.epilog = None
    if original_options_only:
        alias.params = [param for param in command.params if param.name not in {"yes", "dry_run"}]
    group.add_command(alias)
