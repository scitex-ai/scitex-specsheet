"""Opt-in checks match the finished proposal words and displayed check items."""

import json

import pytest
from click.testing import CliRunner
from test_build import job

from scitex_specsheet._cli import main


def configure(job, proposal, items, ending, language):
    path = job / "src/case.json"
    case = json.loads(path.read_bytes())
    case.update(version="version v1.0 2030-01-01 09:00", lang=language)
    case["rows"][0].update(proposal=proposal, proposal_source="Proposal", checks=items)
    case["rows"][1].update(
        proposal="同上。" if language == "ja" else "As above.",
        proposal_source="Proposal",
        checks=[],
    )
    path.write_text(json.dumps(case), encoding="utf-8")
    (path.parent / "config.yaml").write_text(
        "check_items:\n  ending: " + json.dumps(ending, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def test_build_and_lint_report_statement_count_and_ignore_its_words(job):
    # Arrange
    configure(
        job,
        ["Show the queue number.", "See the annex."],
        ["The queue number was checked."],
        "was checked.",
        "en",
    )
    path = job / "src/case.json"
    case = json.loads(path.read_text())
    case["rows"][0]["statements"] = [2]
    path.write_text(json.dumps(case))
    runner = CliRunner()
    # Act
    built = runner.invoke(main, ["page", "build", str(job)])
    lint = runner.invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    line = "Statements without a promise: 1 points in 1 rows"
    assert (
        built.exit_code,
        lint.exit_code,
        built.output.count(line),
        lint.output.count(line),
    ) == (0, 0, 1, 1), (built.output, lint.output)


@pytest.mark.parametrize(
    "language,proposal,ending,checks",
    [
        (
            "ja",
            "受付番号を表示する。紙に印刷する。",
            "を確認した。",
            ["受付番号の表示を確認した。", "紙への印刷を確認した。"],
        ),
        (
            "en",
            "Show the queue number. Print the receipt.",
            "was checked.",
            [
                "The queue number display was checked.",
                "The receipt printing was checked.",
            ],
        ),
    ],
)
def test_finished_checks_follow_proposal_in_each_language(
    job, language, proposal, ending, checks
):
    # Arrange
    configure(job, proposal, checks, ending, language)
    runner = CliRunner()
    # Act
    built = runner.invoke(main, ["page", "build", str(job)])
    lint = runner.invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    assert (built.exit_code, lint.exit_code) == (0, 0), (built.output, lint.output)


@pytest.mark.parametrize(
    "checks,diagnostic",
    [
        (["Receipt verified.", "Queue number verified."], "does not answer"),
        (["Queue number was seen.", "Receipt verified."], "must end"),
        (["Queue number verified."], "2 proposal sentences"),
    ],
)
def test_lint_names_bad_pairings_and_endings(job, checks, diagnostic):
    # Arrange
    configure(
        job, "Show the queue number. Print the receipt.", checks, "verified.", "en"
    )
    runner = CliRunner()
    runner.invoke(main, ["page", "build", str(job)])
    # Act
    lint = runner.invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    assert (lint.exit_code, "Row 1" in lint.output, diagnostic in lint.output) == (
        1,
        True,
        True,
    ), lint.output


def test_lint_reads_the_displayed_label(job):
    # Arrange
    configure(
        job, "Show the queue number.", ["Queue number verified."], "verified.", "en"
    )
    runner = CliRunner()
    runner.invoke(main, ["page", "build", str(job)])
    index = job / "index.html"
    index.write_text(
        index.read_text().replace(
            "<span>Queue number verified.</span>",
            "<span>Unrelated monitor verified.</span>",
        )
    )
    # Act
    lint = runner.invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    assert (lint.exit_code, "Unrelated monitor" in lint.output) == (1, True), (
        lint.output
    )


@pytest.fixture
def built_versioned_page(job):
    configure(
        job, "Show the queue number.", ["Queue number verified."], "verified.", "en"
    )
    runner = CliRunner()
    built = runner.invoke(main, ["page", "build", str(job)])
    assert built.exit_code == 0, built.output
    index = job / "index.html"
    shown = '<span class="version">version v1.0 2030-01-01 09:00</span>'
    html = index.read_text(encoding="utf-8")
    assert shown in html
    return job, index, shown, html


def test_lint_requires_a_version_on_the_finished_page(built_versioned_page):
    # Arrange
    job, index, shown, html = built_versioned_page
    index.write_text(
        html.replace(shown, '<span class="version"> </span>'), encoding="utf-8"
    )
    # Act
    lint = CliRunner().invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    assert (lint.exit_code, "finished page has no version" in lint.output) == (
        1,
        True,
    ), lint.output
