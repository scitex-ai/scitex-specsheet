"""Commands for the web viewer."""

import click

from .common import _missing_module


@click.group()
def gui():
    """The web screen."""


@gui.command("serve", epilog="\b\nExample:\n  $ scitex-specsheet gui serve reading-sheet --port 8052")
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
        from .._django.standalone import serve

        serve(port, folder=folder, host=host, clients=clients)
    except ModuleNotFoundError as error:
        raise _missing_module(error)
    except (ValueError, OSError) as error:
        raise click.ClickException(str(error))
