"""Keep structured specification tables tied to the original PDF."""

import pymupdf
import pytest
from test_build import job
from test_render_agreed import browser_page, draft, write_case

from scitex_specsheet.pages import build
from scitex_specsheet.verify import sheet_html


@pytest.fixture
def table_pdf(job, draft):
    case = draft[1]
    case["spec_text"] = "spec.pdf"
    row = case["rows"][0]
    row["spec"] += (
        "\nTable 2.1 Queue kiosk readings\nMode Count\nOn 10\nEnd of readings."
    )
    row["spec_table"] = {"start_line": 3, "rows": [["Mode", "Count"], ["On", "10"]]}
    with pymupdf.open() as document:
        page = document.new_page()
        original = "\n".join(f"{item['ref']} {item['spec']}" for item in case["rows"])
        page.insert_text((72, 72), original)
        document.save(job / "src/spec.pdf")
    write_case(draft)
    yield job, row


def test_spec_table_renders_with_words_from_the_original_pdf(table_pdf):
    # Arrange
    folder, _ = table_pdf
    page = folder / "index.html"
    # Act
    build.run(folder, True)
    count = build.lint(folder)
    html = page.read_text(encoding="utf-8")
    words, _, findings = sheet_html(page)
    # Assert
    assert (
        count,
        '<table class="specTable"' in html,
        "ModeCountOn10" in words.text,
        findings,
    ) == (2, True, True, [])


def test_spec_table_rejects_a_changed_number(table_pdf, draft):
    # Arrange
    folder, row = table_pdf
    row["spec_table"]["rows"][1][1] = "11"
    write_case(draft)
    # Act
    with pytest.raises(
        ValueError, match=r"row 1\.1\.spec_table: cell text must match spec line 4"
    ):
        # Assert
        build.run(folder, True)


def test_spec_table_rejects_overlapping_tables(table_pdf, draft):
    # Arrange
    folder, row = table_pdf
    table = row["spec_table"]
    row["spec_table"] = [table, {**table, "head": 1}]
    write_case(draft)
    # Act
    with pytest.raises(ValueError, match=r"row 1\.1\.spec_table: table lines overlap"):
        # Assert
        build.run(folder, True)


def test_spec_table_rejects_header_outside_the_table(table_pdf, draft):
    # Arrange
    folder, row = table_pdf
    row["spec_table"]["head"] = 3
    write_case(draft)
    # Act
    with pytest.raises(ValueError, match=r"row 1\.1\.spec_table: head must be"):
        # Assert
        build.run(folder, True)


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {
            "columns": [
                {"key": "spec", "label": "Specification", "print": True},
                {"key": "implementation", "label": "Implementation", "print": True},
            ]
        },
    ],
    ids=["standard", "configured"],
)
def test_two_tables_keep_six_columns_on_screen_and_a4(
    job, draft, browser_page, settings
):
    # Arrange
    case = draft[1]
    case.update(settings, lang="en")
    row = case["rows"][0]
    headers = [f"Measurement {n}" for n in range(1, 7)]
    first = [str(1696 + n) for n in range(6)]
    second = [str(2106 + n) for n in range(6)]
    row["spec"] += "\n" + "\n".join(
        (
            "Table 2.1",
            " ".join(headers),
            " ".join(first),
            "Table 2.2",
            " ".join(headers),
            " ".join(second),
            "Reading complete.",
        )
    )
    row["spec_table"] = [
        {"start_line": 6, "rows": [headers, second], "head": 1},
        {"start_line": 3, "rows": [headers, first], "head": 1},
    ]
    case["spec_text"] = "spec.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text(
            (48, 48),
            "\n".join(f"{item['ref']} {item['spec']}" for item in case["rows"]),
        )
        document.save(job / "src/spec.pdf")
    write_case(draft)
    build.run(job, True)
    browser_page.set_viewport_size({"width": 390, "height": 720})
    browser_page.goto((job / "index.html").as_uri())
    paper = job / "tables-a4.pdf"
    # Act
    screen = browser_page.locator(".specTableScroll").evaluate_all(
        """nodes => nodes.map(node => [
          node.scrollWidth > node.clientWidth,
          node.parentElement.hasAttribute("data-more"),
          getComputedStyle(node.querySelector("td")).whiteSpace,
          [...node.querySelectorAll("th")].map(cell => cell.textContent)
        ])"""
    )
    browser_page.screenshot(path=job / "tables-screen.png")
    scrolled = browser_page.locator(".specTableScroll").evaluate_all(
        "nodes => nodes.map(node => { node.scrollLeft = node.scrollWidth; return node.scrollLeft > 0; })"
    )
    browser_page.wait_for_function(
        "!document.querySelector('.specTableFrame[data-more]')"
    )
    browser_page.screenshot(path=job / "tables-screen-scrolled.png")
    browser_page.pdf(path=paper, prefer_css_page_size=True, print_background=True)
    with pymupdf.open(paper) as document:
        printed = [
            (
                span["text"],
                round(span["size"], 1),
                span["bbox"][0] >= 27 and span["bbox"][2] <= page.rect.width - 27,
            )
            for page in document
            for block in page.get_text("dict")["blocks"]
            if "lines" in block
            for line in block["lines"]
            for span in line["spans"]
            if span["text"] in first + second
        ]
        table_end = document[0].search_for(second[-1])[0].y1
        implementation_start = document[0].search_for("Shown on the main screen.")[0].y0
        next_row = document[0].search_for(case["rows"][1]["ref"])[0].y0
        lower_refs = [
            word[4]
            for word in document[0].get_text("words")
            if word[4] == row["ref"]
            and word[0] < document[0].rect.width / 3
            and table_end < word[1] < next_row
        ]
    # Assert
    assert (
        screen,
        scrolled,
        printed,
        table_end < implementation_start,
        lower_refs,
    ) == (
        [[True, True, "nowrap", headers]] * 2,
        [True, True],
        [(value, 8, True) for value in first + second],
        True,
        [row["ref"]],
    )
