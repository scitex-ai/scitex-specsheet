import pytest

from scitex_specsheet.pages._tick_hints import tick_hints


@pytest.mark.parametrize(
    "text,expected",
    [
        ("（１）〜（１０）の項目を実施した", ("one tick covers",)),
        ("第1工程と第2工程を終えた", ("one tick covers",)),
        ("①、②を画面に出した", ("one tick covers",)),
        ("(1)及び(2)を記録した", ("one tick covers",)),
        ("全画面を見た", ("one tick covers",)),
        ("すべての帳票を出した", ("one tick covers",)),
        ("項目1～3を調べた", ("one tick covers",)),
        ("使いやすさを重視した。", ("a tick states",)),
        ("個人情報に配慮した", ("a tick states",)),
        ("早い納品を目指した", ("a tick states",)),
        ("短く書くよう努めた", ("a tick states",)),
        ("（１）を実施した", ()),
        ("第1工程を終えた", ()),
        ("2030年1月5日〜2月10日に行った", ()),
        ("10〜20 件を試した", ()),
        ("画面と帳票を作った", ()),
        ("4(1)に記載した", ()),
        ("一覧を画面に出した", ()),
        ("配慮した点を表に書いた", ()),
        ("目標の値を測った", ()),
    ],
)
def test_tick_hint_message(text, expected):
    # Arrange
    words = text

    # Act
    hints = tuple(" ".join(hint.split()[:3]) for hint in tick_hints(words))

    # Assert
    assert hints == expected
