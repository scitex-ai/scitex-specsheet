"""The name the sheet starts with."""

from django.test import Client, RequestFactory

from scitex_specsheet._django.identity import display_name


class Signed:
    is_authenticated = True

    def get_full_name(self):
        return "Sample Reader"

    def get_username(self):
        return "reader"


def test_a_hosted_account_names_itself(tmp_path):
    # Arrange
    request = RequestFactory().get("/")
    request.user = Signed()
    # Act
    name = display_name(request, tmp_path)
    # Assert
    assert name == "Sample Reader"


def test_the_screen_alone_takes_the_git_name(tmp_path, scoped_environment):
    # Arrange
    (tmp_path / "gitconfig").write_text("[user]\n\tname = Sample Owner\n", encoding="utf-8")
    # Act
    with scoped_environment(GIT_CONFIG_GLOBAL=tmp_path / "gitconfig"):
        name = display_name(RequestFactory().get("/"), tmp_path)
    # Assert
    assert name == "Sample Owner"


def test_another_machine_is_not_given_the_owners_name(tmp_path):
    # Arrange
    request = RequestFactory().get("/", REMOTE_ADDR="192.0.2.7")
    # Act
    name = display_name(request, tmp_path)
    # Assert
    assert name == ""


def test_a_sheet_asks_for_the_name(tmp_path, scoped_environment):
    # Arrange
    sheet = tmp_path / "one"
    (sheet / "src").mkdir(parents=True)
    (sheet / "index.html").write_text('<title>A</title><section id="notebook"></section>', encoding="utf-8")
    # Act
    with scoped_environment(SCITEX_SPECSHEET_ROOT=tmp_path):
        response = Client().get("/s/one/api/me")
    # Assert
    assert (response.status_code, bool(response.json()["name"])) == (200, True)
