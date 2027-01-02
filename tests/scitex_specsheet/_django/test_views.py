"""The screen, with invented files."""

import json
import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

LINE = "1. 図書の貸出を記録できること。"


def post(quoted):
    sheet = f"<p>版 v1.0 2030-01-01 09:00</p><div class='columns'><div>仕様書</div></div><article><div>{quoted}</div></article>"
    return Client().post(
        "/check/",
        {
            "sheet": SimpleUploadedFile("sheet.html", sheet.encode()),
            "originals": SimpleUploadedFile("spec.md", LINE.encode()),
        },
    )


def test_the_page_shows_a_form():
    # Arrange
    client = Client()
    # Act
    response = client.get("/check/")
    # Assert
    assert b'name="originals"' in response.content


def test_a_faithful_sheet_shows_pass():
    # Arrange
    quoted = LINE
    # Act
    response = post(quoted)
    # Assert
    assert b'stx-app-badge--success">PASS' in response.content


def test_a_changed_sheet_shows_fail():
    # Arrange
    quoted = LINE.replace("貸出", "返却")
    # Act
    response = post(quoted)
    # Assert
    assert b'stx-app-badge--error">FAIL' in response.content


def test_an_upload_leaves_no_pass_record(specsheet_home):
    # Arrange
    quote = LINE
    # Act
    post(quote)
    # Assert
    assert not specsheet_home.exists()


def test_a_post_without_the_token_is_refused():
    # Arrange
    client = Client(enforce_csrf_checks=True)
    # Act
    response = client.post("/check/", {})
    # Assert
    assert response.status_code == 403


@pytest.fixture
def library(tmp_path, scoped_environment):
    sheet = tmp_path / "case-a"
    (sheet / "src").mkdir(parents=True)
    (sheet / "index.html").write_text(
        '<title>Invented sheet</title><section id="notebook"></section>',
        encoding="utf-8",
    )
    (sheet / "src" / "movie.mp4").write_bytes(bytes(range(100)))
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    with scoped_environment(SCITEX_SPECSHEET_ROOT=tmp_path):
        yield tmp_path


def test_the_start_page_lists_a_sheet(library):
    # Arrange
    client = Client()
    # Act
    response = client.get("/")
    # Assert
    assert b'src="s/case-a/index.html"' in response.content


def test_an_explicit_sheet_folder_opens_at_the_root(library, scoped_environment):
    # Arrange
    folder = library / "case-a"
    nested = folder / "newer-sheet"
    (nested / "src").mkdir(parents=True)
    nested_page = nested / "index.html"
    nested_page.write_text(
        '<title>Newer sheet</title><section id="notebook"></section>', encoding="utf-8"
    )
    later = (folder / "index.html").stat().st_mtime + 60
    os.utime(nested_page, (later, later))
    client = Client()
    # Act
    with scoped_environment(SCITEX_SPECSHEET_ROOT=folder):
        index = client.get("/")
        page = client.get("/reading/index.html")
        video = client.get("/reading/src/movie.mp4", HTTP_RANGE="bytes=10-12")
        posted = client.post(
            "/reading/api/notes",
            {"scope": "a", "item": {"text": "first visit"}},
            content_type="application/json",
        )
        memos = client.get("/reading/api/notes?scope=a")
    # Assert
    assert (
        b'src="reading/index.html"' in index.content,
        b'id="notebook"' in b"".join(page.streaming_content),
        video.status_code,
        b"".join(video.streaming_content),
        posted.status_code,
        memos.json(),
    ) == (True, True, 206, bytes([10, 11, 12]), 200, [{"text": "first visit"}])


def test_a_video_can_be_read_in_parts(library):
    # Arrange
    client = Client()
    # Act
    response = client.get("/s/case-a/src/movie.mp4", HTTP_RANGE="bytes=10-12")
    # Assert
    assert (response.status_code, b"".join(response.streaming_content)) == (
        206,
        bytes([10, 11, 12]),
    )


@pytest.mark.parametrize("name", ["src/../../secret.txt", "src/..%2F..%2Fsecret.txt"])
def test_a_path_out_of_the_sheet_is_refused(library, name):
    # Arrange
    client = Client()
    # Act
    response = client.get(f"/s/case-a/{name}")
    # Assert
    assert response.status_code == 404


def keep(client, **headers):
    body = '{"scope": "a", "item": {"text": "confirm next time"}}'
    return client.post(
        "/s/case-a/api/notes", body, content_type="application/json", **headers
    )


def test_a_memo_is_given_back(library):
    # Arrange
    client = Client()
    keep(client)
    # Act
    response = client.get("/s/case-a/api/notes?scope=a")
    # Assert
    assert response.json() == [{"text": "confirm next time"}]


def test_rows_can_load_prior_films_in_the_same_note_space(library):
    # Arrange
    client = Client()
    address = "/s/case-a/api/notes"
    scope = ["Library and Maker", "Queue kiosk", "new.mp4", "meeting"]
    row_state = [
        {"kind": kind, "row": "spec-one", "text": kind}
        for kind in ("confirm", "item", "text")
    ]
    current = {"text": "Current film memo"}
    records = [
        (scope, current),
        ([*scope[:2], "", scope[3]], row_state[0]),
        ([*scope[:2], "old.mp4", scope[3]], row_state[1]),
        ([*scope[:2], "older.mp4", scope[3]], row_state[2]),
        ([*scope[:2], "old.mp4", scope[3]], {"text": "Old film memo"}),
        ([*scope[:2], "", "other meeting"], row_state[0]),
        (["Other parties", *scope[1:]], row_state[1]),
        ([scope[0], "Other project", *scope[2:]], row_state[2]),
    ]
    for key, record in records:
        client.post(
            address,
            {"scope": json.dumps(key), "item": record},
            content_type="application/json",
        )

    # Act
    exact = client.get(address, {"scope": json.dumps(scope)})
    combined = client.get(address, {"scope": json.dumps(scope), "rows": "1"})

    # Assert
    assert (exact.json(), combined.json()) == ([current], [current, *row_state])


def test_retry_after_lost_acknowledgement_does_not_duplicate_memo(library):
    # Arrange
    client = Client()
    address = "/s/case-a/api/notes"
    scope = "a"
    first = {"scope": scope, "item": {"text": "First memo"}, "delivery": "first"}
    second = {"scope": scope, "item": {"text": "Second memo"}, "delivery": "second"}
    client.post(address, first, content_type="application/json")

    # Act
    retry = client.post(address, first, content_type="application/json")
    saved = client.post(address, second, content_type="application/json")
    received = client.get(address, {"scope": scope})

    # Assert
    assert (retry.status_code, saved.status_code, received.json()) == (
        200, 200, [first["item"], second["item"]]
    )


def test_a_memo_from_another_site_is_refused(library):
    # Arrange
    client = Client()
    # Act
    response = keep(client, HTTP_ORIGIN="https://elsewhere.example")
    # Assert
    assert response.status_code == 403


def test_a_linked_sheet_is_shown(tmp_path, scoped_environment):
    # Arrange
    sheet = tmp_path / "elsewhere"
    (sheet / "src").mkdir(parents=True)
    (sheet / "index.html").write_text(
        '<title>Linked</title><section id="notebook"></section>', encoding="utf-8"
    )
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "one").symlink_to(sheet, target_is_directory=True)
    # Act
    with scoped_environment(SCITEX_SPECSHEET_ROOT=tmp_path / "lib"):
        response = Client().get("/s/one/index.html")
    # Assert
    assert response.status_code == 200
