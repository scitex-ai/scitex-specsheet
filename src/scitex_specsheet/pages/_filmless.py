"""Adapt the viewer for a finished sheet without a film."""

import re

from .columns import replace_anchor
from .english import translate


def layout(html, files, template):
    notebook = re.compile(r'(<section id="notebook".*?</section>\n)</aside>', re.DOTALL)
    moved = notebook.findall(html)
    html = replace_anchor(html, notebook, "</aside>")
    html = replace_anchor(html, "</main>", "</main>\n" + moved[0])
    html = replace_anchor(
        html, re.compile(r"<body([^>]*)>"), lambda m: f"<body{m[1]} data-filmless>"
    )
    html = replace_anchor(
        html,
        re.compile(r"(<div class=\"videoHead\"[^>]*>).*?</div>"),
        '<div class="videoHead"></div>',
    )
    html = replace_anchor(
        html,
        re.compile(
            r"<dt>Ctrl ＋ M</dt>.*?(<dt>Ctrl / ⌘ (?:＋ K ・|\+ K ·) /</dt>)", re.DOTALL
        ),
        lambda m: m[1],
    )
    files["src/viewer.js"] = viewer(
        files["src/viewer.js"], "src/column-print.js" in files
    )
    return html


def row_memo_assets(html, files, template):
    html = replace_anchor(
        html, "</head>", '<link rel="stylesheet" href="src/row-memos.css">\n</head>'
    )
    files["src/row-memos.css"] = (template / "row-memos.css").read_bytes()
    name = "row-memos.js"
    fragment = (template / name).read_text(encoding="utf-8")
    if '<html lang="en">' in html:
        fragment = translate(name, fragment)
    files["src/memo.js"] = memo(files["src/memo.js"], fragment.encode())
    if "src/column-print.js" in files:
        files["src/column-print.js"] = replace_anchor(
            files["src/column-print.js"],
            b"          cell.append(content);\n        }",
            b"          cell.append(content);\n        }\n"
            b'        const history = block.querySelector(".rowMemoHistory");\n'
            b"        if (history?.childElementCount) {\n"
            b'          const cell = add(add(body, "tr"), "td");\n'
            b"          cell.colSpan = Math.max(1, selected.length);\n"
            b'          cell.append(history.closest(".rowMemo").cloneNode(true));\n'
            b"        }",
        )
    return html


def viewer(script, columns):
    edits = (
        (
            re.compile(
                rb'\.concat\((?:"[^"]+"|document\.querySelector\("\.videoHead"\)\.childNodes\[0\]\.textContent)\);'
            ),
            b";",
        ),
        (b"const VIDEO = labels.length-1;", b"const VIDEO = labels.length;"),
        (
            b'[...document.querySelectorAll(".columns>div"), document.querySelector(".videoHead")].forEach',
            b'document.querySelectorAll(".columns>div").forEach',
        ),
        (b"folded.size <= VIDEO", b"folded.size < VIDEO"),
        (
            b'if (e.ctrlKey ? key !== "m" : key !== "n" && key !== "p") return;',
            b'if (e.ctrlKey || (key !== "n" && key !== "p")) return;',
        ),
        (b'  if (e.ctrlKey) byId("memo").click();\n  else step', b"  step"),
        (
            re.compile(
                rb'(document\.addEventListener\("keydown", event => \{.*?const key = event.key.toLowerCase\(\);\n).*?(  else if \(key === "/"\) openFinder\(\);)',
                re.DOTALL,
            ),
            lambda m: (
                m[1]
                + b"  if (event.ctrlKey || event.altKey) return;\n"
                + m[2].replace(b"else if", b"if", 1)
            ),
        ),
    )
    for anchor, replacement in edits:
        script = replace_anchor(script, anchor, replacement)
    if columns:
        script = replace_anchor(
            script,
            b'[...kinds.map(kind => kind === "work" ? "implementation" : kind), "video"]',
            b'kinds.map(kind => kind === "work" ? "implementation" : kind)',
        )
    return script


def memo(script, fragment):
    # Keep the existing store, revision history and exchange formats for row notes.
    edits = (
        (b"  read();\n  start(here());", fragment + b"  read();\n  start(here());"),
        (
            b"    renderStatus(deliveryWarnings.size > 0);\n    const marks",
            b"    renderStatus(deliveryWarnings.size > 0);\n    reportRowSaves();\n    const marks",
        ),
        (
            b'    if (list.querySelector("textarea")) return confirms();\n    list.replaceChildren();',
            b'    const histories = [list, ...Array.from(rowMemos.values(), row => row.history)];\n    if (histories.some(history => history.querySelector("textarea"))) return confirms();\n    for (const history of histories) history.replaceChildren();',
        ),
    )
    for anchor, replacement in edits:
        script = replace_anchor(script, anchor, replacement)
    return replace_anchor(
        script,
        b"list.append(section);",
        b"memoHistory(item).append(section);",
        expected=2,
    )
