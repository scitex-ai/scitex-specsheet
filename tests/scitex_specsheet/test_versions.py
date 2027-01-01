"""Local page snapshots retain bytes, video hashes and recipient marks."""

import re
from functools import partial
from html.parser import HTMLParser

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import _local_time, main
from scitex_specsheet.versions import Store, _changes, _sentences


def invoke(store, *args):
    return CliRunner().invoke(main, ["version", "--store", str(store), *map(str, args)])


def write_page(page, text):
    (page / "index.html").write_text(
        '<span class="version">version v1.0 2030-01-01 09:00</span>'
        f'<article data-row="r"><div class="cellHead"><strong>1</strong></div>'
        f'<div class="cellBody"><p>{text}</p></div></article>',
        encoding="utf-8",
    )


def test_version_comparison_ignores_excerpt_text():
    # Arrange
    row = (
        '<article><div class="cellHead"><strong>1</strong></div>'
        '<div class="cellBody">{}</div></article>'
    )
    before = row.format("<p>The queue number is two.</p>")
    after = row.format(
        '<p>The queue number is three.</p><section class="rowExcerpts"><div>'
        "<strong>Kiosk manual</strong><ol><li>"
        '<span class="excerptPage">PDF page 1</span><q>The queue number is three.</q>'
        '<button class="excerptToggle">Show PDF cut-out</button>'
        "</li></ol></div></section><p>Use the kiosk screen.</p>"
    )
    # Act
    changes = list(_changes(_sentences(before), _sentences(after)))
    # Assert
    assert changes == [
        (
            ("1", 1),
            [
                ("-", "The queue number is two."),
                ("+", "The queue number is three."),
                ("+", "Use the kiosk screen."),
            ],
        )
    ]


def test_local_time_accepts_git_utc_suffix():
    # Arrange
    stamp = "2030-01-01T00:00:00Z"
    expected = _local_time("2030-01-01T00:00:00+00:00")
    # Act
    shown = _local_time(stamp)
    # Assert
    assert shown == expected


def test_version_keeps_restores_and_marks_without_sending(tmp_path):
    # Arrange
    store = tmp_path / "store"
    page = tmp_path / "page"
    restore = tmp_path / "restore"
    (page / "src").mkdir(parents=True)
    (page / "src/demo.mp4").write_bytes(b"invented recording")
    write_page(page, "The counter shows two.")
    original = (page / "index.html").read_bytes()
    # Act
    first = invoke(store, "keep", "counter", page, "--why", "First sample")
    ids = re.findall(r"\b[0-9a-f]{12,64}\b", first.output)
    key = ids[0] if ids else "missing"
    same = invoke(store, "keep", "counter", page, "--why", "No changes")
    write_page(page, "The counter shows three.")
    changed = invoke(store, "keep", "counter", page, "--why", "Correct wording")
    ids = re.findall(r"\b[0-9a-f]{12,64}\b", changed.output)
    diff = invoke(store, "diff", "counter", key, ids[0] if ids else "missing")
    mark = invoke(
        store, "sent", "counter", key, "--to", "Review desk", "--at", "2030-01-02"
    )
    listed = invoke(store, "list", "counter")
    recovered = invoke(store, "restore", "counter", key, restore)
    # Assert
    assert (
        [
            action.exit_code
            for action in (first, same, changed, diff, mark, listed, recovered)
        ],
        all(
            text in diff.output
            for text in (
                "Row 1",
                "- The counter shows two.",
                "+ The counter shows three.",
            )
        ),
        all(
            text in listed.output
            for text in ("Review desk", "2030-01-02", "First sample", "Correct wording")
        ),
        "No changes" in listed.output,
        len(list((store / "media").glob("*"))),
        (restore / "index.html").read_bytes() if restore.exists() else b"",
        (restore / "src/demo.mp4").read_bytes() if restore.exists() else b"",
    ) == ([0] * 7, True, True, False, 1, original, b"invented recording"), [
        action.output
        for action in (first, same, changed, diff, mark, listed, recovered)
    ]


def test_version_refuses_links_invalid_names_overwrites_and_damaged_media(tmp_path):
    # Arrange
    store = tmp_path / "store"
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "番号を表示する。")
    (page / "demo.mp4").write_bytes(b"invented video")
    first = invoke(store, "keep", "screen", page, "--why", "保存")
    ids = re.findall(r"\b[0-9a-f]{12,64}\b", first.output)
    key = ids[0] if ids else "missing"
    (page / "link").symlink_to(page / "index.html")
    # Act
    invalid_name = invoke(store, "keep", "Screen_1", page, "--why", "Invalid name")
    link = invoke(store, "keep", "screen", page, "--why", "Linked source")
    overwrite = invoke(store, "restore", "screen", key, page)
    target = tmp_path / "new"
    for video in (store / "media").glob("*"):
        video.write_bytes(b"changed")
    corrupt = invoke(store, "restore", "screen", key, target)
    # Assert
    assert (
        first.exit_code,
        [item.exit_code for item in (invalid_name, link, overwrite, corrupt)],
        "hash" in corrupt.output,
        target.exists(),
    ) == (0, [1, 1, 1, 1], True, False), [
        item.output for item in (first, invalid_name, link, overwrite, corrupt)
    ]


def test_version_list_shows_keep_time_even_when_printed_labels_match(tmp_path):
    # Arrange
    store = tmp_path / "store"
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "Shows the queue.")
    invoke(store, "keep", "counter", page, "--why", "First wording")
    write_page(page, "Shows the number.")
    invoke(store, "keep", "counter", page, "--why", "Second wording")
    # Act
    listed = invoke(store, "list", "counter")
    # Assert
    assert (
        listed.exit_code,
        listed.output.count("v1.0 2030-01-01 09:00"),
        len(
            re.findall(
                r"kept \d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}",
                listed.output,
            )
        ),
    ) == (0, 2, 2), listed.output


def test_keep_from_project_root_compares_built_pages(tmp_path):
    # Arrange
    store = tmp_path / "store"
    root = tmp_path / "project"
    page = root / ".scitex/specsheet/page"
    page.mkdir(parents=True)
    (page.parent / "case.json").write_text("{}", encoding="utf-8")
    write_page(page, "The lamp is off.")

    # Act
    first = invoke(store, "keep", "lamp", root, "--why", "First page")
    write_page(page, "The lamp is on.")
    second = invoke(store, "keep", "lamp", root, "--why", "Second page")
    diff = invoke(
        store, "diff", "lamp", first.output.split()[-1], second.output.split()[-1]
    )

    # Assert
    assert (
        diff.exit_code,
        "- The lamp is off." in diff.output,
        "+ The lamp is on." in diff.output,
    ) == (0, True, True), diff.output


def test_keep_refuses_an_unbuilt_project(tmp_path):
    # Arrange
    store = tmp_path / "store"
    root = tmp_path / "project"
    source = root / ".scitex/specsheet"
    source.mkdir(parents=True)
    (source / "case.json").write_text("{}", encoding="utf-8")

    # Act
    result = invoke(store, "keep", "lamp", root, "--why", "First page")

    # Assert
    assert (result.exit_code, "run `page build` first" in result.output) == (1, True), (
        result.output
    )


def test_restore_explains_how_to_choose_a_repeated_printed_label(tmp_path):
    # Arrange
    store = tmp_path / "store"
    page = tmp_path / "page"
    page.mkdir()
    for text in ("The counter shows two.", "The counter shows three."):
        write_page(page, text)
        invoke(store, "keep", "counter", page, "--why", text)

    target = tmp_path / "restore"
    # Act
    result = invoke(store, "restore", "counter", "v1.0", target)
    # Assert
    assert (
        result.exit_code,
        "found 2" in result.output,
        "Use a version ID from 'scitex-specsheet version list counter'"
        in result.output,
        target.exists(),
    ) == (1, True, True, False), result.output


def test_keep_only_restores_the_page_and_selected_files(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    (page / "media").mkdir(parents=True)
    write_page(page, "The lamp is off.")
    (page / "media" / "clip.mp4").write_bytes(b"sample clip")
    (page / "media" / "guide.txt").write_text("Sample guide")
    (page / "media" / "unused.txt").write_text("Not part of the page")
    (page / "unused").mkdir()
    # Act
    result = invoke(
        store.path, "keep", "lamp", page, "--why", "First draft",
        "--only", "media/clip.mp4", "--only", "media/guide.txt"
    )
    files = {}
    if result.exit_code == 0:
        revision = result.output.split()[-1]
        restored = store.restore("lamp", revision, tmp_path / "restored")
        files = {
            path.relative_to(restored).as_posix(): path.read_bytes()
            for path in restored.rglob("*")
            if path.is_file()
        }
    # Assert
    assert files == {
        "index.html": (page / "index.html").read_bytes(),
        "media/clip.mp4": b"sample clip",
        "media/guide.txt": b"Sample guide",
    }, result.output


@pytest.mark.parametrize("filename", ["missing", "../outside.txt", "linked/word.txt"])
def test_keep_only_refuses_unsafe_or_missing_files(tmp_path, filename):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "The lamp is off.")
    (tmp_path / "outside.txt").write_text("Outside")
    (page / "actual").mkdir()
    (page / "actual" / "word.txt").write_text("Inside")
    (page / "linked").symlink_to(page / "actual", target_is_directory=True)
    # Act
    keep = partial(store.keep, "lamp", page, "First draft", only=(filename,))
    # Assert
    with pytest.raises(ValueError, match=re.escape(filename)):
        keep()


def test_keep_only_requires_index(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    page.mkdir()
    (page / "guide.txt").write_text("Sample guide")
    # Act
    keep = partial(store.keep, "lamp", page, "First draft", only=("guide.txt",))
    # Assert
    with pytest.raises(ValueError, match=r"index\.html"):
        keep()


class _HistoryTags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def test_version_page_shows_each_step_in_reverse_order(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "The lamp is off.")
    first, _ = store.keep("lamp", page, "First draft")
    write_page(page, "The lamp is on.")
    second, _ = store.keep("lamp", page, "Switch the lamp on")
    store.sent("lamp", second, "Review desk", "2030-01-02")
    (page / "changes.txt").write_text("File only")
    third, _ = store.keep("lamp", page, "Add a guide")
    out = tmp_path / "history.html"
    # Act
    result = invoke(store.path, "page", "lamp", out)
    html = out.read_text(encoding="utf-8") if out.is_file() else ""
    # Assert
    assert (
        "Wrote 3 versions" in result.output,
        0 <= html.find(third) < html.find(second) < html.find(first),
        all(
            text in html
            for text in (
                "No row text changed.",
                "First kept version.",
                "<del>The lamp is off.</del>",
                "<ins>The lamp is on.</ins>",
                "Review desk",
                "2030-01-02",
            )
        ),
    ) == (True, True, True), result.output


def test_version_page_escapes_markup_from_the_store(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "The lamp is off.")
    store.keep("lamp", page, "First draft")
    write_page(page, "Show &lt;button&gt; instead.")
    revision, _ = store.keep("lamp", page, "Explain <em>labels</em>")
    store.sent("lamp", revision, "<strong>Review desk</strong>", "2030-01-02")
    out = tmp_path / "history.html"
    # Act
    store.write_page("lamp", out)
    parser = _HistoryTags()
    html = out.read_text(encoding="utf-8")
    parser.feed(html)
    # Assert
    assert not {"button", "em", "strong"} & set(parser.tags)


def test_version_page_refuses_existing_output(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    page = tmp_path / "page"
    page.mkdir()
    write_page(page, "The lamp is off.")
    store.keep("lamp", page, "First draft")
    out = tmp_path / "history.html"
    out.write_text("Keep this")
    # Act
    export = partial(store.write_page, "lamp", out)
    # Assert
    with pytest.raises(FileExistsError):
        export()


def test_version_page_requires_at_least_one_snapshot(tmp_path):
    # Arrange
    store = Store(tmp_path / "versions", create=True)
    out = tmp_path / "history.html"
    # Act
    export = partial(store.write_page, "lamp", out)
    # Assert
    with pytest.raises(ValueError, match="No kept versions"):
        export()
