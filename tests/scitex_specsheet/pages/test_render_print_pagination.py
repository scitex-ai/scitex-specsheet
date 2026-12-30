"""Measure A4 landscape pagination from the resulting PDF."""

import pymupdf
import pytest
from test_render_agreed import agreement, browser_page, draft, write_case
from test_build import job

from scitex_specsheet.pages import build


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
        for number in range(1, 29)
    ]
    case["rows"][0]["clips"] = template["clips"]
    case["notes"] = ["End note: keep this reference."]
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
    mm = 72 / 25.4
    printable = page.rect + (9 * mm, 9 * mm, -9 * mm, -9 * mm)
    overlap = [
        word[4]
        for word in page.get_text("words")
        if picture.intersects(pymupdf.Rect(word[:4]))
    ]
    problems = []
    if not printable.contains(picture) or not 0 < picture.height <= 88.5 * mm:
        problems.append(f"{caption}: outside A4 printable area or too tall: {picture}")
    if abs(picture.width / picture.height - size[0] / size[1]) > 0.01:
        problems.append(f"{caption}: changed proportions: {picture}")
    if caption_page != number or title.y0 < picture.y1:
        problems.append(
            f"{caption}: caption is not below the picture on page {number + 1}"
        )
    if after_page < number or (after_page == number and below.y0 < title.y1):
        problems.append(f"{caption}: following text overlaps or is out of order")
    if overlap:
        problems.append(f"{caption}: overlaps text {overlap}")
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
        page_size = (round(document[0].rect.width), round(document[0].rect.height))
        pages = len(document)
        problems = picture_problems(
            document, (240, 840), "Portrait caption", "Text below the portrait."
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
    assert (page_size, pages, problems) == ((842, 595), 4, [])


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
    page.pdf(path=empty_path, prefer_css_page_size=True, print_background=True)
    page.locator("label:has(input[name=party][value=vendor])").click()
    page.locator("#entry").fill("The queue number was recorded.")
    page.locator("#record").click()
    page.pdf(path=filled_path, prefer_css_page_size=True, print_background=True)
    page.locator("#historyList").get_by_title(delete).click()
    page.pdf(path=deleted_path, prefer_css_page_size=True, print_background=True)
    with (
        pymupdf.open(empty_path) as empty,
        pymupdf.open(filled_path) as filled,
        pymupdf.open(deleted_path) as deleted,
    ):
        last_row, last_row_text = text_location(empty, "Read display 28.")
        footer, footer_text = text_location(empty, "End note: keep this reference.")
        memo, _ = text_location(filled, "The queue number was recorded.")
        result = (
            len(empty),
            len(filled),
            len(deleted),
            footer == last_row == len(empty) - 1 and footer_text.y0 > last_row_text.y1,
            all(
                heading not in sheet.get_text()
                for doc in (empty, deleted)
                for sheet in doc
            ),
            memo == len(filled) - 1 and heading in filled[memo].get_text(),
        )
    # Assert
    assert result == (4, 5, 4, True, True, True)
