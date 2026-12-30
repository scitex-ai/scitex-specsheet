"""Daily checking uses only the files explicitly listed or scanned."""

import json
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


def test_check_all_continues_after_failures_and_records_stopped(tmp_path, monkeypatch):
    # Arrange
    home = tmp_path / "home"
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(home))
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


def test_scan_requires_complete_current_passes(tmp_path, monkeypatch):
    # Arrange
    home = tmp_path / "home"
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(home))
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


def test_check_all_reports_missing_empty_and_stale_state(tmp_path, monkeypatch):
    # Arrange
    home = tmp_path / "home"
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(home))
    runner = CliRunner()
    # Act
    never = runner.invoke(main, ["sheet", "check-all", "--last"])
    missing = runner.invoke(main, ["sheet", "check-all"])
    listing(home, [])
    empty = runner.invoke(main, ["sheet", "check-all"])
    report_path = home / "check-all.json"
    if report_path.exists():
        report = json.loads(report_path.read_bytes())
        report["at"] = (datetime.now(timezone.utc) - timedelta(hours=27)).isoformat()
        report_path.write_text(json.dumps(report), encoding="utf-8")
    stale = runner.invoke(main, ["sheet", "check-all", "--last"])
    # Assert
    assert [
        result.exit_code == 1 and text in result.output
        for result, text in [
            (never, "never run"),
            (missing, "sheets.yaml"),
            (empty, "no sheets"),
            (stale, "older than 26 hours"),
        ]
    ] == [True] * 4, [result.output for result in (never, missing, empty, stale)]


def test_check_all_displays_local_time_but_saves_utc(tmp_path, monkeypatch):
    # Arrange
    import time

    home = tmp_path / "home"
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(home))
    listing(home, [])
    runner = CliRunner()
    # Act
    try:
        with monkeypatch.context() as local:
            local.setenv("TZ", "JST-9")
            time.tzset()
            checked = runner.invoke(main, ["sheet", "check-all"])
            last = runner.invoke(main, ["sheet", "check-all", "--last"])
    finally:
        time.tzset()
    report = json.loads((home / "check-all.json").read_bytes())
    # Assert
    assert (
        report["at"].endswith("+00:00"),
        all(
            action.output.splitlines()[0].endswith("+09:00")
            for action in (checked, last)
        ),
    ) == (True, True), (checked.output, last.output)
