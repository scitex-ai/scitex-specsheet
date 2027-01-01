"""Excerpt lookup and rendering against invented PDFs."""

import json
import re
import shutil
import zipfile
from base64 import b64decode
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
import test_build
import test_render_agreed
from click.testing import CliRunner
from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages._excerpt_html import render_excerpts
from scitex_specsheet.pages.excerpts import prepare_excerpts, read_part
from test_columns import choice, sheet

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build, checkitems
from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.quotes import check_verbatim
from scitex_specsheet.pages.render import outputs
from scitex_specsheet.verify import validate

browser_page = test_render_agreed.browser_page
job = test_build.job


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    case = sheet()
    case["video"] = ""
    case["draft"] = True
    case["columns"] = [choice(), choice("proposal", "Plan")]
    case["rows"][0]["excerpts"] = [
        {
            "column": "spec",
            "document": "manual.pdf",
            "parts": [
                {"page": 1, "quote": "Green light"},
                {"page": 2, "printed_page": 8, "quote": "Turn the dial"},
            ],
        }
    ]
    with load_pymupdf().open() as pdf:
        for words in ("Green light", "Turn the dial", ""):
            page = pdf.new_page()
            if words:
                page.insert_text((40, 60), words)
        pdf.save(src / "manual.pdf")
    yield case, src


@pytest.fixture
def checked_excerpts(source):
    case, src = source
    return prepare_excerpts(case, src)


def test_clew_records_each_part_in_order(checked_excerpts):
    # Arrange
    _, references, _ = checked_excerpts

    # Act
    pages = [ref["selector"]["page"] for ref in references]

    # Assert
    assert pages == [1, 2]


def test_clew_records_the_artifact_digest(checked_excerpts):
    # Arrange
    _, references, _ = checked_excerpts

    # Act
    digests = [ref["artifact"]["sha256"] for ref in references]

    # Assert
    assert all(digests)


def test_clew_retains_the_printed_page_number(source, checked_excerpts):
    # Arrange
    case, _ = source
    parts, _, _ = checked_excerpts

    # Act
    part = parts[row_keys(case["rows"])[0]][0]["parts"][1]

    # Assert
    assert part["printed_page"] == 8


def test_pdf_change_refuses_old_reference(source, checked_excerpts):
    # Arrange
    case, src = source
    _, references, _ = checked_excerpts
    (src / "excerpts.references.json").write_text(json.dumps(references))

    # Act
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 120), "Changed")
        pdf.saveIncr()

    # Assert
    with pytest.raises(ValueError, match=r"Test A.*manual.pdf.*page 1.*changed"):
        prepare_excerpts(case, src)


@pytest.fixture
def repeated_words(source):
    case, src = source
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 120), "Green light")
        pdf.saveIncr()
    yield case, src


def test_repeated_words_require_a_selector(repeated_words):
    # Arrange
    case, src = repeated_words

    # Act
    # Assert
    with pytest.raises(
        ValueError, match=r"Test A.*manual.pdf.*page 1.*occurrence.*bbox"
    ):
        prepare_excerpts(case, src)


def test_occurrence_selects_the_second_match(repeated_words):
    # Arrange
    case, src = repeated_words
    case["rows"][0]["excerpts"][0]["parts"][0]["occurrence"] = 2

    # Act
    _, references, _ = prepare_excerpts(case, src)

    # Assert
    assert references[0]["selector"]["bbox"][1] > 100


def test_box_on_text_page_must_contain_the_quote(source):
    # Arrange
    case, src = source
    case["rows"][0]["excerpts"][0]["parts"][0]["bbox"] = [0, 0, 30, 30]

    # Act
    # Assert
    with pytest.raises(ValueError, match="does not equal the quote"):
        prepare_excerpts(case, src)


@pytest.fixture
def text_page():
    pdf = load_pymupdf()
    with pdf.open() as document:
        yield pdf, document.new_page()


@pytest.mark.parametrize("bounds", [[30, 40, 140, 80], [0, 0, 140, 80]])
def test_cutout_adds_margin_inside_page_without_changing_bbox(text_page, bounds):
    # Arrange
    pdf, page = text_page
    part = {"page": 1, "bbox": bounds, "quote": "Hand read"}
    left, top, right, bottom = bounds

    # Act
    shown, selector = read_part(page, pdf, part, "source", True)
    image = pdf.Pixmap(b64decode(shown["picture"]))

    # Assert
    assert (selector["bbox"], image.width, image.height) == (
        bounds,
        2 * (right + 3 - max(0, left - 3)),
        2 * (bottom + 3 - max(0, top - 3)),
    )


@pytest.fixture(params=[90, 180, 270])
def rotated_page(request, text_page):
    """Three lines that the rotation of the page sets upright, as on a wide table."""
    pdf, page = text_page
    page.set_rotation(request.param)
    for row, words in enumerate(("Green light on", "and the dial turns", "one notch.")):
        spot = pdf.Point(40, 60 + 22 * row) * page.derotation_matrix
        page.insert_text(spot, words, fontsize=14, rotate=request.param)
    seen = pdf.Rect(30, 40, 200, 115) * page.derotation_matrix
    return pdf, page, list(seen.normalize())


@pytest.mark.parametrize("keys", [(), ("bbox",)], ids=["quote", "bbox"])
def test_rotated_page_is_read_and_shown_as_the_reader_sees_it(rotated_page, keys):
    # Arrange
    pdf, page, bounds = rotated_page
    part = {"page": 1, "quote": "Green light on and the dial turns one notch."}
    part.update(dict.fromkeys(keys, bounds))

    # Act
    shown, _ = read_part(page, pdf, part, "source", True)
    image = pdf.Pixmap(b64decode(shown["picture"]))

    # Assert
    assert (shown["checked"], image.width > 1.5 * image.height) == (True, True)


def test_box_on_a_rotated_page_refuses_other_words(rotated_page):
    # Arrange
    pdf, page, bounds = rotated_page
    part = {"page": 1, "quote": "Green light on", "bbox": bounds}

    # Act
    # Assert
    with pytest.raises(ValueError, match="does not equal the quote"):
        read_part(page, pdf, part, "source", False)


@pytest.mark.parametrize(
    ("lines", "quote", "font"),
    [
        (("緑のランプが", "点灯します。"), "緑のランプが点灯します。", "japan"),
        (("The lamp", "turns green."), "The lamp\tturns green.", "helv"),
        (("Start the mon", "itor."), "Start the monitor.", "helv"),
    ],
    ids=["Japanese", "English", "split-word"],
)
def test_wrapped_pdf_quote_keeps_both_lines_in_the_cutout(
    text_page, lines, quote, font
):
    # Arrange
    pdf, page = text_page
    page.insert_text((40, 60), lines[0], fontname=font)
    page.insert_text((40, 85), lines[1], fontname=font)

    # Act
    shown, selector = read_part(page, pdf, {"page": 1, "quote": quote}, "source", True)
    image = pdf.Pixmap(b64decode(shown["picture"]))
    box = pdf.Rect(selector["bbox"])
    lines_inside = [pdf.Point(41, y) in box for y in (60, 85)]

    # Assert
    assert (shown["quote"], lines_inside, image.height >= 70) == (
        quote,
        [True, True],
        True,
    )


def test_wrapped_occurrence_can_be_selected(text_page):
    # Arrange
    pdf, page = text_page
    page.insert_text((40, 60), "Green light")
    page.insert_text((40, 110), "Green")
    page.insert_text((40, 130), "light")
    part = {"page": 1, "quote": "Green light", "occurrence": 2}

    # Act
    _, selector = read_part(page, pdf, part, "source", False)
    top, bottom = selector["bbox"][1::2]

    # Assert
    assert 90 < top < 110 and bottom > 130


@pytest.mark.parametrize("wrapped", [False, True], ids=["single-line", "wrapped"])
def test_bbox_matches_the_selected_occurrence(text_page, wrapped):
    # Arrange
    pdf, page = text_page
    page.insert_text((40, 60), "緑のランプ", fontname="japan")
    page.insert_text((40, 110), "緑の", fontname="japan")
    page.insert_text((40, 130), "ランプ", fontname="japan")
    bounds = [30, 95, 180, 140] if wrapped else [30, 40, 180, 70]
    part = {"page": 1, "quote": "緑のランプ", "bbox": bounds}

    # Act
    shown, _ = read_part(page, pdf, part, "source", True)

    # Assert
    assert shown["checked"]


@pytest.fixture
def number_page(text_page):
    pdf, page = text_page
    page.insert_text((40, 60), "1")
    page.insert_text((200, 60), "20 units")
    page.insert_text((40, 90), "max 1 5 bar")
    return pdf, page


@pytest.mark.parametrize("quote", ["120 units", "max 15 bar", "2 0 units"])
def test_numbers_joined_or_split_by_a_space_are_refused(number_page, quote):
    # Arrange
    pdf, page = number_page

    # Act
    # Assert
    with pytest.raises(ValueError, match="quote not found"):
        read_part(page, pdf, {"page": 1, "quote": quote}, "source", False)


def test_numbers_joined_inside_a_box_are_refused(number_page):
    # Arrange
    pdf, page = number_page
    part = {"page": 1, "quote": "max 15 bar", "bbox": [30, 75, 180, 100]}

    # Act
    # Assert
    with pytest.raises(ValueError, match="does not equal the quote"):
        read_part(page, pdf, part, "source", False)


@pytest.mark.parametrize("quote", ["1 20 units", "max 1 5 bar", "20units"])
def test_numbers_spaced_as_in_the_source_are_accepted(number_page, quote):
    # Arrange
    pdf, page = number_page

    # Act
    shown, _ = read_part(page, pdf, {"page": 1, "quote": quote}, "source", False)

    # Assert
    assert shown["checked"]


def test_picture_typed_into_the_case_is_not_taken_over(text_page):
    # Arrange
    pdf, page = text_page
    page.insert_text((40, 60), "Green light")
    part = {"page": 1, "quote": "Green light", "picture": '"><b>x</b>'}

    # Act
    shown, _ = read_part(page, pdf, part, "source", False)

    # Assert
    assert shown == {"page": 1, "quote": "Green light", "checked": True}


def test_linked_source_pdf_is_refused(source):
    # Arrange
    case, src = source
    (src / "manual.pdf").rename(src / "other.pdf")
    (src / "manual.pdf").symlink_to(src / "other.pdf")

    # Act
    # Assert
    with pytest.raises(ValueError, match="missing or linked source PDF"):
        prepare_excerpts(case, src)


def test_scan_with_manual_box_is_marked_unchecked(source):
    # Arrange
    case, src = source
    case["rows"][0]["excerpts"][0]["parts"] = [
        {"page": 3, "bbox": [30, 40, 140, 80], "quote": "Hand read"},
    ]

    # Act
    parts, _, _ = prepare_excerpts(case, src)
    html = outputs(case, {}, excerpts=parts)["index.html"]

    # Assert
    assert b"not checked by program" in html


def test_unmarked_document_is_absent_from_cutout_sources(checked_excerpts):
    # Arrange
    _, _, sources = checked_excerpts

    # Act
    names = list(sources)

    # Assert
    assert names == []


@pytest.fixture(params=[False, True], ids=["finished", "client"])
def unmarked_output(request, source, checked_excerpts):
    case, _ = source
    parts, _, _ = checked_excerpts
    return outputs(case, {}, client=request.param, excerpts=parts)


def test_unmarked_excerpt_has_no_embedded_picture(unmarked_output):
    # Arrange
    expected_absent = b"data:image"

    # Act
    html = unmarked_output["index.html"]

    # Assert
    assert expected_absent not in html


def test_unmarked_excerpt_has_no_picture_asset(unmarked_output):
    # Arrange
    suffix = ".png"

    # Act
    images = [name for name in unmarked_output if name.endswith(suffix)]

    # Assert
    assert images == []


def test_unmarked_excerpt_retains_its_quoted_words(unmarked_output):
    # Arrange
    expected = b"Turn the dial"

    # Act
    html = unmarked_output["index.html"]

    # Assert
    assert expected in html


@pytest.fixture
def marked_excerpts(source):
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": True}}
    parts, _, documents = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    return src.parent / "index.html", documents


def test_marked_pdf_is_listed_as_a_cutout_source(marked_excerpts):
    # Arrange
    expected = {"manual.pdf"}

    # Act
    _, documents = marked_excerpts

    # Assert
    assert documents == expected


@pytest.fixture
def cutout_page(marked_excerpts, browser_page):
    path, _ = marked_excerpts
    browser_page.goto(path.as_uri())
    return browser_page


@pytest.mark.parametrize("gesture", ["hover", "focus"])
def test_cutout_opens_by_pointer_and_keyboard(cutout_page, gesture):
    # Arrange
    control = cutout_page.get_by_role("button", name="Show PDF cut-out").first

    # Act
    getattr(control, gesture)()

    # Assert
    assert cutout_page.locator(".excerptCutout").first.is_visible()


def test_escape_closes_the_open_cutout(cutout_page):
    # Arrange
    control = cutout_page.get_by_role("button", name="Show PDF cut-out").first
    control.hover()

    # Act
    control.press("Escape")

    # Assert
    assert cutout_page.locator(".excerptCutout").first.is_hidden()


@pytest.fixture
def touch_page(marked_excerpts, browser_page):
    path, _ = marked_excerpts
    touch = browser_page.context.browser.new_context(has_touch=True)
    try:
        page = touch.new_page()
        page.goto(path.as_uri())
        yield page
    finally:
        touch.close()


def test_cutout_opens_on_touch(touch_page):
    # Arrange
    control = touch_page.get_by_role("button", name="Show PDF cut-out").first

    # Act
    control.tap()

    # Assert
    assert touch_page.locator(".excerptCutout").first.is_visible()


@pytest.fixture
def printed_excerpt(cutout_page):
    cutout_page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    return cutout_page.locator(".columnPrint")


def test_printed_excerpt_retains_the_words(printed_excerpt):
    # Arrange
    quote = "Turn the dial"

    # Act
    text = printed_excerpt.text_content()

    # Assert
    assert quote in text


def test_printed_excerpt_contains_no_cutout_element(printed_excerpt):
    # Arrange
    picture = printed_excerpt.locator(".excerptCutout")

    # Act
    count = picture.count()

    # Assert
    assert count == 0


@pytest.mark.parametrize("cutout", [None, 1, "true", "always", [], {}])
def test_cutout_mode_rejects_values_outside_the_document_choices(source, cutout):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": cutout}}
    choices = r"(?=.*manual\.pdf)(?=.*\btrue\b)(?=.*\bfalse\b)"

    # Act
    # Assert
    with pytest.raises(ValueError, match=choices):
        prepare_excerpts(case, src)


def test_shown_cutout_mode_tells_the_reader_to_use_true(source):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": "shown"}}

    # Act
    # Assert
    with pytest.raises(ValueError, match=r'manual\.pdf.*use "cutout": true'):
        prepare_excerpts(case, src)


def test_false_cutout_mode_keeps_the_quote_without_a_picture(source):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": False}}

    # Act
    parts, _, _ = prepare_excerpts(case, src)
    html = outputs(case, {}, excerpts=parts)["index.html"]

    # Assert
    assert (b"Turn the dial" in html, b"data:image" in html) == (True, False)


@pytest.fixture
def excerpt_job(job):
    src = job / "src"
    with load_pymupdf().open() as pdf:
        pdf.new_page().insert_text((40, 60), "Green light")
        pdf.save(src / "manual.pdf")
    path = src / "case.json"
    case = json.loads(path.read_text())
    case["columns"] = [
        choice(),
        choice("implementation", "Work"),
        choice("video", "Video"),
    ]
    case["rows"][0]["excerpts"] = [
        {
            "column": "spec",
            "document": "manual.pdf",
            "parts": [{"page": 1, "quote": "Green light"}],
        },
    ]
    path.write_text(json.dumps(case))
    yield job, case


@pytest.fixture
def excerpt_export(excerpt_job):
    job, _ = excerpt_job
    archive = job / "sheet.zip"
    build.run(job, build=True)
    build.export(job, archive)
    with zipfile.ZipFile(archive) as exported:
        yield job / "src", exported


@pytest.mark.parametrize("settings, only", [({}, True), ({"share": True}, False)])
def test_pdf_mark_only_mode_defaults_to_private(source, settings, only):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": "mark", **settings}}

    # Act
    excerpts, _, _ = prepare_excerpts(case, src)
    part = excerpts[row_keys(case["rows"])[0]][0]["parts"][0]

    # Assert
    assert part["only"] is only


def test_private_mark_refuses_a_full_page_bbox(source):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": "mark"}}
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        bbox = list(pdf[0].rect)
    case["rows"][0]["excerpts"][0]["parts"][0]["bbox"] = bbox

    # Act
    # Assert
    with pytest.raises(ValueError, match="private cut-out cannot cover the whole page"):
        prepare_excerpts(case, src)


@pytest.fixture
def private_mark_export(excerpt_job):
    job, case = excerpt_job
    case["documents"] = {"manual.pdf": {"cutout": "mark"}}
    (job / "src/case.json").write_text(json.dumps(case))
    archive = job / "marked.zip"
    build.run(job, build=True)
    build.export(job, archive)
    with zipfile.ZipFile(archive) as exported:
        yield job, exported


def test_private_mark_embeds_only_the_cut_in_build_and_export(private_mark_export):
    # Arrange
    job, exported = private_mark_export
    pages = [(job / "index.html").read_bytes(), exported.read("index.html")]
    pdf = load_pymupdf()

    # Act
    images = [
        [
            pdf.Pixmap(b64decode(picture)).height
            for picture in re.findall(rb"data:image/png;base64,([A-Za-z0-9+/=]+)", page)
        ]
        for page in pages
    ]

    # Assert
    assert [len(heights) == 1 and heights[0] < 100 for heights in images] == [
        True,
        True,
    ]


def test_private_mark_writes_no_separate_image(private_mark_export):
    # Arrange
    job, _ = private_mark_export

    # Act
    images = sorted(str(path.relative_to(job)) for path in job.rglob("*.png"))

    # Assert
    assert images == []


def test_private_mark_zip_excludes_original_and_separate_images(private_mark_export):
    # Arrange
    _, exported = private_mark_export

    # Act
    originals = [n for n in exported.namelist() if n.endswith((".pdf", ".png"))]

    # Assert
    assert originals == []


@pytest.mark.parametrize("records", ["[]", "{}", "null", "[{}]", "[", "[1]"])
def test_build_refuses_empty_or_malformed_saved_references(excerpt_job, records):
    # Arrange
    job, _ = excerpt_job
    build.run(job, build=True)

    # Act
    (job / "src/excerpts.references.json").write_text(records)

    # Assert
    with pytest.raises(
        ValueError, match=r"(missing|expected).*Delete .*excerpts\.references\.json"
    ):
        build.run(job, build=True)


@pytest.fixture
def built_repository(excerpt_job):
    job, _ = excerpt_job
    kept = job / "repository/.scitex/specsheet"
    shutil.copytree(job / "src", kept)
    first = CliRunner().invoke(main, ["page", "build", str(job / "repository")])
    assert first.exit_code == 0, first.output
    return job / "repository", kept / "manual.pdf"


@pytest.mark.parametrize("builds", [1, 2])
def test_changed_pdf_stops_every_later_repository_build(built_repository, builds):
    # Arrange
    folder, original = built_repository
    with load_pymupdf().open(original) as pdf:
        pdf[0].insert_text((40, 120), "A later change")
        pdf.saveIncr()

    # Act
    for _ in range(builds):
        result = CliRunner().invoke(main, ["page", "build", str(folder)])

    # Assert
    assert (result.exit_code, "source PDF changed" in result.output) == (1, True)


def build_page(folder):
    return CliRunner().invoke(main, ["page", "build", str(folder)])


def change_pdf(path):
    with load_pymupdf().open(path) as pdf:
        pdf[0].insert_text((40, 120), "A later change")
        pdf.saveIncr()


@pytest.fixture
def standalone_then_repository(excerpt_job):
    """A sheet built on its own, in a folder that then becomes a repository."""
    folder, _ = excerpt_job
    first = build_page(folder)
    assert first.exit_code == 0, first.output
    (folder / ".git").mkdir()
    return folder, folder / ".scitex/specsheet"


@pytest.fixture
def imported_repository(standalone_then_repository):
    folder, kept = standalone_then_repository
    imported = build_page(folder)
    assert imported.exit_code == 0, imported.output
    return folder, kept


def test_first_repository_build_compares_with_the_standalone_one(
    standalone_then_repository,
):
    # Arrange
    folder, _ = standalone_then_repository
    change_pdf(folder / "src/manual.pdf")

    # Act
    result = build_page(folder)

    # Assert
    assert (result.exit_code, "source PDF changed" in result.output) == (1, True)


def test_imported_repository_stops_when_a_later_pdf_changes(imported_repository):
    # Arrange
    folder, kept = imported_repository
    shutil.copyfile(kept / "manual.pdf", kept / "second.pdf")
    case = json.loads((kept / "case.json").read_text())
    excerpts = case["rows"][0]["excerpts"]
    excerpts.append({**excerpts[0], "document": "second.pdf"})
    (kept / "case.json").write_text(json.dumps(case))
    added = build_page(folder)
    change_pdf(kept / "second.pdf")

    # Act
    result = build_page(folder)

    # Assert
    assert (added.exit_code, result.exit_code, "second.pdf" in result.output) == (
        0,
        1,
        True,
    ), added.output + result.output


def test_imported_repository_accepts_a_reviewed_change(imported_repository):
    # Arrange
    folder, kept = imported_repository
    change_pdf(kept / "manual.pdf")
    stopped = build_page(folder)
    (kept / "page/src/excerpts.references.json").unlink()

    # Act
    result = build_page(folder)

    # Assert
    assert (stopped.exit_code, result.exit_code) == (1, 0), result.output


@pytest.fixture
def second_excerpt(excerpt_job):
    job, case = excerpt_job
    src = job / "src"
    (src / "second.pdf").write_bytes((src / "manual.pdf").read_bytes())
    added = {**case["rows"][0]["excerpts"][0], "document": "second.pdf"}
    return job, case, added


def test_build_accepts_a_new_document_with_existing_references(second_excerpt):
    # Arrange
    job, case, added = second_excerpt
    src = job / "src"
    build.run(job, build=True)

    # Act
    case["rows"][0]["excerpts"].append(added)
    (src / "case.json").write_text(json.dumps(case))
    build.run(job, build=True)
    records = json.loads((src / "excerpts.references.json").read_text())

    # Assert
    assert [record["artifact"]["path"] for record in records] == [
        "manual.pdf",
        "second.pdf",
    ]


def test_page_build_reports_unrecorded_pdf_once(excerpt_job):
    # Arrange
    job, case = excerpt_job
    case["rows"][0]["excerpts"] *= 2
    (job / "src/case.json").write_text(json.dumps(case))

    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])

    # Assert
    assert (
        result.exit_code,
        result.output.count("New source document: manual.pdf"),
    ) == (0, 1)


def test_page_build_reports_only_the_new_pdf(second_excerpt):
    # Arrange
    job, case, added = second_excerpt
    build.run(job, build=True)
    case["rows"][0]["excerpts"].append(added)
    (job / "src/case.json").write_text(json.dumps(case))

    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])
    notices = [
        line
        for line in result.output.splitlines()
        if line.startswith("New source document:")
    ]

    # Assert
    assert (result.exit_code, notices) == (0, ["New source document: second.pdf"])


def test_page_rebuild_omits_the_saved_pdf_notice(excerpt_job):
    # Arrange
    job, _ = excerpt_job
    build.run(job, build=True)

    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])

    # Assert
    assert (result.exit_code, "New source document:" in result.output) == (0, False)


def test_deleting_saved_references_accepts_the_reviewed_change(excerpt_job):
    # Arrange
    job, _ = excerpt_job
    build.run(job, build=True)
    src = job / "src"
    manifest = src / "excerpts.references.json"
    previous = manifest.read_text()
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 120), "A reviewed change")
        pdf.saveIncr()

    # Act
    manifest.unlink()
    build.run(job, build=True)

    # Assert
    assert manifest.read_text() != previous


@pytest.fixture
def linked_evidence(job):
    src = job / "src"
    (src / "evidence.pdf").write_bytes(b"invented")
    path = src / "case.json"
    case = json.loads(path.read_text())
    case["columns"] = [
        choice(),
        choice("capability", "Evidence"),
        choice("video", "Video"),
    ]
    case["rows"][0]["capability_link"] = {"file": "evidence.pdf", "page": 1}
    path.write_text(json.dumps(case))
    return job, path, case


def test_linked_file_without_permission_to_share_stops_the_build(linked_evidence):
    # Arrange
    job, _, _ = linked_evidence

    # Act
    # Assert
    with pytest.raises(ValueError, match="all of evidence.pdf.*share: true"):
        build.run(job, build=True)


def test_export_contains_a_linked_file_that_may_be_shared(linked_evidence):
    # Arrange
    job, path, case = linked_evidence
    case["documents"] = {"evidence.pdf": {"share": True}}
    path.write_text(json.dumps(case))
    archive = job / "sheet.zip"

    # Act
    build.run(job, build=True)
    build.export(job, archive)
    with zipfile.ZipFile(archive) as exported:
        names = exported.namelist()

    # Assert
    assert "src/evidence.pdf" in names


def test_export_keeps_references_with_the_source(excerpt_export):
    # Arrange
    src, _ = excerpt_export

    # Act
    path = src / "excerpts.references.json"

    # Assert
    assert path.is_file()


@pytest.mark.parametrize("words", [b"Green light", b"PDF page 1"])
def test_export_retains_the_excerpt_words_and_page(excerpt_export, words):
    # Arrange
    _, exported = excerpt_export

    # Act
    html = exported.read("index.html")

    # Assert
    assert words in html


def test_export_html_excludes_unmarked_cutout_data(excerpt_export):
    # Arrange
    _, exported = excerpt_export

    # Act
    html = exported.read("index.html")

    # Assert
    assert b"data:image/png" not in html


def test_export_excludes_unmarked_pdf_and_image_files(excerpt_export):
    # Arrange
    _, exported = excerpt_export

    # Act
    private_files = [
        name for name in exported.namelist() if name.endswith((".png", ".pdf", ".json"))
    ]

    # Assert
    assert private_files == []


@pytest.mark.parametrize("shared", [True, False])
def test_export_links_to_the_pdf_only_when_shared(excerpt_job, shared):
    # Arrange
    job, case = excerpt_job
    case["documents"] = {"manual.pdf": {"share": shared}}
    (job / "src/case.json").write_text(json.dumps(case), encoding="utf-8")
    archive = job / "source.zip"
    build.run(job, build=True)

    # Act
    build.export(job, archive)
    with zipfile.ZipFile(archive) as output:
        actual = (
            b'href="src/manual.pdf#page=1"' in output.read("index.html"),
            "src/manual.pdf" in output.namelist(),
        )

    # Assert
    assert actual == (shared, shared)


def test_long_excerpt_stays_inside_its_cell_when_another_column_folds(
    source, browser_page
):
    # Arrange
    case, src = source
    case["columns"].append(choice("implementation", "Work"))
    words = "An invented phrase that should wrap inside its own column. " * 12
    case["rows"][0]["excerpts"][0]["parts"] = [
        {"page": 3, "bbox": [30, 40, 140, 80], "quote": words},
    ]
    parts, _, _ = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    browser_page.set_viewport_size({"width": 900, "height": 750})
    browser_page.goto((src.parent / "index.html").as_uri())
    browser_page.locator('.columns > [data-column="proposal"] [data-side=left]').click()

    # Act
    fits = browser_page.locator(".rowExcerpts q").evaluate("""quote => {
      const cell = quote.closest('article > [data-column="spec"]');
      const strip = document.querySelector('.columns [data-column="proposal"].folded .reopen');
      if (!cell || !strip) return false;
      const boundary = cell.getBoundingClientRect();
      const folded = strip.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(quote);
      const lines = [...range.getClientRects()];
      return lines.length > 1 && lines.every(line =>
        line.left >= boundary.left && line.right <= Math.min(boundary.right, folded.left)
      );
    }""")

    # Assert
    assert fits


@pytest.fixture
def verification_sheet(source):
    case, src = source
    case.update(
        spec_text="spec.md",
        proposal_text="proposal.md",
        version="Version v1.0 2030-01-01 09:00",
    )
    case["columns"].append(choice("checks", "Checks"))
    row = case["rows"][0]
    row.update(ref="1", spec="1 The lamp is green.", capability="")
    row["excerpts"].append({**row["excerpts"][0], "column": "proposal"})
    spec = src / "spec.md"
    spec.write_text(row["spec"])
    (src / "proposal.md").write_text(row["proposal"])
    parts, _, _ = prepare_excerpts(case, src)
    path = src.parent / "index.html"
    path.write_bytes(outputs(case, {}, check_ending=".", excerpts=parts)["index.html"])
    yield case, src, path, spec


def test_full_spec_verification_ignores_excerpts(verification_sheet):
    # Arrange
    _, _, path, spec = verification_sheet

    # Act
    result = validate("sheet", path, [spec], keep=False)

    # Assert
    assert result["result"] == "PASS", result["findings"]


def test_verbatim_check_ignores_excerpts_in_both_columns(verification_sheet):
    # Arrange
    case, src, _, _ = verification_sheet

    # Act
    count = check_verbatim(case, src)

    # Assert
    assert count == 1


def test_proposal_check_items_ignore_excerpts(verification_sheet):
    # Arrange
    _, _, path, _ = verification_sheet

    # Act
    result = checkitems.check(path, ".")

    # Assert
    assert result is None


@pytest.mark.parametrize(
    "lang, printed, expected",
    [
        ("en", 7, "page 7"),
        ("ja", 7, "7 ページ"),
        ("en", "A-3", "page A-3"),
        ("ja", "A-3", "A-3 ページ"),
    ],
)
def test_printed_page_labels_include_the_page_word(lang, printed, expected):
    # Arrange
    excerpt = {
        "column": "spec",
        "document": "manual.pdf",
        "parts": [
            {
                "page": 2,
                "printed_page": printed,
                "quote": "Green light",
                "checked": True,
            },
        ],
    }

    # Act
    html = render_excerpts([excerpt], lang, column="spec")

    # Assert
    assert f'<span class="excerptPage">{expected}</span>' in html


def test_excerpt_for_a_column_left_out_of_the_page_stops_the_build(source):
    # Arrange
    case, src = source
    case["columns"] = [choice()]

    # Act
    case["rows"][0]["excerpts"][0]["column"] = "proposal"

    # Assert
    with pytest.raises(ValueError, match=r"Test A.*manual.pdf.*'proposal' is not in"):
        prepare_excerpts(case, src)


@pytest.fixture
def wide_cutout(source):
    case, src = source
    case["columns"].append(choice("implementation", "Work"))
    case["documents"] = {"manual.pdf": {"cutout": True}}
    words = "A long line across the original page, with room for the reader to see every word."
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 110), words)
        pdf.saveIncr()
    case["rows"][0]["excerpts"][0]["parts"] = [{"page": 1, "quote": words}]
    parts, _, _ = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    yield src.parent / "index.html"


@pytest.mark.parametrize(
    "width,gesture", [(1_600, "hover"), (390, "click")], ids=["desktop", "phone"]
)
def test_wide_cutout_overlays_folded_strip_within_screen(
    wide_cutout, browser_page, width, gesture
):
    # Arrange
    browser_page.set_viewport_size({"width": width, "height": 800})
    browser_page.goto(wide_cutout.as_uri())
    browser_page.locator('.columns > [data-column="proposal"] [data-side=left]').click()
    control = browser_page.locator(".excerptToggle").first

    # Act
    getattr(control, gesture)()
    fits = browser_page.locator(".excerptCutout").first.evaluate("""panel => {
      const rect = panel.getBoundingClientRect();
      const image = panel.querySelector("img");
      const strip = document.querySelector(
        '.columns [data-column="proposal"].folded > .reopen'
      ).getBoundingClientRect();
      const x = Math.max(rect.left, strip.left) + 1;
      const y = Math.max(rect.top, strip.top) + 1;
      const overlay = innerWidth === 390
        ? panel.contains(document.elementFromPoint(rect.left + 2, rect.top + 2))
        : x < Math.min(rect.right, strip.right) &&
        y < Math.min(rect.bottom, strip.bottom) &&
        panel.contains(document.elementFromPoint(x, y));
      const widthFits = innerWidth === 390 ? rect.width === 390
        : rect.width >= 600 && image.getBoundingClientRect().width <= image.naturalWidth;
      return widthFits && overlay && rect.left >= 0 && rect.top >= 0 &&
        rect.right <= innerWidth && rect.bottom <= innerHeight;
    }""")

    # Assert
    assert fits


@pytest.fixture
def labeled_document(source, browser_page):
    case, src = source
    label = "Guide <A>"
    case["documents"] = {"manual.pdf": {"label": label}}
    parts, _, _ = prepare_excerpts(case, src)
    for name, data in outputs(case, {}, excerpts=parts).items():
        (src.parent / name).write_bytes(data)
    browser_page.goto((src.parent / "index.html").as_uri())
    yield browser_page, label


def test_document_label_replaces_the_filename_on_screen(labeled_document):
    # Arrange
    page, label = labeled_document

    # Act
    name = page.locator("article .rowExcerpts > div > strong").text_content()

    # Assert
    assert name == label


def test_document_label_replaces_the_filename_in_print(labeled_document):
    # Arrange
    page, label = labeled_document

    # Act
    page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    name = page.locator(".columnPrint .rowExcerpts > div > strong").text_content()

    # Assert
    assert name == label


def test_invalid_document_label_reports_the_filename(source):
    # Arrange
    case, src = source
    case["documents"] = {"manual.pdf": {"label": 15}}

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"Test A.*manual\.pdf.*label must be text"):
        prepare_excerpts(case, src)


@pytest.fixture(params=["row", "document"])
def hidden_quote(request, source):
    case, src = source
    case["documents"] = {"manual.pdf": {"cutout": True}}
    row = case["rows"][0]
    excerpt = row["excerpts"][0]
    excerpt["parts"] = [{"page": 1, "quote": "Green light"}]
    settings = row if request.param == "row" else case["documents"]["manual.pdf"]
    settings["show_quote"] = False
    yield case, src


@pytest.mark.parametrize("column", ["spec", "proposal"])
def test_hidden_quote_keeps_source_page_and_cutout(hidden_quote, column):
    # Arrange
    case, src = hidden_quote
    row = case["rows"][0]
    row[column] = "Green\u3000li\nght"
    row["excerpts"][0]["column"] = column

    # Act
    parts, _, _ = prepare_excerpts(case, src)
    excerpt = render_excerpts(parts[row_keys(case["rows"])[0]], "en", column=column)
    shown = [
        token
        for token in ("manual.pdf", "PDF page 1", "Show PDF cut-out", "<q>")
        if token in excerpt
    ]

    # Assert
    assert shown == ["manual.pdf", "PDF page 1", "Show PDF cut-out"]


def test_hidden_quote_is_refused_if_visible_only_in_other_cell(hidden_quote):
    # Arrange
    case, src = hidden_quote
    case["rows"][0]["proposal"] = "Green light"

    # Act
    # Assert
    with pytest.raises(
        ValueError, match=r"Test A.*manual\.pdf.*page 1.*missing from the spec cell"
    ):
        prepare_excerpts(case, src)


@pytest.mark.parametrize("marker", ["- ", "・"])
def test_hidden_quote_may_include_a_rendered_list_marker(hidden_quote, marker):
    # Arrange
    case, src = hidden_quote
    case["columns"].extend([choice("implementation"), choice("checks")])
    row = case["rows"][0]
    row["proposal"] = "- Green light"
    row["implementation"] = "- Done"
    row["checks"] = ["Check lamp"]
    row["excerpts"][0]["column"] = "proposal"
    row["excerpts"][0]["parts"][0]["quote"] = f"{marker}Green light"
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 110), f"{marker}Green light", fontname="japan")
        pdf.saveIncr()

    # Act
    parts, _, _ = prepare_excerpts(case, src)

    # Assert
    assert parts[row_keys(case["rows"])[0]][0]["parts"][0]["checked"]


def test_hidden_quote_with_inline_markers_explains_line_breaks(hidden_quote):
    # Arrange
    case, src = hidden_quote
    row = case["rows"][0]
    row["proposal"] = "- Green light\n- Red light"
    row["excerpts"][0]["column"] = "proposal"
    quote = "・Green light ・Red light"
    row["excerpts"][0]["parts"][0]["quote"] = quote
    with load_pymupdf().open(src / "manual.pdf") as pdf:
        pdf[0].insert_text((40, 110), quote, fontname="japan")
        pdf.saveIncr()

    # Act
    # Assert
    with pytest.raises(
        ValueError, match="write the quote with the same line breaks as the cell"
    ):
        prepare_excerpts(case, src)


def test_phone_cutout_opens_at_paper_size_and_scrolls(wide_cutout, browser_page):
    # Arrange
    page = browser_page
    page.set_viewport_size({"width": 390, "height": 800})
    page.goto(wide_cutout.as_uri())
    control = page.locator(".excerptToggle").first
    panel = control.locator("xpath=following-sibling::*[1]")
    scroll = panel.locator(".cutoutScroll")

    # Act
    control.click()
    panel.locator("img").evaluate("image => image.decode()")
    initial = scroll.evaluate("""box => {
        const image = box.querySelector('img');
        const pt = parseFloat(image.style.getPropertyValue('--paper-width'));
        return [box.scrollLeft, image.offsetWidth >= pt * 4 / 3 - 1,
                image.getBoundingClientRect().left <= 1];
    }""")
    scroll.press("ArrowRight")
    step = scroll.evaluate("box => box.scrollLeft")
    scroll.hover()
    page.mouse.wheel(2000, 0)
    page.wait_for_function("""() => {
        const box = document.querySelector('.excerptCutout:popover-open .cutoutScroll');
        return box.scrollLeft === box.scrollWidth - box.clientWidth;
    }""")
    page.screenshot(
        path=Path(unquote(urlsplit(page.url).path)).parent / "phone-cutout.png"
    )
    close = panel.get_by_role("button", name="Close")
    width = close.bounding_box()["width"]
    close.click()

    # Assert
    assert (initial, step > 0, width, panel.is_visible()) == (
        [0, True, True],
        True,
        44,
        False,
    )
