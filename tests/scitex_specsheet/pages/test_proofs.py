"""Proof checks and delivery for an invented queue kiosk."""

import hashlib
import json
import re
import zipfile
from base64 import b64decode

import pytest
import test_build

from scitex_specsheet._pdf import load_pymupdf
from scitex_specsheet.pages import build
from scitex_specsheet.pages.proofs import check_proofs, render_sources

job = test_build.job
SCREEN = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/"
    "x8AAwMCAO+a+rsAAAAASUVORK5CYII="
)
PENDING = "Pending: "
PROMISES = ["Show the queue number.", "Print the receipt.", "Guide readers."]
WORK = "- [x] Number shown.\n- [ ] Fit the printer.\n- A librarian guides readers."
PROOF = ["The test record shows 42.", "Pending: printer on order.", "—"]


@pytest.mark.parametrize(
    "promise,tick,notes",
    [
        ("表示する", "表示した", []),
        ("控えを取る", "控えを取った", []),
        ("番号を読む", "番号を読んだ", []),
        ("係員が来る", "係員が来た", []),
        ("使わない", "使っていない", []),
        ("書かない", "書いていない", []),
        ("読まない", "読んでいない", []),
        ("公開しない", "公開していない", []),
        ("列を作らせない", "列を作らせていない", []),
        ("表示する（画面）。", "表示した （画面）", []),
        ("表示する：番号、時刻", "表示した：番号、時刻。", []),
        ("表示する", "表示した（試作）", ["（試作）"]),
    ],
)
def test_japanese_wording_accepts_matching_tick(tmp_path, promise, tick, notes):
    # Arrange
    case = {
        "proof_check": {"wording": "ja", "tick_notes": notes},
        "rows": [
            {
                "proposal": [promise],
                "implementation": f"- [x] {tick}",
                "proof": ["—"],
            }
        ],
    }
    # Act
    result = check_proofs(case, tmp_path)
    # Assert
    assert result is None


@pytest.mark.parametrize(
    "promise,tick",
    [
        ("番号を表示する", "番号を印刷した"),
        ("公開しない", "公開した"),
        ("表示する（画面）", "表示した（紙）"),
        ("表示する：番号、時刻", "表示した：日時"),
        ("表示する", "表示した（試作）"),
    ],
)
def test_japanese_wording_reports_both_texts(tmp_path, promise, tick):
    # Arrange
    case = {
        "proof_check": {"wording": "ja"},
        "rows": [
            {
                "ref": "1.1",
                "proposal": [promise],
                "implementation": f"- [x] {tick}",
                "proof": ["—"],
            }
        ],
    }
    expected = f"1.1: proposal[1] {promise!r} does not match implementation[1] {tick!r}"
    # Act
    # Assert
    with pytest.raises(ValueError, match=re.escape(expected)):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize("note", ["", "（試作）"])
def test_check_label_may_keep_or_drop_optional_tick_note(tmp_path, note):
    # Arrange
    ending = "ことを確認した"
    case = {
        "proof_check": {
            "wording": "ja",
            "check_ending": ending,
            "tick_notes": ["（試作）"],
        },
        "rows": [
            {
                "proposal": ["番号を表示する"],
                "implementation": "- [x] 番号を表示した（試作）",
                "proof": ["—"],
                "checks": [f"番号を表示した{note}{ending}"],
            }
        ],
    }
    # Act
    result = check_proofs(case, tmp_path)
    # Assert
    assert result is None


def test_japanese_wording_reports_swapped_ticks_and_changed_check(tmp_path):
    # Arrange
    case = {
        "proof_check": {"wording": "ja", "check_ending": "ことを確認した"},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["番号を表示する", "別紙に詳しい", "控えを印刷する"],
                "statements": [2],
                "implementation": "- [x] 控えを印刷した\n- [x] 番号を表示した",
                "proof": ["—", "—"],
                "checks": [
                    "控えを印刷したことを確認した",
                    "番号を消したことを確認した",
                ],
            }
        ],
    }
    expected = (
        "1.1: proposal[1] '番号を表示する' does not match implementation[1] '控えを印刷した'\n"
        "1.1: proposal[3] '控えを印刷する' does not match implementation[2] '番号を表示した'\n"
        "1.1: proposal[3]: checks[2] '番号を消したことを確認した' does not match tick '番号を表示した' + 'ことを確認した'"
    )
    # Act
    # Assert
    with pytest.raises(ValueError, match=re.escape(expected)):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize(
    "proposal,positions,message",
    [
        (["Fact"], "1", "list of integers"),
        (["Fact"], [True], "list of integers"),
        (["Fact"], [0], "within 1 to 1"),
        (["Fact"], [2], "within 1 to 1"),
        (["Fact"], [1, 1], "duplicate positions"),
        ("- Fact", [1], "require a proposal list"),
    ],
)
def test_invalid_statement_positions_are_reported(
    tmp_path, proposal, positions, message
):
    # Arrange
    case = {"rows": [{"ref": "1.1", "proposal": proposal, "statements": positions}]}
    # Act
    # Assert
    with pytest.raises(ValueError, match=rf"1\.1: statements.*{message}"):
        check_proofs(case, tmp_path)


def test_statement_only_row_needs_no_work_or_proof(tmp_path):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "proposal": ["See the annex."],
                "statements": [1],
                "checks": [],
            }
        ],
    }
    # Act
    result = check_proofs(case, tmp_path)
    # Assert
    assert result is None


def test_wording_rejects_unsupported_language(tmp_path):
    # Arrange
    case = {"proof_check": {"wording": "en"}, "rows": []}
    # Act
    # Assert
    with pytest.raises(ValueError, match='only "ja" is supported'):
        check_proofs(case, tmp_path)


def proof_case():
    return {
        "proof_check": {"pending": PENDING},
        "rows": [
            {
                "ref": "1.1",
                "proposal": list(PROMISES),
                "implementation": WORK,
                "proof": list(PROOF),
            }
        ],
    }


@pytest.fixture
def sources(tmp_path):
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    with load_pymupdf().open() as pdf:
        for title in ("Queue kiosk trial", "The display reads 42."):
            pdf.new_page().insert_text((40, 50), title)
        pdf.save(src / "record.pdf")
    (src / "screen.png").write_bytes(SCREEN)
    yield src


@pytest.fixture
def attached_case(sources):
    case = proof_case()
    digest = hashlib.sha256((sources / "record.pdf").read_bytes()).hexdigest()
    case["documents"] = {"record.pdf": {"sha256": digest}}
    row = case["rows"][0]
    row["proof"][0] = {
        "text": PROOF[0],
        "files": [{"file": "record.pdf", "page": 2}],
    }
    row["proof_files"] = [{"file": "screen.png", "caption": "Queue screen"}]
    return case


def test_ordered_proofs_accept_completed_pending_and_unmarked_items(tmp_path):
    # Arrange
    case = proof_case()

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


def test_short_proof_list_shows_all_counts(tmp_path):
    # Arrange
    case = proof_case()
    case["rows"][0]["proof"] = ["One record."]

    # Act
    # Assert
    with pytest.raises(
        ValueError, match=r"1\.1.*proposal\D+3.*implementation\D+3.*proof\D+1"
    ):
        check_proofs(case, tmp_path)


def test_checks_with_matching_lengths_are_accepted(tmp_path):
    # Arrange
    case = proof_case()
    case["rows"][0]["checks"] = ["Screen seen.", "Receipt seen.", "Guide met."]

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


@pytest.mark.parametrize("every_row", [False, True])
def test_short_check_list_shows_all_four_counts(tmp_path, every_row):
    # Arrange
    case = proof_case()
    case["every_row"] = every_row
    case["rows"][0]["checks"] = ["Screen seen."]

    # Act
    # Assert
    with pytest.raises(
        ValueError,
        match=r"1\.1.*proposal\D+3.*implementation\D+3.*proof\D+3.*checks\D+1",
    ):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize(
    "index,proof",
    [(0, ""), (0, "—"), (0, PROOF[1]), (1, "Printer fitted."), (2, PROOF[1])],
)
def test_marks_limit_which_proof_is_valid(tmp_path, index, proof):
    # Arrange
    case = proof_case()
    case["rows"][0]["proof"][index] = proof

    # Act
    # Assert
    with pytest.raises(ValueError, match=rf"1\.1.*proof\[{index + 1}\]"):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize(
    "settings", [{"pending": ""}, {"pending": None}, {"pending": 1}]
)
def test_pending_marker_must_be_nonempty_text(tmp_path, settings):
    # Arrange
    case = proof_case()
    case["proof_check"] = settings

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"proof_check.*pending"):
        check_proofs(case, tmp_path)


def test_without_pending_marker_a_dash_is_allowed_at_each_mark(tmp_path):
    # Arrange
    case = proof_case()
    case["proof_check"] = {}
    case["rows"][0]["proof"] = ["—", "—", "—"]

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


@pytest.mark.parametrize("proof", ["", " ", {}])
def test_without_pending_marker_each_proof_still_needs_content(tmp_path, proof):
    # Arrange
    case = proof_case()
    case["proof_check"] = {}
    case["rows"][0]["proof"][1] = proof

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*proof\[2\]"):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize("proof", ["The queue display and printer work.", "—"])
def test_whole_row_text_proof_is_not_counted(tmp_path, proof):
    # Arrange
    case = proof_case()
    case["proof_check"] = {}
    case["rows"][0]["proof"] = proof

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


@pytest.mark.parametrize("proof", [None, "", " ", {}])
def test_checked_whole_row_proof_must_be_nonempty(tmp_path, proof):
    # Arrange
    case = proof_case()
    case["rows"][0]["proof"] = proof

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*proof"):
        check_proofs(case, tmp_path)


def test_whole_row_proof_still_requires_equal_other_counts(tmp_path):
    # Arrange
    case = proof_case()
    row = case["rows"][0]
    row["proof"] = "The queue display and printer work."
    row["checks"] = ["Queue screen seen.", "Receipt seen."]

    # Act
    # Assert
    with pytest.raises(
        ValueError, match=r"1\.1.*proposal\D+3.*implementation\D+3.*checks\D+2"
    ):
        check_proofs(case, tmp_path)


def test_whole_row_proof_accepts_a_checked_file(sources, attached_case):
    # Arrange
    row = attached_case["rows"][0]
    row["proof"] = row["proof"][0]

    # Act
    result = check_proofs(attached_case, sources)

    # Assert
    assert result is None


def test_whole_row_proof_rejects_an_invalid_pdf_page(sources, attached_case):
    # Arrange
    row = attached_case["rows"][0]
    row["proof"] = row["proof"][0]
    row["proof"]["files"][0]["page"] = 3

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*proof.*record\.pdf.*page"):
        check_proofs(attached_case, sources)


def test_ticks_only_accepts_task_lines_pictures_and_dash(sources):
    # Arrange
    case = proof_case()
    case["proof_check"] = {"ticks_only": True}
    row = case["rows"][0]
    row["proposal"] = PROMISES[:2]
    row["implementation"] = (
        "- [x] Number shown.\n![Queue screen](src/screen.png)\n- [ ] Fit the printer."
    )
    row["proof"] = ["—", "—"]
    case["rows"].append(
        {"ref": "1.2", "proposal": "", "implementation": "—", "proof": "—"}
    )

    # Act
    result = check_proofs(case, sources)

    # Assert
    assert result is None


@pytest.mark.parametrize("line", ["## Receipt", "**Receipt**", "Receipt printed."])
def test_ticks_only_reports_non_task_line_by_number(tmp_path, line):
    # Arrange
    case = proof_case()
    case["proof_check"]["ticks_only"] = True
    case["rows"][0]["implementation"] = (
        f"- [x] Number shown.\n{line}\n- [ ] Fit the printer."
    )

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*implementation.*(?:line |\[)2"):
        check_proofs(case, tmp_path)


def test_every_row_does_not_add_a_check_to_the_counts(tmp_path):
    # Arrange
    case = proof_case()
    case["every_row"] = True

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


def test_pdf_page_and_unsigned_row_picture_pass(sources, attached_case):
    # Arrange
    case = attached_case

    # Act
    result = check_proofs(case, sources)

    # Assert
    assert result is None


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"page": True},
        {"page": 1.5},
        {"page": 0},
        {"page": 3},
    ],
)
def test_pdf_page_must_be_an_integer_on_the_document(sources, attached_case, fields):
    # Arrange
    attached_case["rows"][0]["proof"][0]["files"] = [{"file": "record.pdf", **fields}]

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*record\.pdf.*page"):
        check_proofs(attached_case, sources)


def test_digest_is_reported_when_missing(sources, attached_case):
    # Arrange
    recorded = attached_case.pop("documents")["record.pdf"]["sha256"]

    # Act
    # Assert
    with pytest.raises(ValueError, match=rf"1\.1.*record\.pdf.*{recorded}"):
        check_proofs(attached_case, sources)


def test_changed_pdf_reports_both_hashes(sources, attached_case):
    # Arrange
    stored = "a" * 64
    actual = attached_case["documents"]["record.pdf"]["sha256"]
    attached_case["documents"]["record.pdf"]["sha256"] = stored

    # Act
    # Assert
    with pytest.raises(ValueError, match=rf"1\.1.*{stored}.*{actual}"):
        check_proofs(attached_case, sources)


def test_changed_pdf_does_not_rewrite_its_record(sources, attached_case):
    # Arrange
    stored = "a" * 64
    attached_case["documents"]["record.pdf"]["sha256"] = stored

    # Act
    try:
        check_proofs(attached_case, sources)
    except ValueError:
        pass

    # Assert
    assert attached_case["documents"] == {"record.pdf": {"sha256": stored}}


@pytest.mark.parametrize("name", ["../record.pdf", "https://example.com/record.pdf"])
def test_proof_attachment_rejects_paths_and_urls(sources, attached_case, name):
    # Arrange
    attached_case["rows"][0]["proof"][0]["files"][0]["file"] = name

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*(?:filename|file name)"):
        check_proofs(attached_case, sources)


def test_symlink_is_not_a_source(sources, attached_case):
    # Arrange
    (sources / "linked.pdf").symlink_to(sources / "record.pdf")
    attached_case["rows"][0]["proof"][0]["files"][0]["file"] = "linked.pdf"
    attached_case["documents"]["linked.pdf"] = attached_case["documents"]["record.pdf"]

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*linked\.pdf"):
        check_proofs(attached_case, sources)


def test_digest_cannot_be_recorded_in_the_row(sources, attached_case):
    # Arrange
    index = attached_case["documents"]["record.pdf"]
    attached_case["rows"][0]["proof"][0]["files"][0].update(index)

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*sha256.*documents"):
        check_proofs(attached_case, sources)


def test_point_picture_requires_a_hash(sources, attached_case):
    # Arrange
    attached_case["rows"][0]["proof"][0]["files"] = [{"file": "screen.png"}]

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*screen\.png.*sha256"):
        check_proofs(attached_case, sources)


def test_point_picture_rejects_page(sources, attached_case):
    # Arrange
    attached_case["rows"][0]["proof"][0]["files"] = [{"file": "screen.png", "page": 1}]
    attached_case["documents"]["screen.png"] = {
        "sha256": hashlib.sha256(SCREEN).hexdigest()
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*screen\.png.*page"):
        check_proofs(attached_case, sources)


def test_point_picture_with_hash_and_no_page_passes(sources, attached_case):
    # Arrange
    attached_case["rows"][0]["proof"][0]["files"] = [{"file": "screen.png"}]
    digest = hashlib.sha256(SCREEN).hexdigest()
    attached_case["documents"]["screen.png"] = {"sha256": digest}

    # Act
    result = check_proofs(attached_case, sources)

    # Assert
    assert result is None


@pytest.mark.parametrize("name", ["missing.png", "record.pdf"])
def test_row_picture_must_exist_and_be_a_picture(sources, attached_case, name):
    # Arrange
    attached_case["rows"][0]["proof_files"][0]["file"] = name

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*proof_files"):
        check_proofs(attached_case, sources)


def test_row_picture_rejects_changed_digest(sources, attached_case):
    # Arrange
    attached_case["documents"]["screen.png"] = {"sha256": "a" * 64}

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*screen\.png.*" + "a" * 64):
        check_proofs(attached_case, sources)


@pytest.fixture
def proof_job(job, attached_case):
    src = job / "src"
    path = src / "case.json"
    case = json.loads(path.read_text())
    case["rows"][0].update(attached_case["rows"][0])
    case["rows"][1]["implementation"] = "The receipt status is open."
    case["rows"][0]["proposal_source"] = "Kiosk plan"
    case["documents"] = attached_case["documents"]
    case["proof_check"] = attached_case["proof_check"]
    case["proposal_text"] = "proposal.md"
    case["columns"] = [
        {"key": key, "label": key.title(), "print": True}
        for key in ("spec", "proposal", "implementation", "proof")
    ]
    (src / "proposal.md").write_text("\n".join(PROMISES) + "\n")
    path.write_text(json.dumps(case))
    yield job, case


def test_valid_page_builds_and_lints(proof_job):
    # Arrange
    folder, _ = proof_job

    # Act
    result = build.run(folder, True), build.lint(folder)

    # Assert
    assert result == (2, 2)


@pytest.mark.parametrize("action", ["build", "lint"])
def test_build_and_lint_report_multiple_proof_faults(proof_job, action):
    # Arrange
    folder, case = proof_job
    build.run(folder, True)
    row = case["rows"][0]
    row["proof"][1:] = ["Printed.", PROOF[1]]
    (folder / "src/case.json").write_text(json.dumps(case))
    command = {
        "build": lambda: build.run(folder, True),
        "lint": lambda: build.lint(folder),
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proof\[2\][^\n]*\n1\.1: proof\[3\]"):
        command[action]()


@pytest.mark.parametrize("share", [False, True])
def test_zip_delivers_only_shared_records_and_pictures_shown_on_page(proof_job, share):
    # Arrange
    folder, case = proof_job
    case["documents"]["record.pdf"]["share"] = share
    (folder / "src/case.json").write_text(json.dumps(case))
    archive = folder / "reading-sheet.zip"
    build.run(folder, True)

    # Act
    build.export(folder, archive)
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        page = package.read("index.html").decode()

    # Assert
    assert (
        "src/record.pdf" in names,
        "src/screen.png" in names,
        "src/record.pdf#page=2" in page,
        "record.pdf" in page,
    ) == (share, True, share, True)


def test_row_picture_with_explicit_no_share_blocks_export(proof_job):
    # Arrange
    folder, case = proof_job
    case["documents"].setdefault("screen.png", {})["share"] = False
    (folder / "src/case.json").write_text(json.dumps(case))
    build.run(folder, True)

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1.*screen\.png.*share"):
        build.export(folder, folder / "reading-sheet.zip")


@pytest.mark.parametrize(
    "name, encoding", [("readings.csv", "utf-8"), ("readings.txt", "cp932")]
)
def test_shared_text_proof_opens_in_new_tab_and_keeps_bytes(proof_job, name, encoding):
    # Arrange
    folder, case = proof_job
    content = "測定結果,42\r\n".encode(encoding)
    (folder / "src" / name).write_bytes(content)
    case["rows"][0]["proof_files"].append({"file": name})
    case["documents"][name] = {"share": True}
    (folder / "src/case.json").write_text(json.dumps(case))
    build.run(folder, True)
    archive = folder / "reading-sheet.zip"

    # Act
    build.export(folder, archive)
    with zipfile.ZipFile(archive) as package:
        stored = package.read(f"src/{name}")
        page = package.read("index.html").decode()

    # Assert
    assert (
        stored,
        f'<a class="proofFile" href="src/{name}" target="_blank" rel="noopener">{name}</a>'
        in page,
    ) == (
        content,
        True,
    )


@pytest.mark.parametrize("settings", [{}, {"share": False}])
def test_text_proof_requires_explicit_share_before_export(proof_job, settings):
    # Arrange
    folder, case = proof_job
    (folder / "src/readings.csv").write_text("reading,42\n")
    case["rows"][0]["proof_files"].append({"file": "readings.csv"})
    case["documents"]["readings.csv"] = settings
    (folder / "src/case.json").write_text(json.dumps(case))
    build.run(folder, True)

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"share: true.*readings\.csv"):
        build.export(folder, folder / "reading-sheet.zip")


@pytest.mark.parametrize("action", ["lint", "export"])
def test_internal_wording_in_text_proof_names_file(proof_job, action):
    # Arrange
    folder, case = proof_job
    (folder / "src/readings.txt").write_bytes("社内限定".encode("cp932"))
    case["rows"][0]["proof_files"].append({"file": "readings.txt"})
    case["documents"]["readings.txt"] = {"share": True}
    (folder / "src/case.json").write_text(json.dumps(case))
    build.run(folder, True)
    command = {
        "lint": lambda: build.lint(folder),
        "export": lambda: build.export(folder, folder / "reading-sheet.zip"),
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"readings\.txt: review internal wording"):
        command[action]()


def test_unshared_point_picture_cannot_be_exported_as_an_inline_picture(proof_job):
    # Arrange
    folder, case = proof_job
    row = case["rows"][0]
    row.pop("proof_files")
    row["proof"][0]["files"] = [{"file": "screen.png"}]
    case["documents"]["screen.png"] = {"sha256": hashlib.sha256(SCREEN).hexdigest()}
    case["rows"][1]["implementation"] = "![Queue display](src/screen.png)"
    (folder / "src/case.json").write_text(json.dumps(case))
    build.run(folder, True)

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"screen\.png.*share"):
        build.export(folder, folder / "reading-sheet.zip")


@pytest.mark.parametrize(
    "keys,implementation_has_proof",
    [
        (("spec", "proposal", "implementation", "proof"), False),
        (("spec", "proposal", "implementation"), True),
    ],
)
def test_proof_is_shown_once_in_its_column_or_the_implementation(
    proof_job, keys, implementation_has_proof
):
    # Arrange
    folder, case = proof_job
    case["columns"] = [
        {"key": key, "label": key.title(), "print": True} for key in keys
    ]
    (folder / "src/case.json").write_text(json.dumps(case))

    # Act
    build.run(folder, True)
    page = (folder / "index.html").read_text()
    body = page.split("<article ", 1)[1].split("</article>", 1)[0]
    implementation = body.split('data-column="implementation"', 1)[1].split(
        'data-column="proof"', 1
    )[0]

    # Assert
    assert (body.count(PROOF[0]), PROOF[0] in implementation) == (
        1,
        implementation_has_proof,
    )


def test_legacy_column_layout_shows_proof_list_in_the_proof_section(proof_job):
    # Arrange
    folder, case = proof_job
    case.pop("columns")
    case["rows"][0]["proposal"] = "\n".join("- " + item for item in PROMISES)
    case.pop("proof_check")
    (folder / "src/case.json").write_text(json.dumps(case))

    # Act
    build.run(folder, True)
    page = (folder / "index.html").read_text()
    proof_section = page.split('<section class="proof"', 1)[1].split("</section>", 1)[0]

    # Assert
    assert PROOF[0] in proof_section


@pytest.mark.parametrize("proposal", ["Show the number.", "", None])
def test_marked_work_without_proof_is_rejected(tmp_path, proposal):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {"ref": "1.1", "proposal": proposal, "implementation": "- [x] Shown."},
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proof: provide"):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize("proposal", ["Show the number.", "Show the\nnumber."])
def test_plain_proposal_counts_as_one_point(tmp_path, proposal):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "proposal": proposal,
                "implementation": "- [x] Shown.",
                "proof": "Display log",
                "checks": ["Number visible."],
            }
        ],
    }

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


def test_heading_above_proposal_list_is_rejected(tmp_path):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "ref": "1.1",
                "proposal": "Display:\n- Show the number.",
                "implementation": "- [x] Shown.",
                "proof": "Display log",
            }
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proposal cannot be counted"):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize("mark", ["[　]", "[v]", "[✓]", "[]"])
def test_unknown_tick_mark_is_rejected(tmp_path, mark):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["Show the number."],
                "implementation": f"- {mark} Shown.",
                "proof": ["Display log"],
            }
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: implementation line 1: unknown mark"):
        check_proofs(case, tmp_path)


def test_multiletter_bracket_in_work_stays_text(tmp_path):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "proposal": ["Show the number."],
                "implementation": "- [note] Number visible.",
                "proof": ["Display log"],
            }
        ],
    }

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


@pytest.mark.parametrize("proof", ["—", "まだ:未確認", {"text": "まだ：未確認"}])
def test_completed_tick_needs_a_whole_row_proof(tmp_path, proof):
    # Arrange
    case = {
        "proof_check": {"pending": "まだ："},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["Show the number."],
                "implementation": "- [x] Shown.",
                "proof": proof,
            }
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proof: \[x\] needs proof"):
        check_proofs(case, tmp_path)


@pytest.mark.parametrize("dash", ["-", "–", "―", "ー", "－"])
def test_proof_rejects_other_dashes(tmp_path, dash):
    # Arrange
    case = {
        "proof_check": {},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["Show the number."],
                "implementation": "- [x] Shown.",
                "proof": [dash],
            }
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proof\[1\]: write —"):
        check_proofs(case, tmp_path)


def test_nfkc_pending_word_accepts_pending_tick(tmp_path):
    # Arrange
    case = {
        "proof_check": {"pending": "まだ："},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["Show the number."],
                "implementation": "- [ ] Display.",
                "proof": ["まだ:未確認"],
            }
        ],
    }

    # Act
    result = check_proofs(case, tmp_path)

    # Assert
    assert result is None


def test_nfkc_pending_word_refuses_completed_tick(tmp_path):
    # Arrange
    case = {
        "proof_check": {"pending": "まだ："},
        "rows": [
            {
                "ref": "1.1",
                "proposal": ["Show the number."],
                "implementation": "- [x] Display.",
                "proof": ["まだ:未確認"],
            }
        ],
    }

    # Act
    # Assert
    with pytest.raises(ValueError, match=r"1\.1: proof\[1\]: \[x\] needs proof"):
        check_proofs(case, tmp_path)


def test_proof_source_label_keeps_its_file_link():
    # Arrange
    proof = {"files": [{"file": "log.pdf", "page": 2}]}
    documents = {"log.pdf": {"label": "Display log"}}

    # Act
    html = render_sources(proof, "en", {"log.pdf"}, documents)

    # Assert
    assert '<a href="src/log.pdf#page=2">Display log, page 2</a>' in html


@pytest.mark.parametrize(
    "promise,tick,same",
    [
        ("番号を出す", "番号を出した", True),
        ("番号を出す", "番号を消した", False),
        ("音を出す", "音を止めた", False),
        ("印がある", "印があった", True),
        ("印がある", "印がなかった", False),
        ("戻る印がある", "戻る印がなかった", False),
        ("赤を見ない", "赤を見ていない", True),
        ("赤を見ない", "赤を消していない", False),
    ],
)
def test_a_tick_of_another_verb_does_not_match(promise, tick, same):
    # Arrange
    from scitex_specsheet.pages.proofs import _same_wording

    # Act
    found, _ = _same_wording(promise, tick)

    # Assert
    assert found is same
