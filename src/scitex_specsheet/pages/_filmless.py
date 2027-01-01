"""Adapt the viewer for a finished sheet without a film."""

import re

from .columns import replace_anchor


def layout(html, files, template, lang):
    notebook = re.compile(r'(<section id="notebook".*?</section>\n)</aside>', re.DOTALL)
    moved = notebook.findall(html)
    html = replace_anchor(html, notebook, "</aside>")
    status = '<small id="markSaveStatus" role="status" hidden></small>'
    html = replace_anchor(html, "</main>", "</main>\n" + moved[0] + status)
    html = replace_anchor(
        html, re.compile(r"<body([^>]*)>"), lambda m: f"<body{m[1]} data-filmless>"
    )
    html = replace_anchor(
        html, "</head>", '<link rel="stylesheet" href="src/row-memos.css">\n</head>'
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
    files["src/row-memos.css"] = (template / "row-memos.css").read_bytes()
    files["src/viewer.js"] = viewer(
        files["src/viewer.js"], "src/column-print.js" in files
    )
    files["src/memo.js"] = memo(
        files["src/memo.js"], (template / "row-memos.js").read_bytes(), lang
    )
    files["src/marks.js"] = marks(files["src/marks.js"], lang)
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


def memo(script, fragment, lang):
    # Keep the existing store, revision history and exchange formats for row notes.
    row_notes = "行のメモ" if lang == "ja" else "Row memos"
    edits = (
        (b"  read();\n  start(here());", fragment + b"  read();\n  start(here());"),
        (
            b"  function store(item) {",
            b"  let saveRequest = 0;\n  function store(item) {\n    const sent = ++saveRequest;\n    if (item.row && !item.kind) pendingRowSaves.set(item.row, sent);",
        ),
        (
            b".then(r => { shared =",
            b".then(r => { reportRowSave(item, r.ok, sent); shared =",
        ),
        (
            b".catch(() => { shared =",
            b".catch(() => { reportRowSave(item, false, sent); shared =",
        ),
        (
            b"store({time:item.time,file:item.file,chapter:item.chapter,",
            b"store({time:item.time,file:item.file,row:item.row,version:item.version,chapter:item.chapter,",
        ),
        (
            b"const jumpTo = button(",
            b'const jumpTo = item.row ? document.createTextNode("") : button(',
        ),
        (
            b'    if (list.querySelector("textarea")) return confirms();\n    list.replaceChildren();',
            b'    const histories = [list, ...Array.from(rowMemos.values(), row => row.history)];\n    if (histories.some(history => history.querySelector("textarea"))) return confirms();\n    for (const history of histories) history.replaceChildren();',
        ),
        (
            b"store({time:n.time,file:n.file,chapter:",
            b"store({time:n.time,file:n.file,row:n.row,version:n.version,chapter:",
        ),
        (
            b'label(n)+"\xef\xbc\x88"+who(n.party)',
            b'(label(n) + (n.row ? " [row:" + encodeURIComponent(n.row) + "]" : ""))+"\xef\xbc\x88"+who(n.party)',
        ),
        (
            b"      fresh.push({time:n.time,file:mainSource,chapter:n.chapter,",
            b"      const row = / \\[row:([^\\]]+)\\]$/.exec(n.chapter);\n      fresh.push({time:n.time,file:mainSource,row:row ? decodeURIComponent(row[1]) : undefined,chapter:row ? n.chapter.slice(0, row.index) : n.chapter,",
        ),
        (
            re.compile(rb'const FILM = "[^"]+", FILM_END = "[^"]+";'),
            f'const FILM = "{row_notes}", FILM_END = "{row_notes} / END";'.encode(),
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


def marks(script, lang):
    message = (
        "印を共有先に保存できませんでした。"
        if lang == "ja"
        else "The mark could not be saved to the server."
    )
    script = replace_anchor(
        script,
        b"  function store(r, undoing) {",
        f'''  let saveRequest = 0;
  function showSave(ok, sent) {{
    if (sent !== saveRequest) return;
    const info = document.querySelector("#markSaveStatus");
    info.textContent = ok ? "" : "{message}";
    info.hidden = ok;
  }}
  function store(r, undoing) {{
    const sent = ++saveRequest;'''.encode(),
    )
    return replace_anchor(
        script,
        b"body: JSON.stringify({scope, item: r})}).catch(() => {});",
        b"body: JSON.stringify({scope, item: r})})\n"
        b"      .then(result => showSave(result.ok, sent), () => showSave(false, sent));",
    )
