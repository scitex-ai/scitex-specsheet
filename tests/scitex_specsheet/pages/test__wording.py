"""Check Japanese promises against completed work in an invented sheet."""

import json

import pytest
import test_build

from scitex_specsheet.pages import build
from scitex_specsheet.pages.proofs import check_proofs

job = test_build.job


def wording_case(promise, tick):
    return {
        "proof_check": {"wording": "ja"},
        "rows": [
            {
                "ref": "1.1",
                "proposal": [promise],
                "implementation": [f"[x] {tick}"],
                "proof": ["—"],
            }
        ],
    }


@pytest.mark.parametrize(
    "promise,tick",
    [
        ("点検する", "点検した"),
        ("係員が来る", "係員が来た"),
        ("バスがくる", "バスがきた"),
        ("倉庫へ行く", "倉庫へ行った"),
        ("窓口へいく", "窓口へいった"),
        ("台帳に残します", "台帳に残しました"),
        ("条件を示す", "条件を示した"),
        ("番号を書く", "番号を書いた"),
        ("接続を急ぐ", "接続を急いだ"),
        ("部品を使う", "部品を使った"),
        ("順番を待つ", "順番を待った"),
        ("棚へ運ぶ", "棚へ運んだ"),
        ("記録を読む", "記録を読んだ"),
        ("布を縫う", "布を縫った"),
        ("木が枯れて死ぬ", "木が枯れて死んだ"),
        ("欄を埋める", "欄を埋めた"),
        ("札を借りる", "札を借りた"),
        ("道を走る", "道を走った"),
        ("家に帰る", "家に帰った"),
        ("表を見る", "表を見た"),
        ("控えを取る", "控えを取った"),
        ("棚を作る", "棚を作った"),
        ("部品をさわる", "部品をさわった"),
        ("公開しない", "公開していない"),
        ("番号を書かない", "番号を書いていない"),
        ("設置を急がない", "設置を急いでいない"),
        ("記録を残さない", "記録を残していない"),
        ("列で待たない", "列で待っていない"),
        ("ふたを取らない", "ふたを取っていない"),
        ("部品を使わない", "部品を使っていない"),
        ("棚へ運ばない", "棚へ運んでいない"),
        ("記録を読まない", "記録を読んでいない"),
        ("木が死なない", "木が死んでいない"),
        ("欄を埋めない", "欄を埋めていない"),
        ("札を借りない", "札を借りていない"),
        ("図を見ない", "図を見ていない"),
    ],
)
def test_verb_endings_match(tmp_path, promise, tick):
    # Arrange
    case = wording_case(promise, tick)
    # Act
    result = check_proofs(case, tmp_path)
    # Assert
    assert result is None


@pytest.mark.parametrize(
    "promise,tick",
    [
        ("条件を示す", "条件を消した"),
        ("記録を残す", "記録を捨てた"),
        ("部品を使う", "部品を断った"),
        ("点検する", "点検させた"),
        ("係員が来る", "係員が来ていた"),
        ("倉庫へ行く", "倉庫へ行いた"),
        ("番号を書く", "番号を書った"),
        ("接続を急ぐ", "接続を急いった"),
        ("順番を待つ", "順番を待てた"),
        ("棚へ運ぶ", "棚へ運った"),
        ("記録を読む", "記録を読めた"),
        ("部品をさわる", "部品をさわれた"),
        ("番号を書かない", "番号を書いてきていない"),
        ("記録を読まない", "記録を読めていない"),
        ("部品を使わない", "部品を使えていない"),
        ("欄を埋めない", "欄を埋められていない"),
        ("公開しない", "公開した"),
        ("確認です", "棚を片づけた"),
    ],
)
def test_other_verb_forms_do_not_match(tmp_path, promise, tick):
    # Arrange
    case = wording_case(promise, tick)
    # Act
    # Assert
    with pytest.raises(ValueError, match="does not match implementation"):
        check_proofs(case, tmp_path)


def test_build_prints_uncertain_wording_together(job, capsys):
    # Arrange
    path = job / "src/case.json"
    case = json.loads(path.read_text())
    case["proof_check"] = {"wording": "ja"}
    pairs = [("確認です", "確認した"), ("異常がない", "異常が出ていない")]
    for row, (promise, tick) in zip(case["rows"], pairs):
        row.update(
            proposal=[promise],
            proposal_source="Test plan",
            implementation=[f"[x] {tick}"],
            proof=["—"],
        )
    path.write_text(json.dumps(case))
    # Act
    build.run(job, True)
    review = [
        line
        for line in capsys.readouterr().out.splitlines()
        if "Read these pairs" in line or any(tick in line for _, tick in pairs)
    ]
    # Assert
    assert review == [
        "Read these pairs yourself (2):",
        "1.1: proposal[1] '確認です' → implementation[1] '確認した'",
        "1.2: proposal[1] '異常がない' → implementation[1] '異常が出ていない'",
    ]


@pytest.mark.parametrize(
    "promise,tick",
    [
        ("品（甲：乙）を使う", "品（甲：乙）を使った"),
        ("品（箱（甲：乙）入り）を使う：青", "品（箱（甲：乙）入り）を使った：青"),
        ("品を使う：青（箱（甲：乙）入り）", "品を使った：青（箱（甲：乙）入り）"),
    ],
)
def test_colons_inside_brackets_are_part_of_the_text(tmp_path, promise, tick):
    # Arrange
    case = wording_case(promise, tick)
    # Act
    result = check_proofs(case, tmp_path)
    # Assert
    assert result is None


def test_colon_outside_nested_brackets_still_starts_detail(tmp_path):
    # Arrange
    case = wording_case(
        "品（箱（甲：乙）入り）を使う：青", "品（箱（甲：乙）入り）を使った：赤"
    )
    # Act
    # Assert
    with pytest.raises(ValueError, match="does not match implementation"):
        check_proofs(case, tmp_path)
