"""Daily checking uses only the files explicitly listed or scanned."""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import yaml
from click.testing import CliRunner

from scitex_specsheet import verify_quotes, verify_sheet
from scitex_specsheet._cli import main

from test_verify import LINES_EN, LINES_JA, make


def listing(home, sheets, scan=()):
    home.mkdir(exist_ok=True)
    (home / "sheets.yaml").write_text(
        yaml.safe_dump({"sheets": sheets, "scan": list(scan)}, allow_unicode=True),
        encoding="utf-8",
    )


def test_check_all_continues_after_failures_and_records_stopped(tmp_path, specsheet_home):
    # Arrange
    home = specsheet_home
    wrong = tmp_path / "wrong"
    right = tmp_path / "right"
    wrong.mkdir()
    right.mkdir()
    bad, bad_source = make(wrong, "仕様書", LINES_JA, LINES_JA[:1])
    good, good_source = make(right, "Specification", LINES_EN, LINES_EN)
    listing(
        home,
        [
            {"name": "Changed", "ours": str(bad), "originals": [str(bad_source)]},
            {
                "name": "Missing",
                "ours": "missing.html",
                "originals": [str(good_source)],
            },
            {"name": "Stopped", "stopped": "Review paused"},
            {"name": "Good", "ours": str(good), "originals": [str(good_source)]},
        ],
    )
    before = (good.read_bytes(), good.stat().st_mtime_ns)
    runner = CliRunner()
    # Act
    checked = runner.invoke(main, ["sheet", "check-all"])
    last = runner.invoke(main, ["sheet", "check-all", "--last"])
    # Assert
    assert (
        checked.exit_code,
        last.exit_code,
        all(
            text in last.output
            for text in ("FAIL Changed", "FAIL Missing", "STOPPED Stopped", "PASS Good")
        ),
        (good.read_bytes(), good.stat().st_mtime_ns),
    ) == (1, 1, True, before), (checked.output, last.output)


def test_scan_requires_complete_current_passes(tmp_path, specsheet_home):
    # Arrange
    home = specsheet_home
    scanned = tmp_path / "scan"
    scanned.mkdir()
    sheet, spec = make(scanned, "Specification", LINES_EN, LINES_EN)
    table = scanned / "quote.html"
    table.write_text(
        f"<table><tr><th>Specification</th></tr><tr><td>{LINES_EN[0]}</td></tr></table>"
    )
    verify_quotes(table, [spec])
    verify_sheet(sheet, [spec])
    (scanned / "about.html").write_text("<p>Ordinary page.</p>")
    listing(
        home,
        [{"name": "Queue", "ours": str(sheet), "originals": [str(spec)]}],
        [str(scanned)],
    )
    # Act
    result = CliRunner().invoke(main, ["sheet", "check-all"])
    # Assert
    assert (
        result.exit_code,
        "quote.html" in result.output and "full PASS" in result.output,
        "about.html" in result.output,
        "PASS Queue" in result.output,
    ) == (1, True, False, True), result.output


def test_check_all_reports_missing_empty_and_stale_state(specsheet_home):
    # Arrange
    home = specsheet_home
    runner = CliRunner()
    # Act
    never = runner.invoke(main, ["sheet", "check-all", "--last"])
    missing = runner.invoke(main, ["sheet", "check-all"])
    listing(home, [])
    empty = runner.invoke(main, ["sheet", "check-all"])
    report_path = home / "check-all.json"
    if report_path.exists():
        report = json.loads(report_path.read_bytes())
        report["at"] = (
            (datetime.now(timezone.utc) - timedelta(hours=27))
            .isoformat()
            .replace("+00:00", "Z")
        )
        report_path.write_text(json.dumps(report), encoding="utf-8")
    stale = runner.invoke(main, ["sheet", "check-all", "--last"])
    # Assert
    assert [
        result.exit_code == 1 and text in result.output
        for result, text in [
            (never, "The sheet check has never run. Run sheet validate-all."),
            (missing, "sheets.yaml"),
            (empty, "no sheets"),
            (stale, "older than 26 hours"),
        ]
    ] == [True] * 4, [result.output for result in (never, missing, empty, stale)]


def test_check_all_displays_local_time_but_saves_utc(specsheet_home):
    # Arrange
    home = specsheet_home
    listing(home, [])
    environment = {**os.environ, "TZ": "JST-9"}
    command = [sys.executable, "-m", "scitex_specsheet", "sheet", "check-all"]

    # Act
    checked = subprocess.run(command, env=environment, capture_output=True, text=True)
    last = subprocess.run([*command, "--last"], env=environment, capture_output=True, text=True)
    report = json.loads((home / "check-all.json").read_bytes())
    # Assert
    assert (
        report["at"].endswith("+00:00"),
        all(
            action.stdout.splitlines()[0].endswith("+09:00")
            for action in (checked, last)
        ),
    ) == (True, True), (checked.stdout, last.stdout)


def _listed_sheet(tmp_path, specsheet_home, quoted=LINES_EN, **settings):
    sheet, original = make(tmp_path, "Specification", LINES_EN, quoted)
    entry = {"name": "Example", "ours": str(sheet), "originals": [str(original)]}
    listing(specsheet_home, [{**entry, **settings}])
    return sheet, original


def test_validate_all_checks_newest_matching_file(tmp_path, specsheet_home):
    # Arrange
    pattern = str(tmp_path / "issue-[0-9].htm?")
    sheet, _ = _listed_sheet(tmp_path, specsheet_home, ours=pattern)
    older = tmp_path / "issue-1.html"
    older.write_text("No specification column.", encoding="utf-8")
    os.utime(older, (1, 1))
    sheet.rename(tmp_path / "issue-2.html")

    # Act
    result = CliRunner().invoke(main, ["sheet", "validate-all"])

    # Assert
    assert result.exit_code == 0 and "PASS Example" in result.output, result.output


def test_validate_all_reports_pattern_without_a_match(tmp_path, specsheet_home):
    # Arrange
    pattern = str(tmp_path / "issue-*.html")
    _listed_sheet(tmp_path, specsheet_home, ours=pattern)

    # Act
    result = CliRunner().invoke(main, ["sheet", "validate-all"])

    # Assert
    assert result.exit_code == 1 and f"no files match: {pattern}" in result.output


def test_validate_all_marks_quotes_only_as_partial(tmp_path, specsheet_home):
    # Arrange
    sheet, _ = _listed_sheet(tmp_path, specsheet_home, mode="quotes")
    sheet.write_text(
        f"<table><tr><th>Specification</th></tr><tr><td>{LINES_EN[0]}</td></tr></table>",
        encoding="utf-8",
    )
    runner = CliRunner()

    # Act
    checked = runner.invoke(main, ["sheet", "validate-all"])
    saved = runner.invoke(main, ["sheet", "validate-all", "--last"])

    # Assert
    assert all(
        run.exit_code == 0 and "PARTIAL Example" in run.output and "PASS" not in run.output
        for run in (checked, saved)
    ), (checked.output, saved.output)


def test_validate_all_from_text_is_partial(tmp_path, specsheet_home):
    # Arrange
    _listed_sheet(tmp_path, specsheet_home, LINES_EN[1:], start=LINES_EN[1])

    # Act
    result = CliRunner().invoke(main, ["sheet", "validate-all"])

    # Assert
    assert result.exit_code == 0 and "PARTIAL Example" in result.output, result.output


def _built_copy(tmp_path, specsheet_home):
    built = tmp_path / "built.html"
    sheet, _ = _listed_sheet(tmp_path, specsheet_home, built=str(built))
    built.write_bytes(sheet.read_bytes())
    notes = tmp_path / "built.html.settled.json"
    notes.write_text("[]", encoding="utf-8")
    return sheet, built, notes


def test_validate_all_uses_notes_from_identical_built_copy(tmp_path, specsheet_home):
    # Arrange
    sheet, _, notes = _built_copy(tmp_path, specsheet_home)
    runner = CliRunner()

    # Act
    runner.invoke(main, ["sheet", "validate-all"])
    status = runner.invoke(main, ["sheet", "status", str(sheet), "--json"])

    # Assert
    assert json.loads(status.output)["record"]["notes"] == str(notes)


def test_validate_all_ignores_notes_from_different_built_copy(tmp_path, specsheet_home):
    # Arrange
    _, built, notes = _built_copy(tmp_path, specsheet_home)
    runner = CliRunner()
    runner.invoke(main, ["sheet", "validate-all"])
    built.write_text("Unrelated.", encoding="utf-8")
    notes.write_text("Invalid notes", encoding="utf-8")

    # Act
    result = runner.invoke(main, ["sheet", "validate-all"])

    # Assert
    assert result.exit_code == 0 and "PASS Example" in result.output, result.output


def test_table_displays_saved_results_without_checking_originals(tmp_path, specsheet_home):
    # Arrange
    sheet, original = _listed_sheet(tmp_path, specsheet_home)
    sheet.write_text(sheet.read_text().replace("09:00", "09:00 | 仕様書: S-2"))
    record = verify_sheet(sheet, [original])
    original.rename(tmp_path / "unavailable.md")

    # Act
    result = CliRunner().invoke(main, ["sheet", "show-table", "--json"])

    # Assert
    expected = [{
        "name": "Example", "file": str(sheet), "number": record["version"]["number"],
        "stamp": record["version"]["stamp"], "specification": "S-2",
        "result": "PASS", "checked": record["time"]
    }]
    assert (
        json.loads(result.output) if result.exit_code == 0 else result.output,
        (specsheet_home / "check-all.json").exists(),
    ) == (expected, False)


def test_table_renders_plain_columns(specsheet_home):
    # Arrange
    listing(specsheet_home, [{"name": "Paused", "stopped": "Review paused"}])

    # Act
    result = CliRunner().invoke(main, ["sheet", "show-table"])

    # Assert
    assert result.output.splitlines()[0].split("\t") == [
        "Name", "File", "Version", "Stamp", "Specification version", "Result", "Last checked"
    ]
