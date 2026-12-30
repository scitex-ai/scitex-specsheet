import shutil

import pymupdf
import pytest

from scitex_specsheet import source
from scitex_specsheet.pages import quotes

RAW = "\uf0b7"
SHOWN = "•"
SENTENCE = "Open the window."


def write_pdf(path, lines, sign):
    """Give an invented PDF's @ glyph an explicit Unicode value."""
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), "\n".join(lines))
        cmap = document.get_new_xref()
        document.update_object(cmap, "<<>>")
        document.update_stream(
            cmap,
            f"""
/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CMapName /ExampleUnicode def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<40> <{ord(sign):04X}>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end
""".encode("ascii"),
        )
        document.xref_set_key(page.get_fonts()[0][0], "ToUnicode", f"{cmap} 0 R")
        document.save(path)


needs_pdftotext = pytest.mark.skipif(
    not shutil.which("pdftotext"),
    reason="pdftotext is required to read the invented PDF",
)


@needs_pdftotext
@pytest.mark.parametrize(
    "source_sign,row_sign", [(RAW, SHOWN), (RAW, RAW), (SHOWN, RAW)]
)
def test_pdf_quote_matches_raw_and_displayed_bullets(tmp_path, source_sign, row_sign):
    # Arrange
    write_pdf(tmp_path / "spec.pdf", [f"1. @ {SENTENCE}"], source_sign)
    case = {
        "spec_text": "spec.pdf",
        "rows": [{"ref": "1.", "spec": f"{row_sign} {SENTENCE}"}],
    }
    # Act
    result = quotes.check_verbatim(case, tmp_path), quotes.not_quoted(case, tmp_path)
    # Assert
    size = len(f"1.{SHOWN}{SENTENCE.replace(' ', '')}")
    assert result == (1, {"spec.pdf": (size, size, [])})


@needs_pdftotext
def test_pdf_quote_rejects_a_different_bullet(tmp_path):
    # Arrange
    write_pdf(tmp_path / "spec.pdf", [f"1. @ {SENTENCE}"], RAW)
    case = {"spec_text": "spec.pdf", "rows": [{"ref": "1.", "spec": f"● {SENTENCE}"}]}
    # Act
    error = pytest.raises(ValueError, match=r"differs from spec\.pdf at character 1")
    # Assert
    with error:
        quotes.check_verbatim(case, tmp_path)


@needs_pdftotext
def test_not_quoted_counts_a_missing_bullet(tmp_path):
    # Arrange
    write_pdf(tmp_path / "spec.pdf", [f"1. @ {SENTENCE}"], RAW)
    case = {"spec_text": "spec.pdf", "rows": [{"ref": "1.", "spec": SENTENCE}]}
    # Act
    quoted, total, gaps = quotes.not_quoted(case, tmp_path)["spec.pdf"]
    # Assert
    assert (total - quoted, gaps) == (1, [SHOWN])


@needs_pdftotext
def test_pdf_start_and_ignored_footnote_match_the_displayed_bullets(tmp_path):
    # Arrange
    write_pdf(
        tmp_path / "spec.pdf",
        ["Intro", "1. @ Start", "@ Footnote", "the timer."],
        RAW,
    )
    case = {
        "spec_text": {
            "file": "spec.pdf",
            "from": "1. • Start",
            "ignore_lines": ["• Footnote"],
        },
        "rows": [
            {"ref": "1.", "spec": "• Start the timer."},
            {"ref": "脚注", "spec": "• Footnote"},
        ],
    }
    # Act
    count = quotes.check_verbatim(case, tmp_path)
    report = quotes.not_quoted(case, tmp_path)
    # Assert
    assert (count, [gaps for _, _, gaps in report.values()]) == (2, [[], []])


def test_markdown_columns_headings_and_picture_words_use_the_live_translation(tmp_path):
    # Arrange
    raw, shown = "\ue000", "◇"
    (tmp_path / "spec.md").write_text(
        f"{raw} 1. {raw} Heading\n{SENTENCE}", encoding="utf-8"
    )
    for name in ("proposal.md", "capability.md"):
        (tmp_path / name).write_text(f"{raw} {SENTENCE}", encoding="utf-8")
    case = {
        "spec_text": "spec.md",
        "proposal_text": "proposal.md",
        "capability_text": "capability.md",
        "spec_pictures": [
            {"file": "picture.pdf", "page": 1, "words": [f"{raw} Diagram"]}
        ],
        "rows": [
            {
                "ref": f"{shown} 1.",
                "group": f"{shown} Heading",
                "spec": SENTENCE,
                "proposal": f"{shown} {SENTENCE}",
                "capability": f"- {shown} {SENTENCE}",
            },
            {"ref": "", "spec": f"{shown} Diagram"},
        ],
    }
    # Act
    previous = source.BULLETS
    source.BULLETS = {**previous, ord(raw): shown}
    try:
        count = quotes.check_verbatim(case, tmp_path)
        _, _, gaps = quotes.not_quoted(case, tmp_path)["spec.md"]
    finally:
        source.BULLETS = previous
    # Assert
    assert (count, gaps) == (2, [])


@needs_pdftotext
@pytest.mark.parametrize(
    "source_sign,row_sign", [("\u2f08", "人"), ("\u2f08", "\u2f08"), ("人", "\u2f08")]
)
def test_pdf_quote_matches_kanji_stored_as_their_radicals(tmp_path, source_sign, row_sign):
    # Arrange
    write_pdf(tmp_path / "spec.pdf", [f"1. @ {SENTENCE}"], source_sign)
    case = {
        "spec_text": "spec.pdf",
        "rows": [{"ref": "1.", "spec": f"{row_sign} {SENTENCE}"}],
    }
    # Act
    result = quotes.check_verbatim(case, tmp_path), quotes.not_quoted(case, tmp_path)
    # Assert
    size = len(f"1.人{SENTENCE.replace(' ', '')}")
    assert result == (1, {"spec.pdf": (size, size, [])})
