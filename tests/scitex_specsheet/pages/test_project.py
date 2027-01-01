import subprocess
import sys
from pathlib import Path

import pytest

from scitex_specsheet import library, storage
from scitex_specsheet.pages import project


@pytest.fixture
def repository(tmp_path):
    top = tmp_path / "my-project"
    kept = top / ".scitex" / "specsheet"
    kept.mkdir(parents=True)
    (top / "docs").mkdir()
    (top / "docs" / "spec.md").write_text(
        "1.1 The kiosk shall print.\n", encoding="utf-8"
    )
    (kept / "case.json").write_text("{}", encoding="utf-8")
    (kept / "spec.md").symlink_to("../../docs/spec.md")
    (kept / "notes.jsonl").write_text("", encoding="utf-8")
    return top


def test_linked_sources_are_copied_into_the_page(repository):
    # Arrange
    folder = repository
    # Act
    page = project.prepare(folder, clean=True)
    # Assert
    assert sorted(p.name for p in (page / "src").iterdir() if not p.is_symlink()) == [
        "case.json",
        "spec.md",
    ]


def test_a_clean_build_keeps_only_the_saved_fingerprints(repository):
    # Arrange
    src = project.prepare(repository) / "src"
    (src / "excerpts.references.json").write_text("[1]", encoding="utf-8")
    (src / "old.txt").write_text("old", encoding="utf-8")
    (src / "old").mkdir()
    # Act
    project.prepare(repository, clean=True)
    # Assert
    assert sorted(p.name for p in src.iterdir()) == [
        "case.json",
        "excerpts.references.json",
        "spec.md",
    ]


def test_a_link_out_of_the_repository_is_refused(repository, tmp_path):
    # Arrange
    (tmp_path / "outside.txt").write_text("no", encoding="utf-8")
    (repository / ".scitex" / "specsheet" / "outside.txt").symlink_to(
        tmp_path / "outside.txt"
    )
    # Act
    start = pytest.raises(ValueError)
    # Assert
    with start:
        project.prepare(repository)


def test_the_screen_finds_the_sheet_in_the_managed_library(repository):
    # Arrange
    page = project.prepare(repository)
    (page / "index.html").write_text(
        '<title>Kiosk</title><section id="notebook"></section>', encoding="utf-8"
    )
    # Act
    entry = project.add(repository, storage.library(), "kiosk")
    found = library.sheets()
    # Assert
    assert (
        [s["folder"] for s in found],
        entry.is_symlink(),
        library.file_of("kiosk", "index.html"),
        library.file_of("kiosk", "../case.json"),
    ) == (["kiosk"], True, page / "index.html", None)


def test_memos_are_kept_beside_the_repository_case(repository, specsheet_home):
    # Arrange
    page = project.prepare(repository)
    # Act
    library.add_note(page, "memo", {"text": "seen"})
    # Assert
    assert (
        library.notes(page, "memo"),
        "seen"
        in (repository / ".scitex/specsheet/notes.jsonl").read_text(encoding="utf-8"),
        (specsheet_home / "notes").exists(),
    ) == ([{"text": "seen"}], True, False)


def test_the_build_copies_sources_with_the_configured_names(repository):
    # Arrange
    kept = repository / ".scitex" / "specsheet"
    (kept / "config.yaml").write_text(
        "links:\n  clauses.md: docs/spec.md\n", encoding="utf-8"
    )
    # Act
    page = project.prepare(repository)
    # Assert
    assert (
        (page / "src/clauses.md").read_bytes(),
        (kept / "clauses.md").is_symlink(),
        (page / "src/spec.md").read_bytes(),
    ) == (
        (repository / "docs/spec.md").read_bytes(),
        True,
        (repository / "docs/spec.md").read_bytes(),
    )


def test_a_configured_path_out_of_the_repository_is_refused(repository):
    # Arrange
    (repository / ".scitex" / "specsheet" / "config.yaml").write_text(
        "links:\n  a.md: ../a.md\n", encoding="utf-8"
    )
    # Act
    start = pytest.raises(ValueError)
    # Assert
    with start:
        project.prepare(repository)


def test_a_non_english_alias_is_refused(repository):
    # Arrange
    config = repository / ".scitex/specsheet/config.yaml"
    config.write_text("links:\n  仕様.md: docs/spec.md\n", encoding="utf-8")
    refused = pytest.raises(ValueError, match="cannot be a link name")
    # Act
    # Assert
    with refused:
        project.prepare(repository)


@pytest.mark.parametrize(
    ("contents", "diagnostic"),
    [
        ("links: [", "invalid YAML"),
        ("[]", "expected a mapping"),
        ("source_root: 12", "source_root must be a path"),
        ("links: []", "links must map a name to a path"),
    ],
)
def test_invalid_project_configuration_names_the_file_and_problem(
    repository, contents, diagnostic
):
    # Arrange
    config = repository / ".scitex/specsheet/config.yaml"
    config.write_text(contents, encoding="utf-8")
    refused = pytest.raises(ValueError, match=rf"config\.yaml: {diagnostic}")
    # Act
    # Assert
    with refused:
        project.prepare(repository)


def test_legacy_memos_are_preserved_on_first_append(repository):
    # Arrange
    old = repository / ".scitex/specsheet/notes.jsonl"
    old.write_text('{"scope":"memo","item":{"text":"old"}}\n', encoding="utf-8")
    page = project.prepare(repository)
    # Act
    library.add_note(page, "memo", {"text": "new"})
    # Assert
    assert library.notes(page, "memo") == [{"text": "old"}, {"text": "new"}]


def test_adding_a_built_page_links_it_into_the_library(tmp_path):
    # Arrange
    page = tmp_path / "outside"
    (page / "src").mkdir(parents=True)
    (page / "src/spec.md").write_text("Spec", encoding="utf-8")
    (page / "index.html").write_text(
        '<section id="notebook"></section>', encoding="utf-8"
    )
    # Act
    entry = project.add(page, storage.library(), "sample")
    # Assert
    assert (entry.is_symlink(), entry.resolve()) == (True, page)


def test_default_build_stays_in_the_repository_with_dotfiles(
    repository, tmp_path, scoped_environment
):
    # Arrange
    dotfiles = tmp_path / ".dotfiles/src/.scitex"
    dotfiles.mkdir(parents=True)
    (tmp_path / ".scitex").symlink_to(dotfiles, target_is_directory=True)
    # Act
    with scoped_environment(SCITEX_SPECSHEET_DIR=None, HOME=tmp_path):
        page = project.prepare(repository)
    # Assert
    assert (page, (dotfiles / "specsheet/library").exists()) == (
        repository / ".scitex/specsheet/page",
        False,
    )


def test_previous_home_notes_and_repository_notes_remain_visible(
    repository, specsheet_home
):
    # Arrange
    kept = repository / ".scitex/specsheet"
    old = '{"scope":"memo","item":{"text":"old"}}\n'
    (kept / "notes.jsonl").write_text(old, encoding="utf-8")
    name = storage.library_name(repository)
    previous = specsheet_home / "notes" / f"{name}.jsonl"
    previous.parent.mkdir(parents=True)
    previous.write_text(
        old + '{"scope":"memo","item":{"text":"home"}}\n', encoding="utf-8"
    )
    # Act
    page = project.prepare(repository)
    library.add_note(page, "memo", {"text": "new"})
    # Assert
    assert (library.notes(page, "memo"), "new" in previous.read_text()) == (
        [{"text": "old"}, {"text": "home"}, {"text": "new"}],
        False,
    )


def test_rebuilding_an_old_managed_entry_recovers_inputs_locally(tmp_path):
    # Arrange
    folder = tmp_path / "project"
    folder.mkdir()
    previous = storage.legacy_sheet_dir(folder)
    previous.mkdir(parents=True)
    (previous / "case.json").write_text('{"lang":"ja"}', encoding="utf-8")
    (previous / "config.yaml").write_text(f"source_root: {folder}\n", encoding="utf-8")
    # Act
    page = project.prepare(previous)
    # Assert
    assert (
        page,
        (page.parent / "case.json").read_bytes(),
        (previous / "case.json").read_bytes(),
    ) == (folder / ".scitex/specsheet/page", b'{"lang":"ja"}', b'{"lang":"ja"}')


def test_automatic_index_preserves_previous_library_directory(repository):
    # Arrange
    previous = storage.legacy_sheet_dir(repository)
    previous.mkdir(parents=True)
    (previous / "case.json").write_text('{"lang":"ja"}', encoding="utf-8")
    page = project.prepare(repository)
    # Act
    project.index_project(page)
    alias = previous.with_name(previous.name + "-project")
    # Assert
    assert (alias.resolve(), (previous / "case.json").read_bytes()) == (
        page,
        b'{"lang":"ja"}',
    )


def test_standalone_source_is_not_relocated_or_cleaned(tmp_path):
    # Arrange
    folder = tmp_path / "standalone"
    case = folder / "src/case.json"
    case.parent.mkdir(parents=True)
    case.write_text("{}", encoding="utf-8")
    # Act
    page = project.prepare(folder, clean=True)
    # Assert
    assert (page, case.read_bytes()) == (folder, b"{}")


def test_old_source_alias_is_excluded_when_config_changes(repository):
    # Arrange
    config = repository / ".scitex/specsheet/config.yaml"
    config.write_text("links:\n  first.md: docs/spec.md\n", encoding="utf-8")
    page = project.prepare(repository)
    config.write_text("links:\n  second.md: docs/spec.md\n", encoding="utf-8")
    # Act
    project.prepare(repository, clean=True)
    # Assert
    assert sorted(entry.name for entry in (page / "src").iterdir()) == [
        "case.json",
        "second.md",
        "spec.md",
    ]


def test_repository_case_requires_a_current_local_page(repository):
    # Arrange
    legacy_page = storage.legacy_sheet_dir(repository) / "page"
    legacy_page.mkdir(parents=True)
    (legacy_page / "index.html").write_text(
        "<title>Old sheet</title>", encoding="utf-8"
    )
    # Act
    failure = pytest.raises(ValueError, match="run .*page build")
    # Assert
    with failure:
        project.page_for(repository)


@pytest.mark.parametrize(
    "module", sorted(path.stem for path in Path(project.__file__).parent.glob("*.py"))
)
def test_pages_module_imports_in_a_fresh_interpreter(module):
    # Arrange
    name = f"scitex_specsheet.pages.{module}"

    # Act
    result = subprocess.run(
        [sys.executable, "-c", f"import importlib; importlib.import_module({name!r})"],
        capture_output=True,
        text=True,
        check=False,
    )

    # Assert
    assert result.returncode == 0, result.stderr
