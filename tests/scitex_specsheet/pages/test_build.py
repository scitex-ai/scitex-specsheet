import hashlib
import json
import re
import shutil
import subprocess
import zipfile

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main
from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages import build
from scitex_specsheet.pages._table import row_keys
from scitex_specsheet.pages.bare import bare
from scitex_specsheet.pages.columns import form_columns
from scitex_specsheet.pages.render import TEMPLATE

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg"), reason="ffmpeg is needed to make the sample video"
)

SPEC = """# Queue kiosk

1.1 The kiosk shall show the queue number.

1.2 The kiosk shall print a receipt.
"""


def row(ref, spec, start):
    return {
        "group": "Kiosk",
        "ref": ref,
        "source": "Specification",
        "spec": spec,
        "proposal_source": "",
        "proposal": "",
        "status": "shown",
        "implementation": "- Shown on the main screen.",
        "clips": [
            {"id": "c" + ref.replace(".", "-"), "start": start, "title": "Scene " + ref}
        ],
    }


@pytest.fixture
def job(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=gray:s=320x180:d=4",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(src / "demo.mp4"),
        ],
        check=True,
        timeout=60,
    )
    (src / "spec.md").write_text(SPEC, encoding="utf-8")
    case = {
        "client": "Example Library",
        "vendor": "Sample Maker",
        "project": "Queue kiosk",
        "title": "Reading sheet",
        "date": "Reading meeting",
        "video": "demo.mp4",
        "spec_text": "spec.md",
        "rows": [
            row("1.1", "The kiosk shall show the queue number.", 0),
            row("1.2", "The kiosk shall print a receipt.", 2),
        ],
    }
    (src / "case.json").write_text(json.dumps(case), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    "ref,versions,expected",
    [
        ("1.1", (), False),
        ("1.1a", (), True),
        ("1.1a", ("v1 & draft",), False),
        ("1.1a", ("v2",), True),
    ],
)
def test_build_warns_about_former_rows_without_a_current_name(
    job, capsys, ref, versions, expected
):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["version"] = "v1 & draft"
    path.write_text(json.dumps(case), encoding="utf-8")
    old = row_keys(case["rows"])[0]
    build.run(job, True)
    capsys.readouterr()
    case["version"] = "v2"
    case["rows"][0]["ref"] = ref
    current = row_keys(case["rows"])[0]
    (job / "src/row_was.json").write_text(
        json.dumps({old: dict.fromkeys(versions, current)}), encoding="utf-8"
    )
    path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    build.run(job, True)
    warnings = capsys.readouterr().err

    # Assert
    assert (
        f"former rows without a current name: {old}. Their ticks will not show"
        in warnings
    ) is expected


def test_build_writes_a_page_with_both_parties_named(job):
    # Arrange
    folder = job
    # Act
    rows = build.run(folder, True)
    page = (folder / "index.html").read_text(encoding="utf-8")
    # Assert
    assert (
        rows,
        "Sample Maker" in page,
        "Example Library" in page,
        'id="notebook"' in page,
    ) == (2, True, True, True)


@pytest.mark.parametrize(
    "command,flags,code",
    [("build", [], 0), ("lint", ["--internal"], 1)],
)
def test_page_commands_report_unknown_fields(job, command, flags, code):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["proof_source"] = "Omit this value"
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(job, build=True)

    # Act
    result = CliRunner().invoke(main, ["page", command, *flags, str(job)])

    # Assert
    assert (
        result.exit_code,
        "case.rows[1].proof_source: unknown, ignored" in result.output,
        "Omit this value" in result.output,
    ) == (code, True, False)


def test_page_check_warns_about_unknown_fields(job, capsys):
    # Arrange
    build.run(job, build=True)
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["rows"][0]["proof_source"] = "Omit this value"
    path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    count = build.run(job)
    warning = capsys.readouterr().err

    # Assert
    assert (count, warning.splitlines()[0]) == (
        2,
        "Warning: case.rows[1].proof_source: unknown, ignored. Did you mean proposal_source?",
    )


@pytest.fixture
def draft_with_missing_original(job):
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["spec_text"] = "pending.md"
    path.write_text(json.dumps(case), encoding="utf-8")
    rows = build.run(job, True)
    return job, rows


def test_missing_original_is_marked_on_the_draft(draft_with_missing_original):
    # Arrange
    job, rows = draft_with_missing_original
    # Act
    page = (job / "index.html").read_text(encoding="utf-8")
    # Assert
    assert (
        rows,
        '<p id="quoted" class=short>Source: registered document. '
        "The quoted text does not match the original.</p>" in page,
    ) == (2, True)


def test_missing_original_allows_internal_lint(draft_with_missing_original):
    # Arrange
    job, _ = draft_with_missing_original
    # Act
    result = CliRunner().invoke(main, ["page", "lint", "--internal", str(job)])
    # Assert
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("verb,options", [("lint", []), ("export", ["--zip", "{archive}"])])
def test_missing_original_blocks_public_checks(draft_with_missing_original, verb, options):
    # Arrange
    job, _ = draft_with_missing_original
    archive = job / "hand-over.zip"
    arguments = [option.format(archive=archive) for option in options]
    command = ["page", verb, str(job), *arguments]
    # Act
    result = CliRunner().invoke(main, command)
    # Assert
    assert (
        result.exit_code,
        "pending.md: put a real source file in src/ or correct spec_text" in result.output,
        archive.exists(),
    ) == (1, True, False), result.output


def test_export_packs_the_page_with_its_video(job, tmp_path):
    # Arrange
    build.run(job, True)
    archive = tmp_path / "hand-over.zip"
    # Act
    build.export(job, archive)
    # Assert
    assert {"index.html", "src/demo.mp4"} <= set(zipfile.ZipFile(archive).namelist())


def test_technical_proposal_zip_contains_only_proposal_content(job):
    # Arrange
    markers = (
        "HiddenCheckMarker", "HiddenMemoMarker", "HiddenRecordMarker", "HiddenClipMarker"
    )
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case.update(lang="en", version="1.0")
    case["rows"][0].update(checks=[markers[0]], implementation="- [x] Shown on screen.")
    case["rows"][1]["checks"] = [markers[0]]
    case["rows"][0]["clips"][0]["title"] = markers[3]
    case["notes"] = [markers[1]]
    path.write_text(json.dumps(case), encoding="utf-8")
    (job / "src/records.json").write_text(
        json.dumps({
            "format": "specsheet-notes/v2",
            "notes": [{"text": markers[1]}],
            "checks": [{"kind": "text", "row": "1.1", "text": markers[2], "date": "2030-01-01"}],
        }),
        encoding="utf-8",
    )
    build.run(job, True)
    archive = job / "proposal.zip"

    # Act
    build.export(job, archive, form="technical-proposal")
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        packed = b"\n".join(name.encode() + b" " + package.read(name) for name in names)
        page = package.read("index.html")

    # Assert
    assert (
        [marker for marker in (*markers, "demo.mp4", "records.json", "src/memo.js", "src/marks.js") if marker.encode() in packed],
        b"Shown on screen." in page,
    ) == ([], True)


def test_technical_proposal_exports_a_link_from_an_implementation_list(job):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["columns"] = form_columns("en")
    case["documents"] = {"result.txt": {"share": True}}
    case["rows"][0]["implementation"] = ["[x] Checked the [display](src/result.txt)."]
    path.write_text(json.dumps(case), encoding="utf-8")
    report = b"The display showed 10.\n"
    (path.parent / "result.txt").write_bytes(report)
    archive = job / "proposal.zip"
    build.run(job, True)

    # Act
    build.export(job, archive, form="technical-proposal")
    with zipfile.ZipFile(archive) as package:
        page = package.read("index.html")
        linked_report = package.read("src/result.txt")

    # Assert
    assert (b'href="src/result.txt"' in page, linked_report) == (True, report)


@pytest.mark.parametrize(
    "name", ["notes.jsonl", "row_was.json", "reading.zip", "demo.mp4"]
)
def test_technical_proposal_rejects_a_link_to_reading_material(job, name):
    # Arrange
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["documents"] = {name: {"share": True}}
    case["rows"][0]["implementation"] = f"- [x] Open the [record](src/{name})."
    path.write_text(json.dumps(case), encoding="utf-8")
    (src / "notes.jsonl").write_text('{"text":"Review marker"}\n', encoding="utf-8")
    (src / "row_was.json").write_text("{}", encoding="utf-8")
    with zipfile.ZipFile(src / "reading.zip", "w") as reading:
        reading.writestr("notes.jsonl", '{"text":"Review marker"}\n')
    archive = job / "proposal.zip"
    build.run(job, True)

    # Act
    result = CliRunner().invoke(
        main,
        [
            "page",
            "export",
            str(job),
            "--zip",
            str(archive),
            "--form",
            "technical-proposal",
        ],
    )

    # Assert
    assert (
        result.exit_code,
        f"{name}: remove the link to export a technical proposal" in result.output,
        archive.exists(),
    ) == (1, True, False), result.output



@pytest.mark.parametrize(
    "destination, source_field, row_text",
    [
        ("link", "spec_text", {}),
        ("renamed", "spec_text", {}),
        ("proof", "spec_text", {}),
        (
            "link",
            "capability_text",
            {
                "capability": "The kiosk shall show the queue number.",
                "capability_source": "Requirements",
            },
        ),
    ],
)
def test_technical_proposal_omits_a_shared_source_pdf(
    job, destination, source_field, row_text
):
    # Arrange
    src = job / "src"
    source = "requirements.pdf"
    pdf = load_pymupdf()
    with pdf.open() as document:
        page = document.new_page()
        page.insert_text((52, 52), "\n".join(SPEC.splitlines()[2:]))
        document.save(src / source)
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case[source_field] = source
    case["rows"][0].update(row_text)
    alias = "display.pdf"
    shutil.copyfile(src / source, src / alias)
    digest = hashlib.sha256((src / source).read_bytes()).hexdigest()
    case["documents"] = {
        name: {"share": True, "sha256": digest} for name in (source, alias)
    }
    case["rows"][0].update(
        {
            "link": {"implementation": f"Shown in the [source](src/{source})."},
            "renamed": {"implementation": f"Shown in the [source](src/{alias})."},
            "proof": {
                "proof": {
                    "text": "Display tested.",
                    "files": [{"file": source, "page": 1}],
                }
            },
        }[destination]
    )
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(job, True)
    archive = job / "proposal.zip"
    omitted = alias if destination == "renamed" else source

    # Act
    result = CliRunner().invoke(
        main,
        [
            "page",
            "export",
            str(job),
            "--zip",
            str(archive),
            "--form",
            "technical-proposal",
        ],
    )
    with zipfile.ZipFile(archive) as package:
        included = {source, alias} & {
            name.removeprefix("src/") for name in package.namelist()
        }
        dangling = f"href={chr(34)}src/{omitted}".encode() in package.read("index.html")

    # Assert
    assert (
        result.exit_code,
        f"left out source document {omitted}" in result.output,
        included,
        dangling,
    ) == (0, True, set(), False), result.output


def built(folder, **extra):
    """The text of every file of a page built with both optional columns."""
    path = folder / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case.update(version="version v1.0 2030-01-01 09:00", **extra)
    for each in case["rows"]:
        each["checks"] = (
            ["Number seen"] if extra.get("lang") != "ja" else ["番号を見た"]
        )
    path.write_text(json.dumps(case), encoding="utf-8")
    build.run(folder, True)
    return {
        name: (folder / name).read_text(encoding="utf-8")
        for name in (
            "index.html",
            "src/viewer.js",
            "src/memo.js",
            "src/marks.js",
            "src/viewer.css",
        )
    }


def test_a_page_is_english_unless_the_case_says_japanese(job):
    # Arrange
    folder = job
    # Act
    page = built(folder)["index.html"]
    # Assert
    assert ('<html lang="en">' in page, ">Implementation<" in page, "実装" in page) == (
        True,
        True,
        False,
    )


def test_a_japanese_case_gets_the_files_as_they_are(job):
    # Arrange
    name = "viewer.js"
    # Act
    files = built(job, lang="ja")
    # Assert
    assert files["src/" + name] == (TEMPLATE / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_download_names_are_english_in_both_languages(job, lang):
    # Arrange
    expected = {
        'base+"-notes-"+records.size+".txt"',
        'base+"-notes-shared.json"',
        'filenameStem(document.title)+"-checks-"+t+".md"',
    }
    # Act
    memo = built(job, lang=lang)["src/memo.js"]
    # Assert
    assert {expression for expression in expected if expression in memo} == expected


def test_an_english_page_keeps_the_japanese_words_of_the_records(job):
    # Arrange
    stored = (
        f'data-item="{build.LAST_CHECK}"><span>Confirmed: meets the requirement</span>'
    )
    # Act
    page = built(job)["index.html"]
    # Assert
    assert stored in page


# Japanese that stays in an English page: words held in records, the confirmation
# file the other side imports, and marks read from text that people type.
KEPT = re.compile(
    "|".join(
        [
            "仕様を満たすと確認した",
            "一緒に確認した",
            "確認事項のお知らせ",
            "動画へのメモおわり",
            "動画へのメモ",
            "実装おわり",
            "実装",
            "取消",
            "追加",
            "変更",
            "削除",
            "並べ替え",
            "届いた文",
            "状態：",
            "した",
            "対応した",
            "まだ実装していない",
            "まだ対応していない",
            r"\[ァ-ヶ\]",
        ]
    )
)


def test_an_english_page_shows_no_other_japanese(job):
    # Arrange
    files = built(job)
    # Act
    code = [
        bare(name, text.encode()).decode() if name.endswith((".js", ".css")) else text
        for name, text in files.items()
    ]
    left = sorted(
        {
            word
            for text in code
            for word in re.findall(r"[ぁ-んァ-ヶ一-龠]+", KEPT.sub("", text))
        }
    )
    # Assert
    assert left == []


@pytest.mark.parametrize("video", [{}, {"video": ""}])
def test_completed_sheet_without_video_builds_and_exports(tmp_path, video):
    # Arrange
    folder = tmp_path
    src = folder / "src"
    src.mkdir()
    rows = [
        row(str(i), f"The kiosk shall show number {i}.", 0)
        for i in range(1, 25)
    ]
    for item in rows:
        item.pop("clips")
    (src / "spec.md").write_text("\n\n".join(f"{item['ref']} {item['spec']}" for item in rows))
    case = {
        "spec_text": "spec.md",
        "client": "Example Library",
        "vendor": "Sample Maker",
        "project": "Queue kiosk",
        "title": "Reading sheet",
        "date": "Reading meeting",
        "draft": False,
        "rows": rows,
        **video,
    }
    (src / "case.json").write_text(json.dumps(case))
    archive = folder / "sheet.zip"

    # Act
    result = build.run(folder, True), build.run(folder), build.export(folder, archive)
    with zipfile.ZipFile(archive) as exported:
        assets = [name for name in exported.namelist() if name.endswith(".mp4")]

    # Assert
    assert (result, assets) == ((24, 24, 24), [])


def test_proof_list_images_render_with_implementation_images_and_export(job):
    # Arrange
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["columns"] = form_columns("en")
    case["rows"][0]["implementation"] += "\n![Work](src/work.svg)"
    case["rows"][0]["proof"] = [
        "See [reading](src/reading.md)\n![Reading](src/reading.svg)",
        {"text": "![Display](src/display.svg)"},
    ]
    case["documents"] = {"reading.md": {"share": True}}
    path.write_text(json.dumps(case), encoding="utf-8")
    (src / "reading.md").write_text("The kiosk displayed a number.", encoding="utf-8")
    picture = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        '<rect width="10" height="10"/></svg>'
    )
    for name in ("work", "reading", "display"):
        (src / f"{name}.svg").write_text(picture, encoding="utf-8")
    archive = job / "copy.zip"

    # Act
    built = build.run(job, True)
    linted = build.lint(job, internal=True)
    html = (job / "index.html").read_text(encoding="utf-8")
    build.export(job, archive)
    with zipfile.ZipFile(archive) as bundle:
        included = {name for name in bundle.namelist() if name.endswith(".svg")}
    proof = re.search(r'<ul class="proofPoints">(.*?)</ul>', html, re.DOTALL)

    # Assert
    assert (
        built,
        linted,
        re.findall(r'<img src="(src/[^"]+\.svg)"', proof[1]),
        '<img src="src/work.svg"' in html,
        'href="src/reading.md"' in proof[1],
        included & {"src/work.svg", "src/reading.svg", "src/display.svg"},
    ) == (
        2,
        2,
        ["src/reading.svg", "src/display.svg"],
        True,
        True,
        {"src/work.svg", "src/reading.svg", "src/display.svg"},
    )


@pytest.mark.parametrize("command", [lambda job: build.run(job, True), build.lint])
@pytest.mark.parametrize(
    "field,value,message",
    [
        ("spec", "![Drawing](src/drawing.svg)", r"spec: .*picture"),
        ("proposal", "![Drawing](src/drawing.svg)", r"proposal: .*picture"),
        ("checks", ["![Drawing](src/drawing.svg)"], r"checks: .*picture"),
        (
            "capability",
            "![Drawing](src/drawing.svg)",
            r"capability: missing or linked picture",
        ),
        (
            "implementation",
            "![Drawing](src/drawing.svg)",
            r"implementation: show the column",
        ),
        (
            "proof",
            ["![Drawing](src/drawing.svg)"],
            r"proof\[1\]: missing or linked picture",
        ),
        (
            "proof",
            ["Inline ![Drawing](src/drawing.svg)"],
            r"proof\[1\]: a picture stands on its own line",
        ),
    ],
)
def test_build_and_lint_name_rows_with_undrawn_images(
    job, command, field, value, message
):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["version"] = "Version v1.0 2030-01-01 09:00"
    case["every_row"] = True
    for row in case["rows"]:
        row["checks"] = []
    row = case["rows"][0]
    row.update({
        "proposal": {"proposal_source": "Bid"},
        "capability": {"capability_source": "Report"},
    }.get(field, {}))
    case.update({
        "implementation": {"columns": [{"key": "spec", "label": "Specification", "print": True}]},
    }.get(field, {}))
    row[field] = value
    path.write_text(json.dumps(case), encoding="utf-8")

    # Act
    with pytest.raises(ValueError, match=rf"1\.1.*{message}"):
        # Assert
        command(job)
