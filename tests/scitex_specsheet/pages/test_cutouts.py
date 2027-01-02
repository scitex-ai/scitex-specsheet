"""Check row ownership against an invented PDF and delivered page."""

import json
from hashlib import sha256
from html import escape

import pytest
from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages.cutouts import check_cutouts


@pytest.fixture
def cuts(tmp_path, request):
    pdf = load_pymupdf()
    original = tmp_path / "source.pdf"
    folder = tmp_path / "cuts"
    folder.mkdir()
    image = folder / "page.png"
    words = getattr(request, "param", ("Open the display.", "Print the receipt."))
    with pdf.open() as document:
        page = document.new_page()
        for index, text in enumerate(words, 1):
            page.insert_text((60, 40 * index), text)
        rects = [
            pdf.Rect(line["bbox"])
            for block in page.get_text("dict")["blocks"]
            for line in block["lines"]
        ]
        width, height = page.rect.width, page.rect.height
        page.get_pixmap().save(image)
        document.save(original)
    pictures = [
        {
            "file": image.name,
            "page": 1,
            "marks": [
                [
                    box.x0 / width,
                    box.y0 / height,
                    box.width / width,
                    box.height / height,
                ]
            ],
            "sha256": sha256(image.read_bytes()).hexdigest(),
        }
        for box in rects
    ]
    record = {
        "papers": {
            "spec": {
                "file": original.name,
                "sha256": sha256(original.read_bytes()).hexdigest(),
            }
        },
        "cuts": [
            {"row": index, "column": "spec", "complete": True, "pictures": [picture]}
            for index, picture in enumerate(pictures)
        ],
    }
    (folder / "cutouts.json").write_text(json.dumps(record), encoding="utf-8")
    rows = [
        {
            "ref": str(index),
            "spec": text,
            "cutouts": {"spec": [{**picture, "file": "cuts/" + image.name}]},
        }
        for index, (text, picture) in enumerate(zip(words, pictures), 1)
    ]
    yield {"rows": rows}, folder, {"spec": original}


def _delivered_page(path, rows):
    path.write_text(
        "".join(
            '<article><div data-column="spec"><button data-paper="'
            + escape(json.dumps([{**picture, "src": picture["file"]}]), quote=True)
            + '"></button></div></article>'
            for row in rows
            for picture in row["cutouts"]["spec"]
        ),
        encoding="utf-8",
    )
    return path


def test_correct_cutouts_pass(cuts):
    # Arrange
    case, folder, originals = cuts
    page = _delivered_page(folder.parent / "sheet.html", case["rows"])

    # Act
    findings = check_cutouts(case, folder, originals, page=page)

    # Assert
    assert findings == []


def test_swapped_page_marks_name_both_rows(cuts):
    # Arrange
    case, folder, originals = cuts
    page = _delivered_page(folder.parent / "sheet.html", case["rows"][::-1])

    # Act
    findings = check_cutouts(case, folder, originals, page=page)

    # Assert
    assert findings == [
        "1: spec: the page shows different pictures or marks",
        "2: spec: the page shows different pictures or marks",
    ]


def test_changed_row_words_fail_even_with_original_picture(cuts):
    # Arrange
    case, folder, originals = cuts
    case["rows"][0]["spec"] = "Display the open."

    # Act
    findings = check_cutouts(case, folder, originals)

    # Assert
    assert findings == ["1: spec: the PDF marks do not cover the row's words in order"]


def test_missing_record_only_returns_hint(tmp_path):
    # Arrange
    folder = tmp_path

    # Act
    findings = check_cutouts({}, folder, {})

    # Assert
    assert findings == ["No cutouts.json: PDF cut-outs were not checked."]


@pytest.mark.parametrize(
    "cuts", [("Open the display.", "Open the display.")], indirect=True
)
def test_reused_marks_fail_when_the_words_occur_twice(cuts):
    # Arrange
    case, folder, originals = cuts
    path = folder / "cutouts.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["cuts"][1]["pictures"] = record["cuts"][0]["pictures"]
    path.write_text(json.dumps(record), encoding="utf-8")
    case["rows"][1]["cutouts"] = case["rows"][0]["cutouts"]

    # Act
    findings = check_cutouts(case, folder, originals)

    # Assert
    assert findings == [
        "1: spec, 2: spec: marks reuse the same place although the words repeat in the PDF"
    ]
