"""The screen, with invented files."""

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


def test_an_upload_leaves_no_pass_record(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.setenv("SCITEX_SPECSHEET_DIR", str(tmp_path / "state"))
    # Act
    post(LINE)
    # Assert
    assert not (tmp_path / "state").exists()


def test_a_post_without_the_token_is_refused():
    # Arrange
    client = Client(enforce_csrf_checks=True)
    # Act
    response = client.post("/check/", {})
    # Assert
    assert response.status_code == 403


@pytest.fixture
def library(tmp_path, monkeypatch):
    sheet = tmp_path / "case-a"
    (sheet / "src").mkdir(parents=True)
    (sheet / "index.html").write_text(
        '<title>Invented sheet</title><section id="notebook"></section>',
        encoding="utf-8",
    )
    (sheet / "src" / "movie.mp4").write_bytes(bytes(range(100)))
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    monkeypatch.setenv("SCITEX_SPECSHEET_ROOT", str(tmp_path))
    return tmp_path


def test_the_start_page_lists_a_sheet(library):
    # Arrange
    client = Client()
    # Act
    response = client.get("/")
    # Assert
    assert b'src="s/case-a/index.html"' in response.content


def test_an_explicit_sheet_folder_opens_at_the_root(library, monkeypatch):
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
    monkeypatch.setenv("SCITEX_SPECSHEET_ROOT", str(folder))
    client = Client()
    # Act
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


def test_a_memo_from_another_site_is_refused(library):
    # Arrange
    client = Client()
    # Act
    response = keep(client, HTTP_ORIGIN="https://elsewhere.example")
    # Assert
    assert response.status_code == 403


def test_a_linked_sheet_is_shown(tmp_path, monkeypatch):
    # Arrange
    sheet = tmp_path / "elsewhere"
    (sheet / "src").mkdir(parents=True)
    (sheet / "index.html").write_text(
        '<title>Linked</title><section id="notebook"></section>', encoding="utf-8"
    )
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "one").symlink_to(sheet, target_is_directory=True)
    monkeypatch.setenv("SCITEX_SPECSHEET_ROOT", str(tmp_path / "lib"))
    # Act
    response = Client().get("/s/one/index.html")
    # Assert
    assert response.status_code == 200
