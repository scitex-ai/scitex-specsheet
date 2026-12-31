"""The SDK's language switch on the screen."""

import pytest
from django.test import Client


@pytest.mark.parametrize("query,word", [("", "Original specification (PDF or Markdown)"), ("?lang=ja", "仕様書の原本")])
def test_the_screen_is_english_until_japanese_is_chosen(query, word):
    # Arrange
    client = Client()
    # Act
    response = client.get("/check/" + query)
    # Assert
    assert word in response.content.decode()


def test_the_choice_is_remembered():
    # Arrange
    client = Client()
    client.get("/check/?lang=ja")
    # Act
    response = client.get("/check/")
    # Assert
    assert "仕様書の原本" in response.content.decode()
