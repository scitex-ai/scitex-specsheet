"""Proof uses results from a real JUnit file."""

import json
import zipfile

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build

from test_build import job

REPORT = """<testsuites><testsuite timestamp="2030-01-02T15:30:00Z">
<testcase name="p"/><testcase name="f"><failure/></testcase>
<testcase name="e"><error/></testcase><testcase name="s"><skipped/></testcase>
</testsuite></testsuites>"""


def set_proof(job, expression, report, language="en"):
    path = job / "src/case.json"
    case = json.loads(path.read_bytes())
    case["lang"] = language
    case["results"] = {"server": "server.xml"}
    case["rows"][0]["proof"] = expression
    case["rows"][0]["agreed"] = [
        {
            "kind": "added",
            "state": "proposed",
            "text": "A new indicator.",
            "proof": {"text": expression},
        }
    ]
    path.write_text(json.dumps(case), encoding="utf-8")
    if report is not None:
        (path.parent / "server.xml").write_text(report, encoding="utf-8")


@pytest.mark.parametrize("language", ["en", "ja"])
def test_junit_proof_is_rendered_in_page_and_export(job, language):
    # Arrange
    template = "{server.passed} / {server.failed} / {server.skipped} / {server.date}"
    set_proof(job, template, REPORT, language)
    archive = job / "handover.zip"
    # Act
    build.run(job, True)
    build.export(job, archive)
    html = (job / "index.html").read_text()
    with zipfile.ZipFile(archive) as package:
        exported = package.read("index.html").decode()
        raw_report_included = "src/server.xml" in package.namelist()
    # Assert
    expected = "1 / 2 / 1 / 2030-01-02"
    assert (html.count(expected), exported.count(expected), raw_report_included) == (
        2,
        2,
        False,
    )


@pytest.mark.parametrize(
    "expression,report,diagnostic",
    [
        ("{missing.passed}", REPORT, "missing"),
        ("{server.passed}", None, "server.xml"),
        ("{server.passed}", "<testsuite>", "XML"),
        ("{server.passed}", "<testsuite/>", "no tests"),
        ("{server.date}", "<testsuite><testcase/></testsuite>", "timestamp"),
        (
            "{server.passed}",
            '<!DOCTYPE testsuite SYSTEM "file:///fictional"><testsuite><testcase/></testsuite>',
            "DOCTYPE",
        ),
    ],
)
def test_bad_junit_proof_stops_the_build(job, expression, report, diagnostic):
    # Arrange
    set_proof(job, expression, report)
    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])
    # Assert
    assert (result.exit_code, diagnostic in result.output) == (1, True), result.output


@pytest.mark.parametrize(
    "expression,report,diagnostic",
    [
        ("{server.pased}", REPORT, "pased"),
        (
            "{server.failed}",
            '<testsuite errors="1"><testcase name="only-pass"/></testsuite>',
            "server.xml",
        ),
        (
            "{server.failed}",
            '<testsuites failures="1"><testsuite><testcase/></testsuite></testsuites>',
            "server.xml",
        ),
    ],
)
def test_proof_refuses_typos_and_unrepresented_failures(
    job, expression, report, diagnostic
):
    # Arrange
    set_proof(job, expression, report)
    # Act
    result = CliRunner().invoke(main, ["page", "build", str(job)])
    # Assert
    assert (result.exit_code, diagnostic in result.output) == (1, True), result.output


def test_nested_summary_counts_each_failed_case_once(job):
    # Arrange
    report = (
        '<testsuites errors="1"><testsuite errors="1"><testsuite errors="1">'
        "<testcase><error/></testcase></testsuite></testsuite></testsuites>"
    )
    set_proof(job, "{server.failed} | {other.pased} | {free text}", report)
    # Act
    build.run(job, True)
    html = (job / "index.html").read_text(encoding="utf-8")
    # Assert
    assert html.count("1 | {other.pased} | {free text}") == 2
