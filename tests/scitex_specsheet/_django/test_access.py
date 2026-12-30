"""Who may connect."""

import pytest
from django.test import Client, override_settings

from scitex_specsheet._django import key
from scitex_specsheet._django.standalone import serve

MIDDLEWARE = ["scitex_specsheet._django.access.OnlyNamedClients"]


@pytest.mark.parametrize("address,status", [("192.0.2.7", 200), ("127.0.0.1", 200), ("192.0.2.8", 403)])
def test_only_named_machines_are_answered(address, status):
    # Arrange
    client = Client(REMOTE_ADDR=address)
    # Act
    with override_settings(MIDDLEWARE=MIDDLEWARE, SPECSHEET_CLIENTS=("192.0.2.7",)):
        response = client.get("/check/")
    # Assert
    assert response.status_code == status


@pytest.mark.parametrize("host,clients", [("192.0.2.1", ()), ("0.0.0.0", ("192.0.2.7",))])
def test_an_open_address_is_refused(host, clients):
    # Arrange
    port = 0
    # Act
    start = pytest.raises(ValueError)
    # Assert
    with start:
        serve(port, host=host, clients=clients)


def test_a_foreign_host_name_is_refused_on_reads():
    # Arrange
    client = Client()
    # Act
    with override_settings(MIDDLEWARE=MIDDLEWARE, ALLOWED_HOSTS=["192.0.2.1"]):
        response = client.get("/check/", HTTP_HOST="elsewhere.example")
    # Assert
    assert response.status_code == 400


KEYED = {"MIDDLEWARE": MIDDLEWARE, "SPECSHEET_KEY": "invented-key"}


def test_a_request_without_the_key_is_refused_even_on_this_machine():
    # Arrange
    client = Client()
    # Act
    with override_settings(**KEYED):
        response = client.get("/check/")
    # Assert
    assert response.status_code == 403


def test_the_key_link_opens_the_screen_and_leaves_a_strict_cookie():
    # Arrange
    client = Client()
    # Act
    with override_settings(**KEYED):
        first = client.get("/check/?key=invented-key")
        second = client.get("/check/")
    # Assert
    assert (first.status_code, first["Location"], first.cookies["specsheet_key"]["samesite"], second.status_code) == (302, "/check/", "Strict", 200)


def test_a_wrong_key_is_refused():
    # Arrange
    client = Client()
    # Act
    with override_settings(**KEYED):
        response = client.get("/check/?key=wrong")
    # Assert
    assert response.status_code == 403


def test_an_empty_key_file_is_refused(tmp_path, monkeypatch):
    # Arrange
    file = tmp_path / "access.key"
    file.write_text("\n", encoding="utf-8")
    monkeypatch.setenv("SCITEX_SPECSHEET_KEY_FILE", str(file))
    # Act
    start = pytest.raises(ValueError)
    # Assert
    with start:
        key.load()
