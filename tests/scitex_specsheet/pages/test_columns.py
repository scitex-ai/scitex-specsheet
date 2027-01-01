import re
from html import escape

import pytest
import test_render_agreed

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.columns import configured_columns
from scitex_specsheet.pages.render import outputs


def test_columns_report_all_faults_at_once():
    # Arrange
    case = {
        "columns": [
            {"key": []},
            {"key": "video", "label": ""},
            {"key": "other", "print": "yes"},
        ]
    }
    expected = "\n".join(
        [
            "case.columns[0]: unknown column key []",
            "case.columns[0]: label must be nonempty text",
            "case.columns[0]: print must be true or false",
            "case.columns[1]: video must be last",
            "case.columns[1]: label must be nonempty text",
            "case.columns[1]: print must be true or false",
            "case.columns[2]: unknown column key 'other'",
            "case.columns[2]: label must be nonempty text",
            "case.columns[2]: print must be true or false",
            "case.columns: spec is required",
        ]
    )
    # Act
    # Assert
    with pytest.raises(ValueError, match=re.escape(expected)):
        configured_columns(case)


browser_page = test_render_agreed.browser_page


def choice(key="spec", label="Requirements", printed=True):
    return {"key": key, "label": label, "print": printed}


@pytest.mark.parametrize(
    "columns, error",
    [
        (None, "ordered list"),
        ([choice("unknown")], "unknown"),
        ([choice(), choice()], "duplicate"),
        ([choice("proposal")], "required"),
        ([choice("video"), choice()], "last"),
        ([choice(printed=1)], "true or false"),
        ([choice(label=" ")], "nonempty"),
    ],
)
def test_rejects_invalid_columns(columns, error):
    # Arrange
    case = {"columns": columns}

    # Act
    # Assert
    with pytest.raises(ValueError, match=error):
        configured_columns(case)


def test_project_columns_are_used_as_default(tmp_path):
    # Arrange
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.yaml").write_text(
        "columns:\n  - {key: spec, label: Project heading, print: true}\n"
    )

    # Act
    labels = configured_columns({}, src)

    # Assert
    assert labels[0]["label"] == "Project heading"


def test_case_columns_override_project_columns(tmp_path):
    # Arrange
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.yaml").write_text("columns: pending\n")

    # Act
    columns = configured_columns({"columns": [choice()]}, src)

    # Assert
    assert columns == [choice()]


def sheet():
    return {
        "client": "Example reader",
        "vendor": "Example maker",
        "project": "Garden kiosk",
        "title": "Reading sheet",
        "date": "2030-01-01",
        "video": "demo.mp4",
        "version": "1",
        "rows": [
            {
                "ref": "Test A",
                "group": "Sample",
                "source": "Handbook, p. 1",
                "spec": "The lamp is green.",
                "proposal": "A green lamp.",
                "proposal_source": "Plan, p. 2",
                "implementation": "A lamp was fitted.",
                "capability": "Assembly instructions.",
                "clips": [],
                "checks": ["Check the lamp."],
            }
        ],
    }


@pytest.fixture
def ordered_html():
    case = sheet()
    case["columns"] = [
        choice("implementation", "Work <done>"),
        choice(),
        choice("video", "Recording"),
    ]
    return outputs(case, {})["index.html"].decode()


@pytest.mark.parametrize(
    "key,content,other_text,settings,column_settings,folded",
    [
        ("capability", "Assembly notes.", True, {}, {}, True),
        ("proof", "Assembly notes.", True, {}, {}, True),
        ("proof", {"text": "Assembly notes."}, True, {}, {}, True),
        ("proof", [{"text": "Assembly notes."}], False, {}, {}, False),
        ("proof", "Assembly notes.", True, {"capability_open": True}, {}, False),
        ("proof", "Assembly notes.", False, {"capability_open": False}, {}, True),
        (
            "proof",
            "Assembly notes.",
            False,
            {"capability_open": True},
            {"folded": True},
            True,
        ),
        (
            "proof",
            "Assembly notes.",
            True,
            {"capability_open": False},
            {"folded": False},
            False,
        ),
    ],
)
def test_initial_fold_for_evidence(
    key, content, other_text, settings, column_settings, folded
):
    # Arrange
    case = sheet()
    case.update(settings)
    case["columns"] = [choice(), {**choice(key), **column_settings}]
    case["rows"][0].update(
        {
            "proposal": "Offer" * other_text,
            "implementation": "",
            "checks": [],
            key: content,
        }
    )

    # Act
    html = outputs(case, {})["index.html"].decode()
    heading = re.search(rf'<div data-column="{key}"[^>]*>', html)[0]

    # Assert
    assert ('data-start-folded="left"' in heading) is folded


def test_configured_headings_follow_the_chosen_order(ordered_html):
    # Arrange
    heading = escape("Work <done>")

    # Act
    head = ordered_html.split('<div class="columns">')[1].split("</div></div>")[0]

    # Assert
    assert head.index(heading) < head.index("Requirements")


def test_configured_cells_follow_the_chosen_order(ordered_html):
    # Arrange
    implementation = "A lamp was fitted."

    # Act
    row = ordered_html.split("<article")[1].split("</article>")[0]

    # Assert
    assert row.index(implementation) < row.index("The lamp is green.")


def test_configured_row_omits_the_unselected_proposal(ordered_html):
    # Arrange
    proposal = "A green lamp."

    # Act
    row = ordered_html.split("<article")[1].split("</article>")[0]

    # Assert
    assert proposal not in row


def test_recording_heading_keeps_the_configured_label(ordered_html):
    # Arrange
    label = "Recording"

    # Act
    heading = label + "<button"

    # Assert
    assert heading in ordered_html


@pytest.fixture
def reordered_spec(tmp_path):
    case = sheet()
    case["columns"] = [choice("implementation", "Work"), choice(label="Contract")]
    path = tmp_path / "index.html"
    path.write_bytes(outputs(case, {})["index.html"])
    return path


@pytest.mark.parametrize(
    "field, expected", [(0, "Thelampisgreen."), (1, True), (2, [])]
)
def test_verifier_extracts_reordered_spec_column(reordered_spec, field, expected):
    # Arrange
    from scitex_specsheet.verify import sheet_html

    # Act
    words, labels, findings = sheet_html(reordered_spec)
    fields = (words.text, "Test A" in labels, findings)

    # Assert
    assert fields[field] == expected


def test_capability_can_link_to_a_page_in_supporting_material():
    # Arrange
    case = sheet()
    case["columns"] = [choice(), choice("capability", "Evidence")]
    case["rows"][0]["capability_link"] = {"file": "example.pdf", "page": 3}

    # Act
    html = outputs(case, {})["index.html"].decode()

    # Assert
    assert 'href="src/example.pdf#page=3"' in html


@pytest.fixture
def linked_row(tmp_path):
    (tmp_path / "example.pdf").write_bytes(b"invented")
    row = sheet()["rows"][0]
    row["capability_link"] = {"file": "example.pdf", "page": 3}
    return row, tmp_path


@pytest.mark.parametrize(
    "documents", [None, {}, {"example.pdf": {"cutout": True}}, {"example.pdf": True}]
)
def test_linked_file_without_permission_to_share_is_refused(linked_row, documents):
    from scitex_specsheet.pages.columns import capability_file

    # Arrange
    row, src = linked_row

    # Act
    # Assert
    with pytest.raises(ValueError, match="all of example.pdf.*share: true"):
        capability_file(row, src, documents)


def test_linked_file_with_permission_to_share_is_accepted(linked_row):
    from scitex_specsheet.pages.columns import capability_file

    # Arrange
    row, src = linked_row

    # Act
    name = capability_file(row, src, {"example.pdf": {"share": True}})

    # Assert
    assert name == "example.pdf"


def test_changed_viewer_anchor_stops_the_build():
    from scitex_specsheet.pages.columns import column_viewer
    from scitex_specsheet.pages.render import page_file

    # Arrange
    script = page_file("viewer.js", "en").replace(
        "function glide(i, change)", "function glide(index, change)"
    )

    # Act
    # Assert
    with pytest.raises(ValueError, match="function glide"):
        column_viewer(script.encode(), b"")


@pytest.mark.parametrize(
    "lang,draft,client,expected",
    [
        (
            "en",
            False,
            False,
            "02dd53b20c2390ab019d2ebfe650122c7751fd9be2b07cbda75a010147cd1ec5",
        ),
        (
            "en",
            False,
            True,
            "fc20db0841cf095d15caaab686cde333c85603ed84d29ba387af4ed980b4d51c",
        ),
        (
            "en",
            True,
            False,
            "76acdbaf613dcc6b7f4e9d699a448815ef26b839e02009df20d0fca360489135",
        ),
        (
            "ja",
            False,
            False,
            "c1190e3debcf6a4c27fdeb8f024c91485901027479de27624021c3c74c46fdc3",
        ),
        (
            "ja",
            False,
            True,
            "dc62341fef214dfbb250d77d5b656f70c25b097aa26772f912a502a21da5ec7a",
        ),
        (
            "ja",
            True,
            False,
            "cd50f37095036b698fe66a5ff9158083999e1c5ece752dd4efab395c0426f0d1",
        ),
    ],
)
def test_legacy_viewer_bytes_match_baseline(lang, draft, client, expected):
    # Arrange
    import hashlib

    case = sheet()
    case.update(lang=lang, draft=draft, video="" if draft else case["video"])

    # Act
    files = outputs(case, {}, client=client)
    # Includes the HTML and its versioned viewer assets.
    hashes = {
        key: hashlib.sha256(value).hexdigest() for key, value in sorted(files.items())
    }

    # Assert
    assert hashlib.sha256(repr(hashes).encode()).hexdigest() == expected


@pytest.fixture
def configured_page(tmp_path, browser_page):
    case = sheet()
    browser_page.set_viewport_size({"width": 1_900, "height": 900})
    case["rows"][0]["proof"] = "Assembly report."
    case["columns"] = [
        choice("checks", "Review"),
        choice("capability", "Evidence"),
        choice("spec", "Contract"),
        choice("implementation", "Work"),
        choice("proposal", "Answer"),
        choice("video", "Film"),
    ]
    case["capability_open"] = True
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.emulate_media(reduced_motion="reduce")
    browser_page.goto((tmp_path / "index.html").as_uri())
    return browser_page


@pytest.fixture
def statement_page(tmp_path, browser_page):
    case = sheet()
    case["capability_open"] = True
    case["columns"] = [
        choice(key, key)
        for key in ("spec", "proposal", "implementation", "proof", "checks")
    ]
    case["rows"][0].update(
        proposal=["Show 42.", "See the annex.", "Print a receipt."],
        statements=[2],
        implementation="- [x] Showed 42.\n- [x] Printed a receipt.",
        proof=["Screen record.", "Sample receipt."],
        checks=["Screen checked.", "Receipt checked."],
    )
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.goto((tmp_path / "index.html").as_uri())
    return browser_page


def test_second_promise_aligns_across_the_statement_gap(statement_page):
    # Arrange
    selectors = [
        ".proposalPoints li:nth-child(3)",
        ".own .points li:nth-child(2)",
        ".proofPoints li:nth-child(2)",
        ".checks li:nth-child(2)",
    ]
    # Act
    aligned = statement_page.wait_for_function(
        """selectors => {
            const row = document.querySelector("article[data-statements]");
            const tops = selectors.map(selector => row.querySelector(selector).getBoundingClientRect().top);
            return Math.max(...tops) - Math.min(...tops) < 1;
        }""",
        arg=selectors,
    )
    # Assert
    assert aligned.json_value() is True


def test_print_leaves_three_empty_cells_beside_the_statement(statement_page):
    # Arrange
    statement_page.emulate_media(media="print")
    # Act
    statement_page.evaluate('dispatchEvent(new Event("beforeprint"))')
    cells = (
        statement_page.locator(".columnPrint .proofPrint tr")
        .nth(2)
        .locator("td")
        .all_inner_texts()
    )
    # Assert
    assert cells == ["See the annex.", "", "", ""]


@pytest.mark.parametrize(
    "key", ["checks", "capability", "spec", "implementation", "proposal"]
)
def test_mouse_can_fold_any_configured_text_column(configured_page, key):
    # Arrange
    header = configured_page.locator(f'.columns > [data-column="{key}"]')

    # Act
    header.locator("[data-side=left]").click()

    # Assert
    assert header.locator(".reopen").is_visible()


def test_keyboard_folding_focuses_the_reopen_control(configured_page):
    # Arrange
    header = configured_page.locator('.columns > [data-column="spec"]')

    # Act
    header.locator("[data-side=left]").press("Enter")

    # Assert
    assert header.locator(".reopen").evaluate(
        "(button) => button === document.activeElement"
    )


def test_right_fold_follows_left_in_tab_order(configured_page):
    # Arrange
    header = configured_page.locator('.columns [data-column="spec"]')
    header.locator("[data-side=left]").focus()

    # Act
    configured_page.keyboard.press("Tab")
    label = configured_page.locator(":focus").get_attribute("aria-label")

    # Assert
    assert label == "Fold Contract to the right"


@pytest.mark.parametrize(
    "media,selector", [("screen", "article .proof"), ("print", ".columnPrint .proof")]
)
def test_no_line_above_proof(configured_page, media, selector):
    # Arrange
    configured_page.emulate_media(media=media)
    configured_page.evaluate('dispatchEvent(new Event("beforeprint"))')

    # Act
    border = configured_page.locator(selector).evaluate(
        "proof => getComputedStyle(proof).borderTopWidth"
    )

    # Assert
    assert border == "0px"


def test_right_fold_remembers_its_direction(configured_page):
    # Arrange
    header = configured_page.locator('.columns [data-column="spec"]')
    right = header.get_by_role("button", name="Fold Contract to the right")

    # Act
    right.click()
    configured_page.reload()
    direction = configured_page.evaluate(
        'JSON.parse(localStorage.getItem("specsheet-folds:" + location.pathname)).spec'
    )

    # Assert
    assert direction == "right"


def test_keyboard_reopening_focuses_the_fold_control(configured_page):
    # Arrange
    header = configured_page.locator('.columns > [data-column="spec"]')
    fold = header.locator("[data-side=left]")
    fold.press("Enter")

    # Act
    header.locator(".reopen").press("Space")

    # Assert
    assert fold.evaluate("(button) => button === document.activeElement")


def test_folded_columns_stay_folded_after_reloading(configured_page):
    # Arrange
    header = configured_page.locator('.columns > [data-column="checks"]')
    header.locator("[data-side=left]").click()

    # Act
    configured_page.reload()

    # Assert
    assert header.locator(".reopen").is_visible()


@pytest.fixture
def closed_video(configured_page):
    configured_page.locator(".videoHead [data-fold]").click()
    configured_page.reload()
    return configured_page


def test_video_fold_stays_closed_after_reloading(closed_video):
    # Arrange
    selector = "aside"

    # Act
    panel = closed_video.locator(selector)

    # Assert
    assert panel.is_hidden()


def test_folded_video_keeps_its_reopen_label(closed_video):
    # Arrange
    selector = "#right button"

    # Act
    button = closed_video.locator(selector)

    # Assert
    assert button.inner_text() == "Film"


@pytest.fixture
def print_case(tmp_path, browser_page):
    case = sheet()
    case["columns"] = [
        choice("implementation", "Work notes", False),
        choice("spec", "Contract clause"),
        choice("proposal", "Offer detail"),
        choice("checks", "Review list", False),
    ]
    case["rows"] = [
        dict(
            case["rows"][0],
            ref=f"Clause {n:02d}",
            source="manual.pdf",
            spec=f"Start clause {n:02d}.\n"
            + "The table lamp is green.\n" * 7
            + f"End clause {n:02d}.",
        )
        for n in range(1, 19)
    ]
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.emulate_media(reduced_motion="reduce")
    browser_page.goto((tmp_path / "index.html").as_uri())
    browser_page.locator('.columns > [data-column="proposal"] [data-side=left]').click()
    browser_page.locator('.columns > [data-column="checks"] [data-side=left]').click()
    return browser_page.pdf(prefer_css_page_size=True, print_background=True)


@pytest.fixture
def print_document(print_case):
    with load_pymupdf().open(stream=print_case) as document:
        yield document


@pytest.fixture
def printed_text(print_document):
    return "\n".join(page.get_text() for page in print_document)


@pytest.mark.parametrize(
    "notice",
    ["Work notes (left out)", "Offer detail (folded)", "Review list (left out)"],
)
def test_print_has_one_notice_per_missing_column(printed_text, notice):
    # Arrange
    expected = 1

    # Act
    count = printed_text.count(notice)

    # Assert
    assert count == expected


@pytest.mark.parametrize(
    "words", ["A lamp was fitted.", "A green lamp.", "Check the lamp."]
)
def test_print_omits_content_of_missing_columns(printed_text, words):
    # Arrange
    expected = False

    # Act
    present = words in printed_text

    # Assert
    assert present is expected


def test_configured_print_spans_multiple_pages(print_document):
    # Arrange
    minimum = 2

    # Act
    count = len(print_document)

    # Assert
    assert count >= minimum


def test_print_uses_a4_landscape_on_every_page(print_document):
    # Arrange
    expected = (842, 595)

    # Act
    sizes = {
        (round(page.rect.width), round(page.rect.height)) for page in print_document
    }

    # Assert
    assert sizes == {expected}


def test_print_repeats_the_chosen_header(print_document):
    # Arrange
    label = "Contract clause"

    # Act
    hits = [page.search_for(label) for page in print_document]

    # Assert
    assert all(hits)


def test_print_keeps_words_within_the_margins(print_document):
    # Arrange
    pymupdf = load_pymupdf()

    # Act
    inside = [
        (page.rect + (27, 27, -27, -27)).contains(pymupdf.Rect(word[:4]))
        for page in print_document
        for word in page.get_text("words")
    ]

    # Assert
    assert all(inside)


def test_print_uses_at_least_eight_point_text(print_document):
    # Arrange
    minimum = 7.99

    # Act
    sizes = [
        span["size"]
        for page in print_document
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
    ]

    # Assert
    assert min(sizes) >= minimum


@pytest.mark.parametrize("number", range(1, 19))
def test_print_keeps_each_row_on_one_page(print_document, number):
    # Arrange
    start, end = f"Start clause {number:02d}.", f"End clause {number:02d}."

    # Act
    count = sum(
        bool(page.search_for(start)) and bool(page.search_for(end))
        for page in print_document
    )

    # Assert
    assert count == 1


def test_printed_source_and_row_number_have_separate_lines(print_case):
    # Arrange
    pymupdf = load_pymupdf()

    # Act
    with pymupdf.open(stream=print_case) as document:
        text = document[0].get_text()

    # Assert
    assert "manual.pdf\nClause 01" in text


@pytest.mark.parametrize(
    "settings,heading_count",
    [
        ({}, 1),
        ({"columns": [choice(), choice("proof", "Proof")]}, 0),
    ],
)
@pytest.mark.parametrize("proof", ["Display log", {"text": "Display log"}])
def test_whole_row_proof_heading_appears_only_without_proof_column(
    settings, heading_count, proof
):
    # Arrange
    case = sheet()
    case.update(settings)
    case["rows"][0]["proof"] = proof

    # Act
    html = outputs(case, {})["index.html"].decode()

    # Assert
    assert (
        html.count('<section class="proof"><h4>Proof</h4>'),
        "Display log" in html,
    ) == (heading_count, True)


def test_row_key_stays_the_same_across_clips_and_builds():
    # Arrange
    case = sheet()
    row = case["rows"][0]
    row["clips"] = [
        {"id": "a", "start": 0, "title": "First"},
        {"id": "b", "start": 1, "title": "Second"},
    ]
    case["order"] = "video"
    before = outputs(case, {})["index.html"].decode()
    row["implementation"] = "The lamp was replaced."
    row["clips"][0]["start"] = 2

    # Act
    after = outputs(case, {})["index.html"].decode()
    keys = [
        re.findall(r'<article[^>]+\bdata-row="([^"]+)"', html)
        for html in (before, after)
    ]

    # Assert
    assert len(keys[0]) == 2 and len(set(keys[0])) == 1 and keys[0] == keys[1]


def test_japanese_column_defaults():
    # Arrange
    case = {
        "lang": "ja",
        "columns": [
            choice(),
            {"key": "proof", "print": True},
            {"key": "implementation", "print": True},
        ],
    }

    # Act
    names = [column["label"] for column in configured_columns(case)]

    # Assert
    assert names == ["Requirements", "技術裏付け等", "実装等"]


@pytest.mark.parametrize("width", [1_440, 1_280, 390])
def test_japanese_heading_stays_within_its_column(tmp_path, browser_page, width):
    # Arrange
    case = sheet()
    case["lang"] = "ja"
    case["capability_open"] = True
    case["columns"] = [
        choice("spec", "仕様"),
        choice("proposal", "提案"),
        choice("capability", "機能"),
        choice("implementation", "実装等"),
        choice("proof", "技術裏付け等"),
        choice("checks", "確認事項"),
    ]
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.set_viewport_size({"width": width, "height": 850})
    browser_page.goto((tmp_path / "index.html").as_uri())
    heading = browser_page.locator('.columns [data-column="proof"]')
    heading.scroll_into_view_if_needed()

    # Act
    readable = heading.evaluate("""cell => {
      const label = cell.querySelector(".label");
      const name = label.lastElementChild;
      const range = document.createRange();
      range.selectNodeContents(name);
      const area = cell.getBoundingClientRect();
      const controls = [...cell.querySelectorAll("[data-fold]")]
        .filter(button => getComputedStyle(button).opacity !== "0")
        .map(button => button.getBoundingClientRect());
      return !label.classList.contains("iconOnly") &&
        Array.from(range.getClientRects()).every(rect =>
          rect.left >= area.left - 1 && rect.right <= area.right + 1 &&
          controls.every(button => rect.right <= button.left + 1 || rect.left >= button.right - 1));
    }""")
    browser_page.screenshot(path=str(tmp_path / f"column-heading-{width}.png"))

    # Assert
    assert readable


def test_renamed_column_still_reads_saved_implementation(tmp_path, browser_page):
    # Arrange
    case = sheet()
    case["lang"] = "ja"
    row = re.search(
        r'<article .*?data-row="([^"]+)"', outputs(case, {})["index.html"].decode()
    )[1]
    old_record = {
        "kind": "text",
        "row": row,
        "from": "A lamp was fitted.",
        "text": "The green lamp was tested.",
        "date": "2030-01-01T00:00:00Z",
        "party": "vendor",
    }
    for name, data in outputs(case, {}, saved=[old_record]).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)

    # Act
    browser_page.goto((tmp_path / "index.html").as_uri())
    result = (
        browser_page.locator("nav button", has_text="実装等").count(),
        browser_page.locator("article .own").inner_text(),
    )

    # Assert
    assert result == (1, "The green lamp was tested.")


@pytest.mark.parametrize("width", [1_280, 1_600, 1_920])
@pytest.mark.parametrize("video_open", [False, True])
@pytest.mark.parametrize(
    "lang,title",
    [
        ("en", "Specification for the accessibility of the public information display"),
        ("ja", "窓口の案内画面を使う人のための仕様書と表示項目の確認事項"),
    ],
)
def test_a_narrow_heading_hides_arrows_then_truncates_on_one_line(
    tmp_path, browser_page, width, video_open, lang, title
):
    # Arrange
    case = sheet()
    case["lang"] = lang
    case["video"] = "demo.mp4" if video_open else ""
    case["capability_open"] = True
    case["columns"] = [
        choice("spec", title),
        choice("proposal", "Proposal"),
        choice("implementation", "Work"),
        choice("proof", "Evidence"),
        choice("checks", "Checks"),
    ] + ([choice("video", "Film")] if video_open else [])
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.set_viewport_size({"width": width, "height": 850})
    browser_page.goto((tmp_path / "index.html").as_uri())
    heading = browser_page.locator(".columns [data-column=spec]")

    # Act
    browser_page.wait_for_function(
        'document.querySelector(".columns [data-column=spec]").classList.contains("titleTight")'
    )
    measurements = heading.evaluate('''cell => {
        const label = cell.querySelector(".label");
        const name = label.lastElementChild;
        const style = getComputedStyle(name);
        const arrows = [...cell.querySelectorAll("[data-fold]")];
        return [
          label.title,
          name.scrollWidth > name.clientWidth && style.textOverflow === "ellipsis",
          name.clientHeight <= Math.ceil(parseFloat(style.lineHeight)),
          arrows.map(button => getComputedStyle(button).opacity),
          arrows.map(button => button.tabIndex),
        ];
    }''')
    browser_page.screenshot(path=str(tmp_path / "narrow-heading.png"))

    # Assert
    assert measurements == [title, True, True, ["0", "0"], [0, 0]]


@pytest.mark.parametrize("proof_folded", [True, False])
def test_open_video_leaves_confirmation_heading_and_controls_visible(
    tmp_path, browser_page, proof_folded
):
    # Arrange
    case = sheet()
    case["lang"] = "en"
    case["video"] = "demo.mp4"
    case["columns"] = [
        choice("spec", "Specification"),
        choice("proposal", "Proposal"),
        {**choice("proof", "Evidence"), "folded": proof_folded},
        choice("implementation", "Implementation"),
        choice("checks", "Confirmation"),
        choice("video", "Video"),
    ]
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.set_viewport_size({"width": 1_500, "height": 770})

    # Act
    browser_page.goto((tmp_path / "index.html").as_uri())
    browser_page.evaluate("document.fonts.ready.then(() => true)")
    visible = browser_page.locator(".columns [data-column=checks]").evaluate("""cell => {
        const label = cell.querySelector(".label");
        const name = label.lastElementChild;
        const film = document.querySelector("aside").getBoundingClientRect();
        const box = name.getBoundingClientRect();
        const arrows = [...cell.querySelectorAll("[data-fold]")];
        return [
          label.title,
          box.right <= film.left && box.width > 0,
          name.scrollWidth <= name.clientWidth || getComputedStyle(name).textOverflow === "ellipsis",
          ...arrows.map(button => {
            const rect = button.getBoundingClientRect();
            return document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2) === button;
          }),
        ];
    }""")
    browser_page.screenshot(path=str(tmp_path / "confirmation-heading.png"))

    # Assert
    assert visible == ["Confirmation", True, True, True, True]


@pytest.mark.parametrize(
    "work,proof,line",
    [
        ("Shown.", "Seen.", "p"),
        ("- [x] Shown.", "- [x] Seen.", ".points > li"),
    ],
)
def test_first_line_of_evidence_aligns_with_work_and_ticks(
    tmp_path, browser_page, work, proof, line
):
    # Arrange
    case = sheet()
    case["capability_open"] = True
    case["columns"] = [
        choice(key, key) for key in ("spec", "proposal", "implementation", "proof", "checks")
    ]
    case["rows"][0].update(implementation=work, proof=proof)
    for name, data in outputs(case, {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.goto((tmp_path / "index.html").as_uri())
    row = browser_page.locator("article").first
    selectors = [
        "[data-column=spec] .cellBody",
        "[data-column=proposal] .cellBody > p",
        f"[data-column=implementation] .cellBody {line}",
        f"[data-column=proof] .cellBody {line}",
        ".checks li:first-child label span",
    ]

    # Act
    spread = row.evaluate('''(row, selectors) => {
        const tops = selectors.map(selector => {
          const element = row.querySelector(selector);
          const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
          let text;
          while ((text = walker.nextNode()) && !text.textContent.trim()) {}
          const range = document.createRange();
          range.selectNodeContents(text);
          return range.getClientRects()[0].top;
        });
        return Math.max(...tops) - Math.min(...tops);
    }''', selectors)
    browser_page.screenshot(path=str(tmp_path / "aligned-proof.png"))

    # Assert
    assert spread <= 1
