"""Check links to the results attached to a sheet."""

import json
import zipfile

import pytest
import test_build
import test_render_agreed

from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import render_marks
from scitex_specsheet.pages.result_links import link_html, result_files, words_only

job = test_build.job
browser_page = test_render_agreed.browser_page
TARGET = "[Sample result](src/report.txt)"
BRACKETS = "配列[0](説明) [1](注)"


def with_result(job, *, share=False):
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["implementation"] = TARGET
    case["documents"] = {"report.txt": {"share": share}}
    path.write_text(json.dumps(case), encoding="utf-8")
    (src / "report.txt").write_text("Sample reading", encoding="utf-8")
    return src


@pytest.mark.parametrize(
    "address",
    [
        "http://example.org",
        "//example.org",
        "javascript:x",
        "../a.pdf",
        "src/../a.pdf",
        "file.pdf",
        "file.PDF",
        r"folder\result",
        "src/../report.txt",
        "/report.txt",
    ],
)
def test_result_links_refuse_other_targets(tmp_path, address):
    # Arrange
    case = {"rows": [{"implementation": f"[Sample result]({address})"}]}
    # Act
    with pytest.raises(ValueError, match="invalid result link"):
        # Assert
        result_files(case, tmp_path)


def test_bracketed_notes_are_literal(tmp_path):
    # Arrange
    case = {"rows": [{"implementation": BRACKETS}]}

    # Act
    files = result_files(case, tmp_path)

    # Assert
    assert (files, link_html(BRACKETS), words_only(BRACKETS)) == (
        [],
        BRACKETS,
        BRACKETS,
    )


@pytest.fixture(params=["missing", "symlink"])
def unavailable_result(tmp_path, request):
    if request.param == "symlink":
        source = tmp_path / "original.txt"
        source.touch()
        (tmp_path / "report.txt").symlink_to(source)
    yield tmp_path


def test_result_links_need_a_real_file(unavailable_result):
    # Arrange
    case = {"rows": [{"implementation": TARGET}]}
    # Act
    with pytest.raises(ValueError, match="real file in src/"):
        # Assert
        result_files(case, unavailable_result)


def test_unshared_result_cannot_be_exported(job):
    # Arrange
    with_result(job)
    build.run(job, True)
    # Act
    with pytest.raises(ValueError, match="share: true to export report.txt"):
        # Assert
        build.export(job, job / "result.zip")


def test_shared_result_is_included_in_export(job):
    # Arrange
    with_result(job, share=True)
    build.run(job, True)
    archive = job / "result.zip"
    # Act
    build.export(job, archive)
    with zipfile.ZipFile(archive) as package:
        contents = package.read("src/report.txt")
    # Assert
    assert contents == b"Sample reading"


def test_linked_html_must_be_self_contained(tmp_path):
    # Arrange
    case = {"rows": [{"implementation": "[Sample result](src/report.html)"}]}
    (tmp_path / "report.html").write_text('<img src="reading.png">', encoding="utf-8")
    # Act
    with pytest.raises(ValueError, match="self-contained HTML file"):
        # Assert
        result_files(case, tmp_path)


def test_linked_html_is_checked_for_wording(tmp_path):
    # Arrange
    case = {"rows": [{"implementation": "[Sample result](src/report.html)"}]}
    (tmp_path / "report.html").write_text("<p>社内確認用</p>", encoding="utf-8")
    # Act
    with pytest.raises(ValueError, match="report.html: review internal wording"):
        # Assert
        result_files(case, tmp_path, wording=True)


def test_comparison_reads_only_the_link_words():
    # Arrange
    tick = "[x] Read the [sample result](src/report.txt)."
    # Act
    text = words_only(tick)
    # Assert
    assert text == "[x] Read the sample result."


def test_result_links_render_the_same_after_editing(job, browser_page):
    # Arrange
    src = with_result(job)
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["implementation"] = f"{TARGET}\nInitial reading"
    case["version"] = "version v1.0 2030-01-01 09:00"
    case["lang"] = "en"
    case["rows"][0]["checks"] = ["The sample result is readable."]
    case["rows"][1]["checks"] = ["The receipt is legible."]
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(job, True)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    page.locator('label:has(input[name="party"][value="vendor"])').click()
    own = page.locator("article[data-row] .own").first
    expected = f"{TARGET}\n[Public result](https://example.org/report?lang=en&mode=plain)\n{BRACKETS}"
    # Act
    own.locator("p").last.dblclick()
    editor = own.locator("textarea")
    editor.fill(expected)
    editor.press("Control+Enter")
    rendered = own.locator("p").evaluate("node => node.outerHTML")
    # Assert
    assert rendered == render_marks(expected)
