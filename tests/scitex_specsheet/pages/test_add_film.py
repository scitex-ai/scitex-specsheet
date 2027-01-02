"""Exercise the film importer through the page command."""

import json

import pytest
import test_build
from click.testing import CliRunner
from test_render_agreed import browser_page

from scitex_specsheet._cli import main
from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import row_keys

job = test_build.job


def finished(folder, chapters, video=b"finished film"):
    built = folder / "built"
    built.mkdir()
    (built / "film.mp4").write_bytes(video)
    (built / "chapters.json").write_text(json.dumps(chapters), encoding="utf-8")
    return built


def run(built, sheet, *args):
    return CliRunner().invoke(main, ["page", "add-film", str(built), str(sheet), *args])


def test_adding_a_film_preserves_row_activity(job, browser_page):
    # Arrange
    source = job / "src"
    path = source / "case.json"
    case = json.loads(path.read_bytes())
    case.pop("video")
    case["version"] = "Version v1.0 2030-01-01 09:00"
    for row in case["rows"]:
        row.pop("clips")
        row["checks"] = ["Check the display", "Check the light"]
    path.write_text(json.dumps(case), encoding="utf-8")
    built = finished(
        job,
        [{"title": "Display", "start": 0, "ref": "1.1"}],
        (source / "demo.mp4").read_bytes(),
    )
    build.run(job, True)
    page = browser_page
    page.goto((job / "index.html").as_uri())
    page.locator('.party label:has(input[value="vendor"])').click()
    first, second = [
        page.locator(f'input[data-item="{name}"]').first
        for name in case["rows"][0]["checks"]
    ]
    first.check()
    second.check()
    second.uncheck()
    page.evaluate("""() => {
        const prefix = document.querySelector("#notebook").dataset.prefix;
        const cell = document.querySelector("article .own");
        const base = {row:cell.dataset.row, party:"vendor", date:"2027-01-02T00:00:00.000Z"};
        localStorage.setItem(prefix+"item", JSON.stringify(
            {...base,kind:"item",op:"add",text:"Check the speaker"}));
        localStorage.setItem(prefix+"text", JSON.stringify(
            {...base,kind:"text",from:cell.dataset.text,text:"Now on the main screen."}));
    }""")
    page.locator(".rowMemo .addMemo").first.click()
    page.locator(".rowMemo textarea").first.fill("Keep this row memo.")
    page.locator(".rowMemo form button").first.click()

    # Act
    result = run(built, job)
    build.run(job, True)
    page.reload()
    page.locator(".rowMemoHistory p").first.wait_for()
    page.locator(".rowMemo .addMemo").first.click()
    page.locator(".rowMemo textarea").first.fill("New memo with a film.")
    page.locator(".rowMemo form button").first.click()
    page.screenshot(path=job / "row-activity-with-film.png")
    activity = (
        result.exit_code,
        first.is_checked(),
        second.is_checked(),
        page.locator("article")
        .first.locator('input[data-item="Check the speaker"]')
        .count(),
        page.locator("article .own p").first.inner_text().strip(),
        sorted(page.locator(".rowMemoHistory p").all_inner_texts()),
        page.locator(".rowMemo .addMemo").count(),
        page.locator("video").get_attribute("src"),
    )

    # Assert
    assert activity == (
        0,
        True,
        False,
        1,
        "Now on the main screen.",
        ["Keep this row memo.", "New memo with a film."],
        2,
        "src/film.mp4",
    )


def test_existing_film_and_records_stay_addressable(job):
    # Arrange
    source = job / "src"
    path = source / "case.json"
    case = json.loads(path.read_bytes())
    case["columns"] = [
        {"key": "spec", "label": "Specification", "print": True},
        {"key": "implementation", "label": "Implementation", "print": True},
    ]
    path.write_text(json.dumps(case), encoding="utf-8")
    ledger = job / "notes.jsonl"
    first_key = row_keys(case["rows"])[0]
    records = b"".join(
        json.dumps(record).encode() + b"\n"
        for record in [
            {"kind": "note", "file": "demo.mp4", "time": 1, "text": "Read this"},
            {"kind": "check", "row": first_key, "checked": True},
        ]
    )
    ledger.write_bytes(records)
    video = (source / "demo.mp4").read_bytes()
    (source / "demo.mp4").write_bytes(b"previous film")
    built = finished(
        job,
        [
            {"title": "Display", "start": 0, "ref": "1.1"},
            {"title": "Receipt", "start": 1},
            {"title": "End", "start": 2},
        ],
        video,
    )

    # Act
    result = run(built, job, "--row", "Receipt=1.2")
    saved = json.loads(path.read_bytes())
    built_rows = build.run(job, True)
    html = (job / "index.html").read_text(encoding="utf-8")

    # Assert
    assert (
        result.exit_code,
        result.output.strip(),
        saved["video"],
        saved["columns"][-1],
        [row["clips"][0]["title"] for row in saved["rows"]],
        len(saved["chapters"]),
        ledger.read_bytes(),
        (source / "demo.mp4").read_bytes(),
        row_keys(saved["rows"]),
        'data-time="1" data-video="demo.mp4"' in html,
        built_rows,
    ) == (
        0,
        "2 of 3 chapters stand in rows",
        "demo.mp4",
        {"key": "video", "label": "Video", "print": False},
        ["Display", "Receipt"],
        3,
        records,
        video,
        row_keys(case["rows"]),
        True,
        2,
    )


@pytest.mark.parametrize(
    "chapters,args,diagnostic",
    [
        (
            [{"title": "Demo", "start": 0}, {"title": "Demo", "start": 1}],
            [],
            "same title",
        ),
        ([{"title": "Demo", "start": 0, "ref": "9"}], [], "no row 9"),
        ([{"title": "Demo", "start": 0}], [], "No chapter belongs to a row"),
        ([{"title": "Demo", "start": 0}], ["--row", "Unknown=1"], "No such chapter"),
        ([{"title": "Demo", "start": 0}], ["--row", "Demo=9"], "no row 9"),
    ],
)
def test_invalid_mapping_changes_no_files(tmp_path, chapters, args, diagnostic):
    # Arrange
    source = tmp_path / "src"
    source.mkdir()
    original = b'{"video":"film.mp4","rows":[{"ref":"1"}]}\n'
    (source / "case.json").write_bytes(original)
    (source / "film.mp4").write_bytes(b"old film")
    built = finished(tmp_path, chapters)

    # Act
    result = run(built, source, *args)

    # Assert
    assert (
        result.exit_code,
        diagnostic in result.output,
        (source / "case.json").read_bytes(),
        (source / "film.mp4").read_bytes(),
    ) == (1, True, original, b"old film")


def test_repository_import_keeps_generated_page_and_supplemental_clip(tmp_path):
    # Arrange
    source = tmp_path / ".scitex/specsheet"
    source.mkdir(parents=True)
    old = {"id": "c1", "video": "supplement.mp4", "start": 0, "title": "Supplement"}
    case = {"lang": "ja", "rows": [{"ref": 1, "clips": [old]}]}
    (source / "case.json").write_text(json.dumps(case), encoding="utf-8")
    (source / "config.yaml").write_text(
        "columns: [{key: spec, label: 仕様書, print: true}]\n", encoding="utf-8"
    )
    page = source / "page"
    page.mkdir()
    (page / "index.html").write_text("old page", encoding="utf-8")
    built = finished(tmp_path, [{"title": "Demo", "start": 0, "ref": 1}])

    # Act
    result = run(built, tmp_path)
    saved = json.loads((source / "case.json").read_bytes())

    # Assert
    assert (
        result.exit_code,
        saved["video"],
        saved["rows"][0]["clips"],
        saved["columns"][-1],
        (page / "index.html").read_text(),
        (source / "film.mp4").read_bytes(),
    ) == (
        0,
        "film.mp4",
        [old, {"id": "c2", "start": 0, "title": "Demo"}],
        {"key": "video", "label": "動画", "print": False},
        "old page",
        b"finished film",
    )


def test_dry_run_keeps_case_and_video_untouched(tmp_path):
    # Arrange
    source = tmp_path / "src"
    source.mkdir()
    original = b'{"rows":[{"ref":"1"}]}\n'
    (source / "case.json").write_bytes(original)
    built = finished(tmp_path, [{"title": "Demo", "start": 0, "ref": "1"}])

    # Act
    result = run(built, tmp_path, "--dry-run")

    # Assert
    assert (
        result.exit_code,
        result.output.strip(),
        (source / "case.json").read_bytes(),
        (source / "film.mp4").exists(),
    ) == (0, "1 of 1 chapters would stand in rows", original, False)
