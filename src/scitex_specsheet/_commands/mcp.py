"""Commands describing the package's MCP support."""

import click

from .common import _json, _json_option


@click.group()
def mcp():
    """Inspect the package's MCP support."""


@mcp.command("list-tools", epilog="\b\nExample:\n  $ scitex-specsheet mcp list-tools --json")
@_json_option
def mcp_list_tools(as_json):
    """List available MCP tools. SpecSheet has no MCP server."""
    if as_json:
        _json([])
    else:
        click.echo("SpecSheet provides no MCP tools.")
