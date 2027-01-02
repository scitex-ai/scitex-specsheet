"""Measure A4 landscape pagination from the resulting PDF."""

import pymupdf
import pytest
from test_build import job
from test_render_agreed import agreement, browser_page, draft, print_text, write_case

from scitex_specsheet.pages import build

ROW_COUNT = 28
A4_LANDSCAPE = (842, 595)
MM = 72 / 25.4
END_NOTE = "End note: keep this reference."
MEMO = "The queue number was recorded."


@pytest.mark.parametrize(
    "settings",
    [{}, {"columns": [{"key": "spec", "label": "Specification", "print": True}]}],
)
def test_prints_one_row_for_two_clips_when_video_is_excluded(
    job, draft, browser_page, settings
):
    # Arrange
    case = draft[1]
    case.update(settings, lang="en")
    row = case["rows"][0]
    clips = row["clips"]
    clips.append(dict(clips[0], id="second-part", start=2, title="Second part"))
    write_case(draft)
    build.run(job, True)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    # Act
    paper = print_text(page, job / "two-clips.pdf")
    result = (
        page.locator("article.again").count(),
        paper.count(row["spec"]),
        "same as" in paper,
    )
    # Assert
    assert result == (1, 1, False)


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
)
def test_tall_first_row_starts_on_the_title_page(job, draft, browser_page, settings):
    # Arrange
    case = draft[1]
    case.update(settings, lang="en")
    points = [f"Queue observation {number:03d}." for number in range(1, 94)]
    case["rows"][0]["implementation"] = "\n".join(f"- {point}" for point in points)
    write_case(draft)
    build.run(job, True)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    path = job / "tall-first-row.pdf"
    # Act
    page.pdf(path=path, prefer_css_page_size=True, print_background=True)
    with pymupdf.open(path) as document:
        pages = [sheet.get_text().splitlines() for sheet in document]
        printed_points = [line for lines in pages for line in lines if line in points]
        result = (points[0] in pages[0], printed_points)
    # Assert
    assert result == (True, points)


def text_location(document, words):
    return next(
        (page.number, bounds) for page in document for bounds in page.search_for(words)
    )


def print_fixture(job, draft):
    case = draft[1]
    template = case["rows"][0]
    case.pop("agreed")
    case["rows"] = [
        dict(
            template,
            ref=str(number),
            spec=f"Number {number:02d} appears.",
            implementation=f"Read display {number:02d}.",
            clips=[],
            agreed=[],
        )
        for number in range(1, ROW_COUNT + 1)
    ]
    case["rows"][0]["clips"] = template["clips"]
    case["notes"] = [END_NOTE]
    row = case["rows"][14]
    row["implementation"] += (
        "\n![Portrait caption](src/tall.png)\nText below the portrait."
    )
    case["rows"][22]["agreed"] = [
        agreement(
            "Place the number beside the window.",
            implementation=(
                "![Agreement caption](src/agreement.png)\n"
                "Text below the agreement picture."
            ),
        )
    ]
    for name, size, shade in (("tall", (240, 840), 90), ("agreement", (270, 810), 140)):
        image = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, *size), False)
        image.clear_with(shade)
        (job / "src" / f"{name}.png").write_bytes(image.tobytes("png"))
    (job / "src/spec.md").write_text(
        "\n".join(row["spec"] for row in case["rows"]), encoding="utf-8"
    )
    write_case(draft)
    build.run(job, True)


def picture_problems(document, size, caption, after):
    images = [
        (page.number, pymupdf.Rect(image["bbox"]))
        for page in document
        for image in page.get_image_info()
        if (image["width"], image["height"]) == size
    ]
    if len(images) != 1:
        return [f"{caption}: expected one picture, got {images}"]
    number, picture = images[0]
    page = document[number]
    caption_page, title = text_location(document, caption)
    after_page, below = text_location(document, after)
    printable = page.rect + (9 * MM, 9 * MM, -9 * MM, -9 * MM)
    overlap = [
        word[4]
        for word in page.get_text("words")
        if picture.intersects(pymupdf.Rect(word[:4]))
    ]
    problems = []
    if not printable.contains(picture) or not 0 < picture.height <= 88.5 * MM:
        problems.append(f"{caption}: outside A4 printable area or too tall: {picture}")
    if abs(picture.width / picture.height - size[0] / size[1]) > 0.01:
        problems.append(f"{caption}: changed proportions: {picture}")
    if caption_page != number or title.y0 < picture.y1:
        problems.append(
            f"{caption}: caption is not below the picture on page {number + 1}"
        )
    if caption == "Agreement caption" and not page.search_for(
        "Place the number beside the window."
    ):
        problems.append("The agreement text and picture are on different pages")
    if after_page != number or below.y0 < title.y1:
        problems.append(f"{caption}: following text must sit below it on the same page")
    if overlap:
        problems.append(f"{caption}: overlaps text {overlap}")
    return problems


def table_problems(document):
    problems = []
    row_pages = set()
    for number in range(1, ROW_COUNT + 1):
        words = [f"Number {number:02d} appears.", f"Read display {number:02d}."]
        if number == 15:
            words.append("Text below the portrait.")
        occurrences = [
            [page.number for page in document if page.search_for(text)]
            for text in words
        ]
        if len(occurrences[0]) != 1 or any(
            pages != occurrences[0] for pages in occurrences
        ):
            problems.append(f"Row {number}: pieces appear on pages {occurrences}")
        row_pages.update(occurrences[0])
    for page in document:
        size = (round(page.rect.width), round(page.rect.height))
        printable = page.rect + (9 * MM, 9 * MM, -9 * MM, -9 * MM)
        outside = [
            word[4]
            for word in page.get_text("words")
            if not printable.contains(pymupdf.Rect(word[:4]))
        ]
        label = f"Page {page.number + 1}"
        if size != A4_LANDSCAPE:
            problems.append(f"{label}: {size} is not A4 landscape")
        if outside:
            problems.append(f"{label}: outside print margins: {outside}")
        if page.number not in row_pages and not (
            page.search_for(END_NOTE) or page.search_for("Agreement caption")
        ):
            problems.append(f"{label}: no row, agreement or end note")
        if not page.search_for("Implementation"):
            problems.append(f"{label}: missing repeated implementation heading")
    if sum(len(page.search_for("By SciTeX SpecSheet")) for page in document) != 1:
        problems.append("Expected one sheet credit across all pages")
    return problems


def test_landscape_pictures_and_captions_stay_inside_pages_without_overlap(
    job, draft, browser_page
):
    # Arrange
    print_fixture(job, draft)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    page.locator(".pic img").evaluate_all(
        "imgs => Promise.all(imgs.map(img => img.decode()))"
    )
    # Act
    path = job / "landscape.pdf"
    page.pdf(path=path, prefer_css_page_size=True, print_background=True)
    with pymupdf.open(path) as document:
        problems = table_problems(document)
        problems.extend(
            picture_problems(
                document, (240, 840), "Portrait caption", "Text below the portrait."
            )
        )
        problems.extend(
            picture_problems(
                document,
                (270, 810),
                "Agreement caption",
                "Text below the agreement picture.",
            )
        )
    # Assert
    assert problems == []


def printed_memo_heading(page, path):
    # Check the localized heading in print layout, where it is independent of
    # whether the installed fonts can encode that language in the PDF.
    page.emulate_media(media="print")
    try:
        page.pdf(path=path, prefer_css_page_size=True, print_background=True)
        title = page.locator("#notebook .printOnly")
        return title.text_content() if title.is_visible() else None
    finally:
        page.emulate_media(media="screen")


@pytest.mark.parametrize(
    "lang, heading, delete",
    [("en", "Meeting notes", "Delete this note"), ("ja", "会議メモ", "このメモを消す")],
)
def test_landscape_end_notes_follow_the_table_and_memos_print_only_when_present(
    job, draft, browser_page, lang, heading, delete
):
    # Arrange
    draft[1]["lang"] = lang
    print_fixture(job, draft)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    empty_path = job / "without-memos.pdf"
    filled_path = job / "with-memo.pdf"
    deleted_path = job / "after-deleting-memo.pdf"
    # Act
    empty_heading = printed_memo_heading(page, empty_path)
    page.locator("label:has(input[name=party][value=vendor])").click()
    page.locator("#entry").fill(MEMO)
    page.locator("#record").click()
    filled_heading = printed_memo_heading(page, filled_path)
    page.locator("#historyList").get_by_title(delete).click()
    deleted_heading = printed_memo_heading(page, deleted_path)
    with (
        pymupdf.open(empty_path) as empty,
        pymupdf.open(filled_path) as filled,
        pymupdf.open(deleted_path) as deleted,
    ):
        last_row, last_row_text = text_location(empty, "Read display 28.")
        footer, footer_text = text_location(empty, END_NOTE)
        memo, _ = text_location(filled, MEMO)
        result = (
            len(filled) - len(empty),
            len(deleted) - len(empty),
            footer == len(empty) - 1
            and (
                footer > last_row
                or footer == last_row
                and footer_text.y0 > last_row_text.y1
            ),
            all(
                not sheet.search_for(MEMO) for doc in (empty, deleted) for sheet in doc
            ),
            memo == len(filled) - 1,
            (empty_heading, filled_heading, deleted_heading),
        )
    # Assert
    assert result == (1, 0, True, True, True, (None, heading, None))
