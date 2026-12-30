"""The PDF reader: signs that look the same are the same, and page numbers are not text."""

import pymupdf
import pytest

from scitex_specsheet import source, verify


@pytest.mark.parametrize(
    "stored, seen", [("\u2f64", "用"), ("\u2f00", "一"), ("\u2f3e", "戸"), ("\u2fca", "黒"), ("\u2ed8", "青")]
)
def test_a_radical_code_is_read_as_the_kanji_it_shows(stored, seen):
    # Arrange
    text = f"利{stored}する"
    # Act
    got = verify.squeeze(text)
    # Assert
    assert got == f"利{seen}する"


def test_a_different_kanji_stays_different():
    # Arrange
    ours, theirs = "未来", "末来"
    # Act
    same = verify.squeeze(ours) == verify.squeeze(theirs)
    # Assert
    assert not same


def page_with(*lines):
    page = pymupdf.open().new_page(width=595, height=842)
    for y, text in lines:
        page.insert_text((290, y), text, fontsize=9)
    return page


def test_a_number_at_89_percent_is_the_page_number_when_it_is_the_lowest_line():
    # Arrange
    page = page_with((400, "text"), (842 * 0.9, "12"))
    # Act
    got = source.page_numbers(page)
    # Assert
    assert got == {"12": 1}


def test_a_number_at_89_percent_with_text_below_it_is_text():
    # Arrange
    page = page_with((842 * 0.9, "12"), (842 * 0.96, "a last line"))
    # Act
    got = source.page_numbers(page)
    # Assert
    assert not got
