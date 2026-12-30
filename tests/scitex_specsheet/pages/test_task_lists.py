"""Static task signs belong to authored explanations, not recorded checks."""

import pymupdf
import pytest
from click.testing import CliRunner
from test_agreed import browser_page, draft, print_text, write_case
from test_build import job

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build

TASKS = (
    "- [x] Display works.\n"
    "  - Read the number.\n"
    "  - [x] Number visible.\n"
    "  - [ ] Number logged.\n"
    "- [ ] Printer needs paper.\n"
    "- [X] Bell works.\n"
    "- Keep [x] and [1] as words."
)


def printed_signs(pdf):
    """Find the drawn square and tick immediately left of each unique label."""
    signs = {}
    with pymupdf.open(pdf) as document:
        for page in document:
            drawings = page.get_drawings()
            for label in (
                "Display works.",
                "Printer needs",
                "Number visible.",
                "Number logged.",
            ):
                for words in page.search_for(label):
                    boxes = [
                        ink["rect"]
                        for ink in drawings
                        if ink["color"] == (0, 0, 0)
                        and ink["type"] == "s"
                        and 0 < words.x0 - ink["rect"].x0 < 13
                        and abs(words.y0 - ink["rect"].y0) < 5
                        and 5 < ink["rect"].width < 10
                        and abs(ink["rect"].height - ink["rect"].width) < 1
                    ]
                    signs[label] = [
                        any(
                            ink["fill"] == (0, 0, 0) and box.contains(ink["rect"])
                            for ink in drawings
                        )
                        for box in boxes
                    ]
    return signs


@pytest.fixture
def task_sheet(job, draft):
    case = draft[1]
    row = case["rows"][0]
    row.update(
        implementation=TASKS,
        spec=row["spec"] + "\n- [x] Spec sign.",
        proposal="- [ ] Proposal sign.",
        proposal_source="Sample proposal",
        capability="- [X] Capability sign.",
        capability_source="Sample capability",
        checks=["番号を確認した"],
        proof="- [ ] Record the measurement.",
    )
    row["agreed"][0]["implementation"] = "- [X] Label attached."
    case["rows"][1]["checks"] = []
    for item in case["rows"]:
        item["spec"] = f"{item['ref']} {item['spec']}"
    case.update(
        proposal_text="proposal.md",
        capability_text="capability.md",
        capability_open=True,
    )
    sources = {
        "spec.md": "\n".join(r["spec"] for r in case["rows"]),
        "proposal.md": row["proposal"],
        "capability.md": "[X] Capability sign.",
    }
    for name, text in sources.items():
        (job / "src" / name).write_text(text, encoding="utf-8")
    return draft


@pytest.mark.parametrize(
    "lang, done, pending",
    [("en", "Done", "Not yet done"), ("ja", "完了", "まだ完了していない")],
)
@pytest.mark.parametrize("live_checks", [False, True])
def test_task_signs_are_static_accessible_and_clear_in_print(
    job, task_sheet, browser_page, lang, done, pending, live_checks
):
    # Arrange
    case = task_sheet[1]
    case["lang"] = lang
    if not live_checks:
        for row in case["rows"]:
            row.pop("checks")
    write_case(task_sheet)
    build.run(job, True)
    page = browser_page
    page.set_viewport_size({"width": 1_500, "height": 950})
    # Act
    page.goto((job / "index.html").as_uri())
    own = page.locator("article > div > .cellBody").nth(3)
    marks = own.locator(":scope > ul .taskSign, .own > ul .taskSign")
    problems = []
    if live_checks:
        page.locator("label:has(input[name=party][value=vendor])").click()
        check = page.locator("ul.checks input").first
        before = page.evaluate("JSON.stringify(localStorage)")
        if marks.count():
            marks.first.evaluate("element => { element.focus(); element.click(); }")
        if page.evaluate("JSON.stringify(localStorage)") != before:
            problems.append("clicking a static sign changed storage")
        if page.evaluate("document.activeElement.matches('.taskSign')"):
            problems.append("a static sign took focus")
        page.locator("#shareChecks").click()
        if (
            page.locator("#fileChecks").is_enabled()
            or not check.is_enabled()
            or check.is_checked()
        ):
            problems.append("static signs affected the real check list")
        page.keyboard.press("Escape")
    styles = """marks => marks.map(m => [
        getComputedStyle(m).borderTopWidth,
        getComputedStyle(m).borderTopColor,
        getComputedStyle(m, '::after').content !== 'none',
        getComputedStyle(m.parentElement).listStyleType,
        m.tabIndex,
        Math.round(m.getBoundingClientRect().width)
    ])"""
    screen = marks.evaluate_all(styles)
    page.screenshot(path=job / "tasks-screen.png")
    page.emulate_media(media="print")
    paper = marks.evaluate_all(styles)
    pdf = job / "tasks-print.pdf"
    printed = print_text(page, pdf)
    # Assert
    assert (
        problems,
        own.get_by_role("img", name=done, exact=True).count(),
        own.get_by_role("img", name=pending, exact=True).count(),
        page.locator(".proof .taskSign").count(),
        page.locator(".agreementBody > ul .taskSign").count(),
        own.locator("ul ul li").first.inner_text(),
        own.locator("ul ul li").first.evaluate(
            "e => getComputedStyle(e).listStyleType"
        ),
        "[x] and [1]" in own.inner_text(),
        [s[2] for s in screen],
        all(
            s[0] != "0px" and s[3] == "none" and s[4] == -1 and 0 < s[5] < 18
            for s in screen
        ),
        [(s[1], s[2]) for s in paper],
        printed_signs(pdf),
        all(
            words in printed
            for words in ("Display works.", "Printer needs paper.", "Bell works.")
        ),
        all(
            sign in printed
            for sign in ("[x] Spec sign.", "[ ] Proposal sign.", "[X] Capability sign.")
        ),
    ) == (
        [],
        3,
        3,
        1,
        1,
        "Read the number.",
        "circle",
        True,
        [True, True, False, False, True],
        True,
        [("rgb(0, 0, 0)", checked) for checked in (True, True, False, False, True)],
        {
            "Display works.": [True],
            "Printer needs": [False],
            "Number visible.": [True],
            "Number logged.": [False],
        },
        True,
        True,
    ), (own.inner_text(), screen, paper, printed)


def test_task_signs_leave_quotes_and_lint_intact_and_read_warns_about_open_tasks(
    job, task_sheet, browser_page
):
    # Arrange
    write_case(task_sheet)
    build.run(job, True)
    runner = CliRunner()
    # Act
    lint = runner.invoke(main, ["page", "lint", str(job)])
    verify = runner.invoke(
        main, ["sheet", "verify", str(job / "index.html"), str(job / "src/spec.md")]
    )
    read = runner.invoke(main, ["page", "read", "--strict", str(job)])
    browser_page.goto((job / "index.html").as_uri())
    cells = browser_page.locator("article").first.locator(":scope > div > .cellBody")
    quoted = [cells.nth(i).text_content() for i in range(3)]
    # Assert
    assert (
        lint.exit_code,
        verify.exit_code,
        read.exit_code,
        "Row 1 implementation: contains an open task box." in read.output,
        [cells.nth(i).locator(".taskSign").count() for i in range(3)],
        all(sign in text for sign, text in zip(("- [x]", "- [ ]", "[X]"), quoted)),
    ) == (0, 0, 1, True, [0, 0, 0], True), (
        lint.output,
        verify.output,
        read.output,
        quoted,
    )
