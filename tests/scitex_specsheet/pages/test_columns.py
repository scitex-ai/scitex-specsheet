from html import escape

import pytest

from scitex_specsheet.pages.columns import configured_columns
from scitex_specsheet.pages.render import outputs


def choice(key="spec", label="Requirements", printed=True):
    return {"key": key, "label": label, "print": printed}


@pytest.mark.parametrize(
    "columns, error",
    [
        (None, "ordered list"),
        ([choice("unknown")], "unknown"),
        ([choice(), choice()], "duplicate"),
        ([choice("proposal")], "required"),
        ([choice("video"), choice()], "last"),
        ([choice(printed=1)], "true or false"),
        ([choice(label=" ")], "nonempty"),
    ],
)
def test_rejects_invalid_columns(columns, error):
    with pytest.raises(ValueError, match=error):
        configured_columns({"columns": columns})


def test_project_columns_are_used_as_default(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.yaml").write_text(
        "columns:\n  - {key: spec, label: Project heading, print: true}\n"
    )
    assert configured_columns({}, src)[0]["label"] == "Project heading"


def test_case_columns_override_project_columns(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "config.yaml").write_text("columns: pending\n")
    assert configured_columns({"columns": [choice()]}, src) == [choice()]


def sheet():
    return {
        "client": "Example reader",
        "vendor": "Example maker",
        "project": "Garden kiosk",
        "title": "Reading sheet",
        "date": "2030-01-01",
        "video": "demo.mp4",
        "version": "1",
        "rows": [{
            "ref": "Test A", "group": "Sample", "source": "Handbook, p. 1",
            "spec": "The lamp is green.", "proposal": "A green lamp.",
            "proposal_source": "Plan, p. 2", "implementation": "A lamp was fitted.",
            "capability": "Assembly instructions.", "clips": [],
            "checks": ["Check the lamp."],
        }],
    }


def test_configured_headings_and_cells_follow_the_chosen_order():
    case = sheet()
    case["columns"] = [
        choice("implementation", "Work <done>"), choice(), choice("video", "Recording"),
    ]
    html = outputs(case, {})["index.html"].decode()
    head = html.split('<div class="columns">')[1].split("</div></div>")[0]
    assert head.index(escape("Work <done>")) < head.index("Requirements")
    row = html.split("<article")[1].split("</article>")[0]
    assert row.index("A lamp was fitted.") < row.index("The lamp is green.")
    assert "A green lamp." not in row
    assert "Recording<button" in html


def test_verifier_identifies_spec_when_it_follows_another_column(tmp_path):
    from scitex_specsheet.verify import sheet_html

    case = sheet()
    case["columns"] = [choice("implementation", "Work"), choice(label="Contract")]
    path = tmp_path / "index.html"
    path.write_bytes(outputs(case, {})["index.html"])
    words, labels, findings = sheet_html(path)
    assert words.text == "Thelampisgreen."
    assert "Test A" in labels
    assert not findings


def test_capability_can_link_to_a_page_in_supporting_material():
    case = sheet()
    case["columns"] = [choice(), choice("capability", "Evidence")]
    case["rows"][0]["capability_link"] = {"file": "example.pdf", "page": 3}
    html = outputs(case, {})["index.html"].decode()
    assert 'href="src/example.pdf#page=3"' in html
