"""Lay out verified specification lines as table cells."""

from html import escape

from ..source import BULLETS
from ._case import require


def table_lines(row):
    """Read a layout whose cells contain exactly the words in the quoted lines."""
    where = f"row {row['ref']}.spec_table"
    table = row["spec_table"]
    require(isinstance(table, dict), f"{where}: use an object with start_line and rows")
    start, rows = table.get("start_line"), table.get("rows")
    require(
        type(start) is int and start > 0,
        f"{where}: start_line must be a positive integer",
    )
    require(isinstance(rows, list) and rows, f"{where}: rows must be a nonempty list")
    require(
        all(
            isinstance(line, list) and all(isinstance(cell, str) for cell in line)
            for line in rows
        ),
        f"{where}: each row must be a list of cell text",
    )
    width = len(rows[0])
    require(
        width > 0 and all(len(line) == width for line in rows),
        f"{where}: use the same number of cells in each row",
    )
    lines = row["spec"].replace("\r\n", "\n").split("\n")
    begin, end = start - 1, start - 1 + len(rows)
    require(end <= len(lines), f"{where}: the table extends past the quoted lines")
    for number, (original, cells) in enumerate(zip(lines[begin:end], rows), start):
        require(
            original.split() == " ".join(cells).split(),
            f"{where}: cell text must match spec line {number}",
        )
    return lines[:begin], rows, lines[end:]


def _quote(text):
    return escape(text).translate(BULLETS).replace("\r\n", "\n").replace("\n", "<br>")


def spec_html(row):
    if "spec_table" not in row:
        return f"<p>{_quote(row['spec'])}</p>"
    before, rows, after = table_lines(row)
    table = [
        '<table class="specTable" style="border-collapse:collapse;width:100%"><tbody>'
    ]
    for line in rows:
        cells = " ".join(
            f'<td style="border:1px solid;padding:0.2em">{_quote(cell)}</td>'
            for cell in line
        )
        table.append(f"<tr>{cells}</tr>")
    table.append("</tbody></table>")
    leading = _quote("\n".join(before))
    trailing = _quote("\n".join(after))
    leading = f"<p>{leading}</p>" if before else ""
    trailing = f"<p>{trailing}</p>" if after else ""
    return leading + "\n".join(table) + trailing
