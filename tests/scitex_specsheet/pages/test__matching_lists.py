"""Matching lists in an opt-in column layout."""

import json

import pytest
import test_render_agreed
from test_columns import choice, sheet

from scitex_specsheet.pages.build import run
from scitex_specsheet.pages.readability import read
from scitex_specsheet.pages.render import outputs

browser_page = test_render_agreed.browser_page


def list_case():
    case = sheet()
    case["draft"] = True
    case["video"] = ""
    case["columns"] = [
        choice(),
        choice("proposal", "Plan"),
        choice("implementation", "Work"),
        choice("checks", "Checks"),
    ]
    first = "The first item has several words. " * 10
    case["rows"][0].update(
        proposal=[first.strip(), "Second plan."],
        implementation=["First done.", "Second done."],
        status="draft",
        capability_source="Example notes",
        checks=["First check.", "Second check."],
    )
    return case


@pytest.fixture
def matching_page(tmp_path, browser_page):
    for name, data in outputs(list_case(), {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    browser_page.emulate_media(reduced_motion="reduce")
    browser_page.goto((tmp_path / "index.html").as_uri())
    return browser_page


POSITIONS = """() => {
  const groups = ['.proposalPoints', '.own .points', '.checks'];
  const items = groups.flatMap(group => [...document.querySelectorAll(group)]
    .filter(list => !list.closest('.folded')).map(list => list.children[1]));
  return items.map(item => Math.round(item.getBoundingClientRect().top));
}"""


def test_matching_items_share_a_height_in_all_three_columns(matching_page):
    # Arrange
    matching_page.wait_for_function(f"() => new Set(({POSITIONS})()).size === 1")

    # Act
    heights = matching_page.evaluate(POSITIONS)

    # Assert
    assert heights == [heights[0]] * 3


def test_matching_items_realign_at_a_shorter_height_after_fold(matching_page):
    # Arrange
    matching_page.wait_for_function(f"() => new Set(({POSITIONS})()).size === 1")
    before = matching_page.evaluate(POSITIONS)[0]

    # Act
    matching_page.locator('.columns > [data-column="proposal"] [data-side=left]').click()
    matching_page.wait_for_function(
        f"limit => {{ const ys = ({POSITIONS})(); return ys.length === 2 && ys[0] === ys[1] && ys[0] < limit; }}",
        arg=before,
    )
    after = matching_page.evaluate(POSITIONS)

    # Assert
    assert len(after) == 2 and after[0] == after[1] < before


@pytest.fixture
def unequal_lists(tmp_path, capsys):
    src = tmp_path / "src"
    src.mkdir()
    case = list_case()
    case["rows"][0]["checks"].pop()
    (src / "case.json").write_text(json.dumps(case))
    run(tmp_path, build=True)
    return tmp_path, capsys.readouterr().out


def test_unequal_lists_warn_with_row_and_counts(unequal_lists):
    # Arrange
    expected = "Test A: proposal 2, implementation 2, checks 1"

    # Act
    _, warning = unequal_lists

    # Assert
    assert expected in warning


def test_unequal_lists_keep_the_standard_row_layout(unequal_lists):
    # Arrange
    folder, _ = unequal_lists

    # Act
    html = (folder / "index.html").read_bytes()

    # Assert
    assert b"data-matching-list" not in html


def test_readability_accepts_list_fields_with_project_columns(tmp_path):
    # Arrange
    src = tmp_path / "src"
    src.mkdir()
    case = list_case()
    (src / "config.yaml").write_text(json.dumps({"columns": case.pop("columns")}))
    (src / "case.json").write_text(json.dumps(case))

    # Act
    hints = read(tmp_path)

    # Assert
    assert any("Row Test A" in hint for hint in hints)
