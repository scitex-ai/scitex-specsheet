"""Source specification inspection commands."""

import subprocess

import click

from .. import source
from .common import FILE, _json, _json_option, _missing_file


@click.group()
def spec():
    """Look at an original specification."""


@spec.command("inspect", epilog="\b\nExample:\n  $ scitex-specsheet spec inspect spec.pdf")
@click.argument("pdf", type=FILE)
@_json_option
def spec_inspect(pdf, as_json):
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
    if as_json:
        _json({"text": text, "picture_pages": sorted(pictures)})
        return
    click.echo(text)
    click.echo(f"pages with pictures: {pictures or 'none'}", err=True)
