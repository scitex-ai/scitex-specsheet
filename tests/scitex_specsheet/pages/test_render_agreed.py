"""Agreement text must never be read as original specification text."""

import json
import os
from operator import delitem, setitem
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_build import job

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build
from scitex_specsheet.pages.render import outputs

DECIDED = "Display a larger queue number."
PROPOSED = "Display a flashing border."
STANDALONE = "Add a receipt bin."


def agreement(text=DECIDED, **overrides):
    return {
        "kind": "adjusted",
        "state": "decided",
        "date": "2030-01-02",
        "where": "Mail",
        "text": text,
        "implementation": "Increase the font size.",
        "clips": [],
        **overrides,
    }


@pytest.fixture
def draft(job):
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["version"] = "version v1.0 2030-01-01 09:00"
    case["rows"][0]["agreed"] = [
        agreement(),
        agreement(PROPOSED, state="proposed", kind="settled", date="", where=""),
    ]
    case["agreed"] = [agreement(STANDALONE, kind="added")]
    (job / "src/spec.md").write_text(
        "\n".join(row["spec"] for row in case["rows"]), encoding="utf-8"
    )
    return path, case


def write_case(draft):
    path, case = draft
    path.write_text(json.dumps(case), encoding="utf-8")


@pytest.fixture
def browser_page():
    playwright = pytest.importorskip("playwright.sync_api")
    executable = os.environ.get("SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE") or shutil.which(
        "chromium"
    )
    with playwright.sync_playwright() as manager:
        executable = executable or manager.chromium.executable_path
        if not Path(executable).is_file():
            pytest.skip("Chromium is required for printing and filter checks")
        browser = manager.chromium.launch(
            executable_path=executable, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context()
        try:
            yield context.new_page()
        finally:
            context.close()
            browser.close()


def verify_sheet(folder, sheet):
    return CliRunner().invoke(
        main, ["sheet", "verify", str(sheet), str(folder / "src/spec.md")]
    )


def print_text(page, path):
    import pymupdf

    page.pdf(path=str(path), prefer_css_page_size=True, print_background=True)
    with pymupdf.open(path) as document:
        return "\n".join(p.get_text() for p in document)


def test_agreed_page_passes_as_html_and_printed_pdf(job, draft, browser_page):
    # Arrange
    write_case(draft)
    build.run(job, True)
    html = job / "index.html"
    browser_page.goto(html.as_uri())
    first_row = browser_page.locator("article").first
    band = first_row.locator("xpath=following-sibling::*[1]")
    pdf = job / "sheet.pdf"
    # Act
    printed = print_text(browser_page, pdf)
    results = [verify_sheet(job, sheet) for sheet in (html, pdf)]
    # Assert
    assert (
        not first_row.get_by_text(DECIDED).count()
        and band.get_by_text(DECIDED).is_visible()
        and all(text in printed for text in (DECIDED, PROPOSED, STANDALONE))
        and all(
            result.exit_code == 0 and "PASS:" in result.output for result in results
        )
    ), [result.output for result in results]


@pytest.fixture(params=["agreement in quote", "changed quote"])
def edited_quote(job, draft, request):
    write_case(draft)
    build.run(job, True)
    html = job / "index.html"
    content = html.read_text(encoding="utf-8")
    spec = draft[1]["rows"][0]["spec"]
    replacements = {
        "agreement in quote": spec + " " + DECIDED,
        "changed quote": spec.replace("show", "hide"),
    }
    replacement = replacements[request.param]
    html.write_text(
        content.replace(f"<p>{spec}</p>", f"<p>{replacement}</p>", 1),
        encoding="utf-8",
    )
    return html


def test_html_original_quote_verification_still_detects_edits(job, edited_quote):
    # Arrange
    html = edited_quote
    # Act
    result = verify_sheet(job, html)
    # Assert
    assert result.exit_code == 1 and "FAIL:" in result.output, result.output


def test_printed_original_quote_verification_still_detects_edits(
    job, edited_quote, browser_page
):
    # Arrange
    browser_page.goto(edited_quote.as_uri())
    sheet = job / "changed.pdf"
    print_text(browser_page, sheet)
    # Act
    result = verify_sheet(job, sheet)
    # Assert
    assert result.exit_code == 1 and "FAIL:" in result.output, result.output


@pytest.mark.parametrize(
    "change, field, values",
    [
        (delitem, "date", ()),
        (delitem, "where", ()),
        (setitem, "kind", ("unknown",)),
        (setitem, "state", ("unknown",)),
    ],
    ids=["missing-date", "missing-where", "invalid-kind", "invalid-state"],
)
@pytest.mark.parametrize("standalone", [False, True])
def test_invalid_agreement_stops_build(job, draft, change, field, values, standalone):
    # Arrange
    path, case = draft
    entries = case["agreed"] if standalone else case["rows"][0]["agreed"]
    change(entries[0], field, *values)
    write_case((path, case))
    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])
    # Assert
    assert (
        result.exit_code == 1 and "agreed" in result.output and field in result.output
    )


AGREED_VISIBLE = (
    DECIDED,
    STANDALONE,
    "The larger font was checked.",
    "Measure the font",
)


def open_agreed_proof(job, draft, browser_page, language):
    path, case = draft
    case["lang"] = language
    case["rows"][0]["proof"] = "The original display was checked."
    case["rows"][0]["agreed"][0]["proof"] = {
        "text": "The larger font was checked.",
        "clips": [{"id": "proof-clip", "start": 1, "title": "Measure the font"}],
    }
    write_case((path, case))
    build.run(job, True)
    browser_page.goto((job / "index.html").as_uri())


@pytest.mark.parametrize(
    "language,decided,proposed,filter_label,proof_label",
    [
        ("en", "Agreed in talks", "Proposed", "Agreed items only", "Proof"),
        ("ja", "協議で決定", "提案中", "協議で決まった事だけ", "証拠"),
    ],
)
def test_agreed_only_view_filters_rows_and_finder(
    job, draft, browser_page, language, decided, proposed, filter_label, proof_label
):
    # Arrange
    open_agreed_proof(job, draft, browser_page, language)
    proposal = browser_page.get_by_text(PROPOSED, exact=True)
    band = proposal.locator("../..")
    before = (
        band.get_by_text(proposed, exact=True).count(),
        band.get_by_text(decided, exact=True).count(),
        browser_page.get_by_text(proof_label, exact=True).count(),
        browser_page.get_by_text("The original display was checked.").count(),
    )
    toggle = browser_page.get_by_role("checkbox", name=filter_label)
    # Act
    toggle.check()
    browser_page.keyboard.press("Control+k")
    finder_hidden = not browser_page.locator("#finder").is_visible()
    browser_page.keyboard.press("Escape")
    visible = [
        browser_page.locator(".table").get_by_text(text).is_visible()
        for text in AGREED_VISIBLE
    ]
    filtered = (
        not proposal.is_visible()
        and not browser_page.locator("article").first.is_visible()
    )
    toggle.uncheck()
    # Assert
    assert (before, visible, filtered, finder_hidden, proposal.is_visible()) == (
        (1, 0, 2, 1),
        [True] * 4,
        True,
        True,
        True,
    )


def test_agreed_only_print_contains_only_decided_text_and_proof(
    job, draft, browser_page
):
    # Arrange
    open_agreed_proof(job, draft, browser_page, "en")
    browser_page.get_by_role("checkbox", name="Agreed items only").check()
    excluded = (
        PROPOSED,
        "The kiosk shall show",
        "The original display was checked.",
        "The specification column is the whole original",
    )
    # Act
    printed = print_text(browser_page, job / "agreed.pdf")
    # Assert
    assert all(text in printed for text in AGREED_VISIBLE) and not any(
        text in printed for text in excluded
    ), printed


def test_sample_without_agreements_has_no_agreement_controls_or_styles():
    # Arrange
    sample = Path(__file__).resolve().parents[3] / "examples/sample_project"
    case = json.loads((sample / ".scitex/specsheet/case.json").read_bytes())
    case.pop("agreed", None)
    for row in case["rows"]:
        row.pop("agreed", None)
        row.pop("proof", None)
        # The historical sample showed the clause numbers only in the headings.
        row["spec"] = row["spec"].removeprefix(row["ref"] + " ")
    # Act
    files = outputs(case, {"demo.mp4": 25})
    # Assert
    assert (
        "src/agreed.css" not in files
        and b'id="agreedOnly"' not in files["index.html"]
        and b'class="agreementGroup"' not in files["index.html"]
    )


def open_toolbar(job, draft, page, width, language):
    path, case = draft
    case.update(
        lang=language,
        client="Example Library and Learning Centre",
        vendor="Sample Equipment and Design Studio",
        title="Queue display and receipt printer acceptance",
    )
    check = {"en": "Read the result.", "ja": "表示を確認した"}[language]
    for row in case["rows"]:
        row["checks"] = [check]
    write_case((path, case))
    build.run(job, True)
    page.set_viewport_size({"width": width, "height": 850})
    page.goto((job / "index.html").as_uri())


@pytest.mark.parametrize("width", [1_500, 1_280, 390])
@pytest.mark.parametrize("language", ["en", "ja"])
def test_toolbar_and_video_heading_at_each_width(
    job, draft, browser_page, width, language
):
    # Arrange
    open_toolbar(job, draft, browser_page, width, language)
    page = browser_page
    toggle = page.locator("#agreedOnly")
    labels = {
        "en": ["Search", "Import", "Export", "Note", "Print"],
        "ja": ["検索", "インポート", "エクスポート", "メモ", "印刷用"],
    }[language]
    controls = [
        page.locator("#" + name)
        for name in ("find", "pasteChecks", "shareChecks", "memo", "print")
    ]
    memo = controls[3]
    problems = []
    # Act
    for agreed in (False, True):
        toggle.set_checked(agreed)
        page.evaluate(
            "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        sizes = []
        for button, label in zip(controls, labels, strict=True):
            box = button.bounding_box()
            if (
                not box
                or box["width"] != box["height"]
                or box["width"] < (44 if width == 390 else 36)
            ):
                problems.append((agreed, label, box))
            else:
                sizes.append(box["width"])
            if (
                button.inner_text().strip()
                or button.locator("svg[aria-hidden=true]").count() != 1
                or button.get_attribute("aria-label") != label
                or not (button.get_attribute("title") or "").startswith(label)
            ):
                problems.append((agreed, label, "icon or accessible name"))
        if len(set(sizes)) != 1:
            problems.append((agreed, "button sizes", sizes))
        if "Ctrl+K" not in controls[0].get_attribute("title"):
            problems.append((agreed, "search tooltip"))

        if width > 390:
            clipped = page.locator(
                "header h1, header .party label, .agreementToggle"
            ).evaluate_all(
                """elements => elements.filter(el => {
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    const bounds = el.getBoundingClientRect();
                    return [...range.getClientRects()].some(rect =>
                        rect.left < bounds.left - 1 || rect.right > bounds.right + 1 ||
                        rect.top < bounds.top - 1 || rect.bottom > bounds.bottom + 1);
                }).map(el => el.textContent.trim())"""
            )
            if clipped or page.locator(".agreementToggle").evaluate(
                """el => el.getBoundingClientRect().height >
                    parseFloat(getComputedStyle(el).lineHeight) + 1"""
            ):
                problems.append((agreed, "header text cut or wrapped", clipped))
        if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
            problems.append((agreed, "page overflow"))

        heading = page.locator(".videoHead")
        visible_heading = heading.evaluate("""el => {
                const head = el.getBoundingClientRect();
                const label = el.querySelector('.label').getBoundingClientRect();
                return label.height > 0 && label.top >= head.top && label.bottom <= head.bottom;
            }""")
        if not visible_heading:
            problems.append((agreed, "clipped video heading"))
        if memo.get_attribute("aria-pressed") != "false":
            problems.append((agreed, "memo idle state"))
        page.screenshot(path=job / f"toolbar-{language}-{width}-{agreed}.png")
        idle_color = memo.evaluate("el => getComputedStyle(el).backgroundColor")
        page.keyboard.press("Control+m")
        memo_state = (
            page.locator("#entry").evaluate("el => el === document.activeElement"),
            memo.get_attribute("aria-pressed"),
            memo.evaluate("el => getComputedStyle(el).backgroundColor") != idle_color,
        )
        if memo_state != (True, "true", True):
            problems.append((agreed, "memo active state", memo_state))
        toggle.focus()
        if memo.get_attribute("aria-pressed") != "false":
            problems.append((agreed, "memo did not reset when focus left"))
    # Assert
    assert not problems, problems


@pytest.mark.parametrize("width", [1_500, 1_280, 390])
@pytest.mark.parametrize("language", ["en", "ja"])
def test_toolbar_buttons_and_shortcuts_open_the_expected_controls(
    job, draft, browser_page, width, language
):
    # Arrange
    open_toolbar(job, draft, browser_page, width, language)
    page = browser_page
    reveals = (
        (lambda: page.locator("#find").click(), "#finder"),
        (lambda: page.keyboard.press("Control+k"), "#finder"),
        (lambda: page.locator("#pasteChecks").click(), "#checkPaste"),
        (lambda: page.locator("#shareChecks").click(), "#checkShare"),
    )
    page.evaluate(
        """() => window.addEventListener(
            "beforeprint", () => { document.body.dataset.printRequested = "yes"; },
            {once: true}
        )"""
    )
    # Act
    opened = []
    for trigger, selector in reveals:
        trigger()
        opened.append(page.locator(selector).is_visible())
        page.keyboard.press("Escape")
    page.locator("#print").click()
    printed = page.locator("body").get_attribute("data-print-requested")
    # Assert
    assert (opened, printed) == ([True] * 4, "yes")


def test_portrait_proof_prints_with_caption_on_one_page(job, draft, browser_page):
    # Arrange
    import pymupdf

    picture = job / "src/receipt.svg"
    picture.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="160">'
        '<rect width="100" height="160"/></svg>',
        encoding="utf-8",
    )
    draft[1]["rows"][0]["agreed"][0]["proof"] = "![Receipt proof](src/receipt.svg)"
    write_case(draft)
    build.run(job, True)
    browser_page.goto((job / "index.html").as_uri())
    browser_page.get_by_role("checkbox", name="Agreed items only").check()
    browser_page.locator(".proof img").evaluate("(image) => image.decode()")
    # Act
    pdf = browser_page.pdf(prefer_css_page_size=True, print_background=True)
    with pymupdf.open(stream=pdf) as document:
        result = (
            len(document),
            "Receipt proof" in document[0].get_text(),
            len(document[0].get_image_info()) > 0 or bool(document[0].get_drawings()),
        )
    # Assert
    assert result == (1, True, True)


LONG_PROJECT = {
    "client": "見本市立中央図書館情報サービス課",
    "vendor": "見本製作所システム開発株式会社",
    "project": "受付番号発行機および窓口案内表示装置の更新にともなう設計・製作・設置・調整一式",
    "date": "2030年1月15日 第2回読み合わせ",
}


@pytest.mark.parametrize("width", [1_060, 1_280, 1_500, 1_920])
@pytest.mark.parametrize(
    "language, project_fields, long_names",
    [
        pytest.param("en", {}, False, id="en-short"),
        pytest.param(
            "ja",
            {
                "client": "見本図書館",
                "vendor": "見本製作所",
                "project": "受付番号発行機",
            },
            False,
            id="ja-short",
        ),
        pytest.param("en", LONG_PROJECT, True, id="en-long"),
        pytest.param("ja", LONG_PROJECT, True, id="ja-long"),
    ],
)
def test_desktop_header_fits_without_losing_names(
    job, draft, browser_page, width, language, project_fields, long_names
):
    # Arrange
    path, case = draft
    case.update(lang=language, **project_fields)
    check = {"en": "Read the result.", "ja": "表示を確認した"}[language]
    for row in case["rows"]:
        row["checks"] = [check]
    write_case((path, case))
    build.run(job, True)
    page = browser_page
    page.set_viewport_size({"width": width, "height": 850})
    page.goto((job / "index.html").as_uri())
    # Act
    problems = []
    for agreed in (False, True):
        page.locator("#agreedOnly").set_checked(agreed)
        page.evaluate("document.fonts.ready")
        state = page.locator("header").evaluate("""header => {
                const read = selector => {
                    const el = header.querySelector(selector);
                    const box = el.getBoundingClientRect();
                    const text = document.createRange();
                    text.selectNodeContents(el);
                    const lines = [...text.getClientRects()].filter(r => r.width > 0);
                    const tops = lines.map(r => r.top);
                    const lineHeight = parseFloat(getComputedStyle(el).lineHeight);
                    return {
                        top: box.top, bottom: box.bottom, width: box.width,
                        text: el.textContent.trim(),
                        title: el.closest('[title]')?.title,
                        whole: lines.length > 0 && lines.every(r =>
                            r.left >= box.left - 1 && r.right <= box.right + 1),
                        single: lines.length > 0 && Math.max(...tops) - Math.min(...tops) < lineHeight / 2,
                    };
                };
                return {
                    height: header.getBoundingClientRect().height,
                    overflow: document.documentElement.scrollWidth > innerWidth,
                    title: read('h1'),
                    actions: read('.agreementToggle'),
                    project: read('.under small'),
                    version: read('.version'),
                    date: read('.date'),
                    party: read('.party'),
                    labels: ['client', 'vendor'].map(side =>
                        read('.party label:has([value=' + side + ']) span')),
                    name: read('.markName'),
                    buttons: [...header.querySelectorAll('.sheetButtons button')]
                        .map(b => [b.offsetWidth, b.offsetHeight]),
                };
            }""")
        if state["height"] > (100 if long_names else 74) or state["overflow"]:
            problems.append((agreed, "header size", state["height"], state["overflow"]))
        for field in ("title", "version", "actions"):
            if not (state[field]["whole"] and state[field]["single"]):
                problems.append((agreed, field, state[field]))
        if any(
            name not in state["title"]["text"]
            for name in (case["client"], case["vendor"])
        ):
            problems.append((agreed, "missing title name", state["title"]))
        if state["date"]["width"] and not (
            state["date"]["whole"] and state["date"]["single"]
        ):
            problems.append((agreed, "cut date", state["date"]))
        if not state["project"]["single"] or case["project"] not in (
            state["project"]["title"] or ""
        ):
            problems.append((agreed, "project line or tooltip", state["project"]))
        for side, label in zip(("client", "vendor"), state["labels"], strict=True):
            if not label["whole"] and (
                label["title"] != case[side] or state["date"]["width"]
            ):
                problems.append(
                    (agreed, "selector name cut early or without tooltip", label)
                )
        if state["buttons"] != [[36, 36]] * 5:
            problems.append((agreed, "button sizes", state["buttons"]))
        primary = [state[field] for field in ("title", "actions")]
        details = [
            state[field]
            for field in ("project", "version", "date", "party", "name")
            if state[field]["width"]
        ]
        if max(el["top"] for el in primary) >= min(el["bottom"] for el in primary):
            problems.append((agreed, "title and actions on different rows", primary))
        if (long_names and width <= 1_500) or any(
            el["top"] >= min(item["bottom"] for item in primary) for el in details
        ):
            if max(el["bottom"] for el in primary) > min(el["top"] for el in details):
                problems.append((agreed, "primary and detail rows overlap", state))
            if max(el["top"] for el in details) >= min(el["bottom"] for el in details):
                problems.append((agreed, "details wrap across rows", state))
    page.screenshot(path=job / f"desktop-{language}-{width}-{long_names}.png")
    # Assert
    assert not problems, problems


@pytest.fixture
def narrow_desktop_header(job, draft, browser_page):
    path, case = draft
    case.update(
        client="Example Library of Desk Services " * 2,
        vendor="Sample Maker of Information Kiosks " * 2,
        date="2030年1月15日 第2回読み合わせ " * 6,
    )
    write_case((path, case))
    build.run(job, True)
    page = browser_page
    page.set_viewport_size({"width": 1_060, "height": 850})
    page.goto((job / "index.html").as_uri())
    return page, case


def test_desktop_header_hides_date_before_shortening_selector(narrow_desktop_header):
    # Arrange
    page, case = narrow_desktop_header
    header = page.locator("header")
    names = header.locator(".party label span")
    # Act
    short = names.evaluate_all(
        "names => names.some(el => el.scrollWidth > el.clientWidth)"
    )
    tooltips = [
        label.get_attribute("title") for label in header.locator(".party label").all()
    ]
    # Assert
    assert (
        short
        and not header.locator(".date").is_visible()
        and header.bounding_box()["height"] <= 100
        and tooltips == [case["client"], case["vendor"]]
    )


def test_desktop_header_stays_compact_while_search_filter_is_active(
    narrow_desktop_header,
):
    # Arrange
    page, _ = narrow_desktop_header
    header = page.locator("header")
    filtered = page.locator("#filtered")
    page.locator("#find").click()
    page.locator("#query").fill("The kiosk shall show the queue number")
    # Act
    page.locator("#only").click()
    visible = filtered.is_visible()
    compact = header.bounding_box()["height"] <= 100
    fits_page = page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    filtered.click()
    # Assert
    assert (visible, compact, fits_page, filtered.is_visible()) == (
        True,
        True,
        True,
        False,
    )


def test_desktop_selector_expands_labels_after_widening_window(narrow_desktop_header):
    # Arrange
    page, _ = narrow_desktop_header
    # Act
    page.set_viewport_size({"width": 1_920, "height": 850})
    fits = """() => [...document.querySelectorAll('header .party label span')]
        .every(el => el.scrollWidth <= el.clientWidth)"""
    page.wait_for_function(fits)
    # Assert
    assert page.evaluate(fits)
