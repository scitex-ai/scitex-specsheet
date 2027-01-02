"""Check links to the results attached to a sheet."""

import json
import zipfile

import pytest
import test_build
import test_render_agreed

from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import render_marks, row_keys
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
        "src/../report.txt#place",
        "src/report.txt#step<two>",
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


def test_notes_link_and_shared_file_are_carried_in_export(job):
    # Arrange
    src = with_result(job, share=True)
    case_file = src / "case.json"
    case = json.loads(case_file.read_text(encoding="utf-8"))
    case["notes"] = [case["rows"][0]["implementation"]]
    case["rows"][0]["implementation"] = "Read the display."
    case_file.write_text(json.dumps(case), encoding="utf-8")
    archive = job / "shared.zip"
    # Act
    build.run(job, True)
    build.export(job, archive)
    page = (job / "index.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(archive) as exported:
        shared = exported.read("index.html").decode("utf-8")
        report = exported.read("src/report.txt")
    link = '<footer><p><a class="resultLink" href="src/report.txt"'
    # Assert
    assert (link in page, link in shared, report) == (True, True, b"Sample reading")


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


def write_edits(src, *edits):
    case = json.loads((src / "case.json").read_text(encoding="utf-8"))
    row = row_keys(case["rows"])[0]
    records = [
        {"kind": "text", "row": row, "text": text, "date": date} for date, text in edits
    ]
    (src / "records.json").write_text(
        json.dumps({"format": "specsheet-notes/v2", "checks": records}),
        encoding="utf-8",
    )


def test_saved_http_link_warns_and_builds(job, capsys):
    # Arrange
    src = job / "src"
    text = "[Old manual](http://example.org/manual)"
    write_edits(src, ("2030-01-01T00:00:00Z", text))
    # Act
    build.run(job, True)
    html = (job / "index.html").read_text(encoding="utf-8")
    # Assert
    assert (text in html, "invalid result link" in capsys.readouterr().err) == (
        True,
        True,
    )


def test_removed_saved_attachment_can_still_be_exported(job, capsys):
    # Arrange
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["documents"] = {"reading.txt": {"share": True}}
    path.write_text(json.dumps(case), encoding="utf-8")
    reading = src / "reading.txt"
    reading.write_text("A sample reading.", encoding="utf-8")
    write_edits(src, ("2030-01-01T00:00:00Z", "[Reading](src/reading.txt)"))
    build.run(job, True)
    reading.rename(src / "renamed.txt")
    archive = job / "result.zip"
    # Act
    build.lint(job)
    build.export(job, archive)
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        html = package.read("index.html")
    # Assert
    assert (
        "src/reading.txt" in names,
        b'id="resultLinkFiles"' in html,
        "result link reading.txt" in capsys.readouterr().err,
    ) == (False, False, True)


def test_export_checks_the_text_of_an_invalid_saved_link(job):
    # Arrange
    write_edits(job / "src", ("2030-01-01T00:00:00Z", "[x](c:/社内確認用)"))
    build.run(job, True)
    # Act
    with pytest.raises(ValueError, match="review internal wording: 社内確認用"):
        # Assert
        build.export(job, job / "result.zip")


def test_export_keeps_a_real_https_link_in_a_saved_edit(job):
    # Arrange
    link = "[Reading](https://example.org/社内確認用)"
    write_edits(job / "src", ("2030-01-01T00:00:00Z", link))
    build.run(job, True)
    archive = job / "result.zip"
    # Act
    build.export(job, archive)
    with zipfile.ZipFile(archive) as package:
        html = package.read("index.html").decode("utf-8")
    # Assert
    assert link in html


def test_only_newest_saved_edit_supplies_result_files(tmp_path, capsys):
    # Arrange
    case = {"rows": [test_build.row("1.1", "Show the queue number.", 0)]}
    (tmp_path / "case.json").write_text(json.dumps(case), encoding="utf-8")
    (tmp_path / "current.txt").touch()
    write_edits(
        tmp_path,
        ("2030-01-02T00:00:00Z", "[Current](src/current.txt)"),
        ("2030-01-01T00:00:00Z", "[Earlier](src/missing.txt)"),
    )
    # Act
    files = result_files(case, tmp_path, warn=True)
    # Assert
    assert (files, capsys.readouterr().err) == (["current.txt"], "")


@pytest.mark.parametrize("key", ["implementation", "proof"])
def test_case_link_builds_as_text_with_warning(job, key, capsys):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    link = "[Reading](src/missing.txt)"
    case["rows"][0][key] = link
    path.write_text(json.dumps(case), encoding="utf-8")
    # Act
    build.run(job, True)
    html = (job / "index.html").read_text(encoding="utf-8")
    # Assert
    assert (
        f"<p>{link}</p>" in html,
        "result link missing.txt" in capsys.readouterr().err,
    ) == (True, True)


@pytest.mark.parametrize("export", [False, True])
def test_invalid_case_link_stops_check_or_export(job, export):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["implementation"] = "[Reading](src/missing.txt)"
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(job, True)
    commands = {False: (build.lint, (job,)), True: (build.export, (job, job / "result.zip"))}
    command, args = commands[export]
    # Act
    with pytest.raises(ValueError, match="result link missing.txt"):
        # Assert
        command(*args)


@pytest.mark.parametrize("suffix", ["csv", "txt", "md", "json"])
def test_linked_text_is_checked_before_sharing(tmp_path, suffix):
    # Arrange
    name = f"report.{suffix}"
    case = {
        "rows": [{"implementation": f"[Reading](src/{name})"}],
        "documents": {name: {"share": True}},
    }
    (tmp_path / name).write_text("社内確認用", encoding="utf-8")
    # Act
    with pytest.raises(ValueError, match="review internal wording"):
        # Assert
        result_files(case, tmp_path, sharing=True)


def test_linked_svg_is_checked_as_picture(tmp_path):
    # Arrange
    case = {"rows": [{"implementation": "[Picture](src/diagram.svg)"}]}
    (tmp_path / "diagram.svg").write_text("This is not a picture.", encoding="utf-8")
    # Act
    with pytest.raises(ValueError, match="not a plain svg picture"):
        # Assert
        result_files(case, tmp_path)


def build_editable_result(job):
    src = with_result(job)
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["implementation"] = f"{TARGET}\nInitial reading"
    case["version"] = "version v1.0 2030-01-01 09:00"
    case["lang"] = "en"
    case["rows"][0]["checks"] = ["The sample result is readable."]
    case["rows"][1]["checks"] = ["The receipt is legible."]
    path.write_text(json.dumps(case), encoding="utf-8")
    return build.run(job, True)


@pytest.mark.parametrize(
    "local_link",
    [
        TARGET,
        "[Sample result](src/report.txt#step_two_)",
        "[Sample result](src/report.txt#step%3Ctwo%3E)",
        "[Sample result](src/report.txt#step`two`)",
        "[Sample result](src/report.txt#sample)",
        "[Sample result](src/report.txt#step**two**)",
    ],
)
def test_result_links_render_the_same_after_editing(job, browser_page, local_link):
    # Arrange
    build_editable_result(job)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    page.locator('label:has(input[name="party"][value="vendor"])').click()
    own = page.locator("article[data-row] .own").first
    expected = f"{local_link}\n[Public result](https://example.org/report?lang=en&mode=plain)\n{BRACKETS}"
    # Act
    own.locator("p").last.dblclick()
    editor = own.locator("textarea")
    editor.fill(expected)
    editor.press("Control+Enter")
    rendered = own.locator("p").evaluate("node => node.outerHTML")
    # Assert
    assert rendered == render_marks(expected)


def test_result_link_fragment_survives_build_and_lint(job):
    # Arrange
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    address = "src/reading.html#step-comparison"
    case["rows"][0]["proof"] = [f"See [the comparison]({address})"]
    path.write_text(json.dumps(case), encoding="utf-8")
    (src / "reading.html").write_text(
        '<h1 id="step-comparison">Comparison</h1>', encoding="utf-8"
    )

    # Act
    built = build.run(job, True)
    linted = build.lint(job, internal=True)
    page = (job / "index.html").read_text(encoding="utf-8")

    # Assert
    assert (built, linted, f'href="{address}"' in page) == (2, 2, True)


@pytest.mark.parametrize(
    "fragment", ["step**two**", "step`two`", "step_two_", "step%3Ctwo%3E"]
)
def test_inline_marks_preserve_result_link_address(fragment):
    # Arrange
    address = f"src/reading.html#{fragment}"
    text = f"**See [the **comparison**]({address})**"

    # Act
    rendered = render_marks(text)

    # Assert
    assert rendered == (
        f'<p><b>See <a class="resultLink" href="{address}" target="_blank" rel="noopener">'
        "the <b>comparison</b></a></b></p>"
    )
