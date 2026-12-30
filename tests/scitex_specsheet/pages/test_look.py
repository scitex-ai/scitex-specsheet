"""Measure intentionally flawed printed sheets with real Chromium."""

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main

from test_play import chromium

CSS = """
@page {size:A4 portrait;margin:10mm}
body {margin:0;font:11pt sans-serif}
article {margin:0}
.cellBody p { margin:0; }
"""


@pytest.mark.parametrize(
    "extra,content,diagnostic",
    [
        (
            "@media print {.cellBody {font-size:8pt;transform:scale(.6);transform-origin:left}}",
            "Scaled readable words.",
            "points",
        ),
        (
            ".cellBody {width:28px;overflow:hidden;white-space:nowrap}",
            "This text is cut off at the right edge.",
            "cut off",
        ),
        (
            ".cellBody {position:relative;height:38px}.cellBody p {position:absolute;top:0;left:0}",
            "<p>Overprinted words</p><p>Overprinted words</p>",
            "overlap",
        ),
        (
            "@media print {.cellBody {width:18px;overflow-wrap:anywhere}}",
            "Narrowcolumnwithalotofletters",
            "narrow",
        ),
    ],
)
def test_look_detects_print_and_screen_defects(
    tmp_path, chromium, extra, content, diagnostic
):
    # Arrange
    (tmp_path / "index.html").write_text(
        f"<!doctype html><meta charset=utf-8><style>{CSS}{extra}</style>"
        f'<article><div class="cellBody">{content}</div></article>',
        encoding="utf-8",
    )
    # Act
    result = CliRunner().invoke(main, ["page", "look", str(tmp_path)])
    # Assert
    assert (
        result.exit_code,
        diagnostic in result.output.lower(),
        "row 1" in result.output.lower(),
        "pictures are not measured" in result.output.lower(),
    ) == (1, True, True, True), result.output


def test_look_detects_unnecessary_row_break(tmp_path, chromium):
    # Arrange
    (tmp_path / "index.html").write_text(
        f"""<!doctype html><style>{CSS}
        @page {{size:A4 landscape;margin:10mm}}
        @media print {{.spacer {{height:620px}}}}
        .cellBody p {{height:60px}}
        </style><div class=spacer></div><article><div class=cellBody>
        <p>First line</p><p>Second line</p><p>Third line</p><p>Fourth line</p>
        </div></article>""",
        encoding="utf-8",
    )
    # Act
    result = CliRunner().invoke(main, ["page", "look", str(tmp_path)])
    # Assert
    assert (
        result.exit_code,
        "page break" in result.output.lower(),
        "row 1" in result.output.lower(),
    ) == (1, True, True), result.output


def test_look_allows_a_row_taller_than_a_page_and_scrollable_cells(tmp_path, chromium):
    # Arrange
    (tmp_path / "index.html").write_text(
        f"""<!doctype html><style>{CSS}
        @page {{size:A4 landscape;margin:10mm}}
        .cellBody p {{height:100px}}
        @media screen {{.cellBody {{overflow:auto;height:400px}}}}
        </style><article><div class=cellBody>{"<p>A full text line.</p>" * 10}</div></article>""",
        encoding="utf-8",
    )
    # Act
    result = CliRunner().invoke(main, ["page", "look", str(tmp_path)])
    # Assert
    assert (result.exit_code, "pictures are not measured" in result.output.lower()) == (
        0,
        True,
    ), result.output


def test_look_reports_the_smallest_print_size_once_per_row(tmp_path, chromium):
    # Arrange
    (tmp_path / "index.html").write_text(
        f"""<!doctype html><meta charset=utf-8><style>{CSS}
        @media print {{ .first {{font-size:5pt}} .second {{font-size:4pt}} }}
        </style><article><div class=cellBody>
        <p class=first>First small words.</p><p class=second>Another small line.</p>
        </div></article>""",
        encoding="utf-8",
    )
    # Act
    result = CliRunner().invoke(main, ["page", "look", str(tmp_path)])
    sizes = [line for line in result.output.splitlines() if "points" in line]
    # Assert
    assert (
        result.exit_code,
        len(sizes),
        all(text in sizes[0] for text in ("row 1", "4.00 points", "First small words"))
        if sizes
        else False,
    ) == (1, 1, True), result.output
