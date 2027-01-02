"""Lay out verified specification lines as table cells."""

from html import escape
from itertools import pairwise

from ..source import BULLETS
from ._case import require


def _table_layout(table, lines, where):
    require(isinstance(table, dict), f"{where}: use an object with start_line and rows")
    start, rows = table.get("start_line"), table.get("rows")
    require(
        type(start) is int and start > 0,
        f"{where}: start_line must be a positive integer",
    )
    require(isinstance(rows, list) and rows, f"{where}: rows must be a nonempty list")
    require(
        all(
            isinstance(line, list)
            and all(
                isinstance(cell, str) and "\n" not in cell and "\r" not in cell
                for cell in line
            )
            for line in rows
        ),
        f"{where}: each row must be a list of cell text",
    )
    width = len(rows[0])
    require(
        width > 0 and all(len(line) == width for line in rows),
        f"{where}: use the same number of cells in each row",
    )
    head = table.get("head", 0)
    require(
        type(head) is int and 0 <= head <= len(rows),
        f"{where}: head must be an integer from 0 to the number of rows",
    )
    begin, end = start - 1, start - 1 + len(rows)
    require(end <= len(lines), f"{where}: the table extends past the quoted lines")
    for number, (original, cells) in enumerate(zip(lines[begin:end], rows), start):
        require(
            original.split() == " ".join(cells).split(),
            f"{where}: cell text must match spec line {number}",
        )
    return begin, end, rows, head


def table_lines(row):
    """Read table layouts tied to the quoted specification lines."""
    where = f"row {row['ref']}.spec_table"
    tables = row["spec_table"]
    if not isinstance(tables, list):
        tables = [tables]
    require(tables, f"{where}: provide at least one table")
    lines = row["spec"].replace("\r\n", "\n").split("\n")
    layouts = sorted(
        (_table_layout(table, lines, where) for table in tables),
        key=lambda layout: layout[0],
    )
    for first, second in pairwise(layouts):
        require(first[1] <= second[0], f"{where}: table lines overlap")
    return lines, layouts


def _quote(text):
    return escape(text).translate(BULLETS).replace("\r\n", "\n").replace("\n", "<br>")


def _table_rows(rows, header=False):
    cell = 'th scope="col"' if header else "td"
    close = "th" if header else "td"
    return "\n".join(
        "<tr>"
        + " ".join(f"<{cell}>{_quote(text)}</{close}>" for text in line)
        + "</tr>"
        for line in rows
    )


def spec_html(row):
    if "spec_table" not in row:
        return f"<p>{_quote(row['spec'])}</p>"
    lines, layouts = table_lines(row)
    html = []
    cursor = 0
    for begin, end, rows, head in layouts:
        if begin > cursor:
            html.append("<p>" + _quote("\n".join(lines[cursor:begin])) + "</p>")
        header = (
            f"<thead>{_table_rows(rows[:head], header=True)}</thead>" if head else ""
        )
        html.append(
            '<div class="specTableFrame">'
            '<div class="specTableScroll" tabindex="0"><table class="specTable">'
            f"{header}<tbody>{_table_rows(rows[head:])}</tbody></table></div></div>"
        )
        cursor = end
    if cursor < len(lines):
        html.append("<p>" + _quote("\n".join(lines[cursor:])) + "</p>")
    return "".join(html)
