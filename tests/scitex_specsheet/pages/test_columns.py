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


def test_changed_viewer_anchor_stops_the_build():
    from scitex_specsheet.pages.columns import column_viewer
    from scitex_specsheet.pages.render import page_file

    # Arrange
    script = page_file("viewer.js", "en").replace(
        "function glide(i, change)", "function glide(index, change)"
    )

    # Act / Assert
    with pytest.raises(ValueError, match="function glide"):
        column_viewer(script.encode(), b"")


@pytest.mark.parametrize(
    "lang,draft,client,expected",
    [
        ("en", False, False, "b935e0b639d92e0e2812a4eafc7de6c0589825adecf385840e2cdf2f7471bb1c"),
        ("en", False, True, "adc449ab4b54933c2904e3509368c52b580191c3bc9142f497ffe34c9c40d172"),
        ("en", True, False, "64d2e286bbb889787ba1587db880809dbd09d2a235947b4909f2344653e89618"),
        ("ja", False, False, "4cea87793fd2a3ac7ee90e3b945ecf9c1541b6545d188ff4d21d6601aef02ea7"),
        ("ja", False, True, "78bb7ad1166a9e80b552724946748bfe5a7e49618a953937f7d360d01d9558b2"),
        ("ja", True, False, "e593dce47d2f5b33519e68c0f277daa3de258da6348bd13792559435ad78c914"),
    ],
)
def test_legacy_viewer_bytes_match_baseline(lang, draft, client, expected):
    import hashlib

    case = sheet()
    case.update(lang=lang, draft=draft)
    if draft:
        case["video"] = ""
    files = outputs(case, {}, client=client)
    # Captured on the baseline revision. Includes HTML and print styles.
    hashes = {key: hashlib.sha256(value).hexdigest() for key, value in sorted(files.items())}
    assert hashlib.sha256(repr(hashes).encode()).hexdigest() == expected
