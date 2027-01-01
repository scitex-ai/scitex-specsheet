"""The opt-in column layout for an offline sheet."""

import re
from html import escape

from ..storage import PROJECT_DIR, english_name
from . import project
from ._case import column_labels, japanese, require, say

KEYS = ("spec", "proposal", "capability", "implementation", "proof", "checks", "video")

TECHNICAL_PROPOSAL = "technical-proposal"
_STANDARD_FORM = (
    ("spec", "仕様書", "Specification"),
    ("proposal", "提案仕様", "Proposal"),
    ("proof", "技術裏付け等", "Technical basis"),
    ("implementation", "実装等", "Implementation"),
    ("checks", "確認事項", "Checks"),
    ("video", "動画", "Video"),
)


def form_columns(lang, form=None):
    """Make explicit column settings for a new sheet or technical proposal."""
    entries = _STANDARD_FORM[:4] if form == TECHNICAL_PROPOSAL else _STANDARD_FORM
    return [
        {"key": key, "label": say(lang, ja, en), "print": True, "folded": False}
        for key, ja, en in entries
    ]


def technical_columns(case, src):
    """Keep the sheet's headings when preparing a technical proposal copy."""
    chosen = form_columns("ja" if japanese(case) else "en", TECHNICAL_PROPOSAL)
    labels = dict(column_labels(case))
    labels.update(
        (column["key"], column["label"])
        for column in configured_columns(case, src) or ()
    )
    return [
        {**column, "label": labels.get(column["key"], column["label"])}
        for column in chosen
    ]


def technical_proposal(case, src):
    """Project the case onto the four columns before rendering the client copy."""
    header = ("client", "vendor", "project", "title", "date", "lang", "version")
    fields = (
        "ref", "group", "item", "source", "spec", "proposal_source", "proposal",
        "implementation", "proof", "proof_files", "statements",
    )
    proposal = {key: case[key] for key in header if key in case}
    proposal["columns"] = technical_columns(case, src)
    proposal["documents"] = case.get("documents", {})
    proposal["results"] = case.get("results", {})
    proposal["rows"] = []
    for row in case["rows"]:
        visible = {key: row[key] for key in fields if key in row}
        if isinstance(visible.get("proof"), dict):
            visible["proof"] = {
                key: value for key, value in visible["proof"].items()
                if key in ("text", "files")
            }
        proposal["rows"].append(visible)
    return proposal


def default_heading(key, lang):
    if key == "implementation":
        return say(lang, "実装等", "Implementation")
    if key == "proof":
        return say(lang, "技術裏付け等", "Proof")
    return None


def config_path(folder):
    if folder.parts[-3:] == (*PROJECT_DIR.parts, "page"):
        return folder.parent / "config.yaml"
    return folder / "src/config.yaml"


def configured_columns(case, src=None):
    if "columns" in case:
        columns = case["columns"]
        where = "case.columns"
    elif src is not None:
        path = config_path(src.parent)
        options = project._config(path)
        if "columns" not in options:
            return None
        columns = options["columns"]
        where = f"{path}: columns"
    else:
        return None
    require(isinstance(columns, list), f"{where}: use an ordered list")
    keys, faults, resolved = set(), [], []
    lang = "ja" if japanese(case) else "en"
    for index, column in enumerate(columns):
        item = f"{where}[{index}]"
        if not isinstance(column, dict):
            faults.append(f"{item}: use an object with key, label and print")
            continue
        key = column.get("key")
        if key not in KEYS:
            faults.append(f"{item}: unknown column key {key!r}")
        elif key in keys:
            faults.append(f"{item}: duplicate column key {key!r}")
        else:
            keys.add(key)
        if key == "video" and index != len(columns) - 1:
            faults.append(f"{item}: video must be last")
        label = column.get("label", default_heading(key, lang))
        resolved.append({**column, "label": label})
        if not isinstance(label, str) or not label.strip():
            faults.append(f"{item}: label must be nonempty text")
        if type(column.get("print")) is not bool:
            faults.append(f"{item}: print must be true or false")
        if "folded" in column and type(column["folded"]) is not bool:
            faults.append(f"{item}: folded must be true or false")
    if "spec" not in keys:
        faults.append(f"{where}: spec is required")
    require(not faults, "\n".join(faults))
    return resolved


def capability_file(row, src, documents):
    link = row.get("capability_link")
    where = f"{row['ref']}: capability_link"
    require(isinstance(link, dict), f"{where}: use an object with file and page")
    name, page = link.get("file"), link.get("page")
    require(
        isinstance(name, str) and english_name(name), f"{where}: use a filename in src/"
    )
    require(type(page) is int and page > 0, f"{where}: page must be a positive integer")
    path = src / name
    require(
        path.is_file() and not path.is_symlink(),
        f"{where}: file is missing or linked: {name}",
    )
    settings = documents.get(name) if isinstance(documents, dict) else None
    require(
        isinstance(settings, dict) and settings.get("share") is True,
        f"{where}: the ZIP would contain all of {name}; "
        "allow it with share: true under documents",
    )
    return name


def initially_folded(column, case):
    if "folded" in column:
        return column["folded"]
    key = column["key"]
    if key not in {"capability", "proof"}:
        return False
    if "capability_open" in case:
        return not case["capability_open"]
    for row in case["rows"]:
        evidence = row.get(key) or (key == "proof" and row.get("proof_files"))
        if evidence and not any(
            row.get(field) for field in ("proposal", "implementation")
        ):
            return False
    return True


def column_headers(html, columns, lang, case):
    """Replace the default headings after substituting the legacy template."""
    text_columns = [column for column in columns if column["key"] != "video"]
    nav = "".join(
        f"<button>{escape(column['label'])}</button>" for column in text_columns
    )
    html = replace_anchor(
        html, re.compile(r"(<nav\b[^>]*>)[^\n]*?(</nav>)"), lambda m: m[1] + nav + m[2]
    )
    heads = []
    for index, column in enumerate(text_columns):
        key, label = column["key"], column["label"]
        attributes = print_attributes(column)
        if key == "checks":
            attributes += ' class="todo"'
        if initially_folded(column, case):
            attributes += ' data-start-folded="left"'
        heads.append(
            f"<div {attributes}>{fold(index, 'left', label, lang)}"
            f"{escape(label)}{fold(index, 'right', label, lang)}</div>"
        )
    html = replace_anchor(
        html,
        re.compile(r'(<div class="columns">\n).*?(\n</div></div>\n)', re.DOTALL),
        lambda m: m[1] + "".join(heads) + m[2],
    )
    if columns[-1]["key"] == "video":
        label = columns[-1]["label"]
        video = escape(label) + fold(len(text_columns), "right", label, lang)
        attributes = print_attributes(columns[-1])
        if initially_folded(columns[-1], case):
            attributes += ' data-start-folded="right"'
        html = replace_anchor(
            html,
            re.compile(r'<div class="videoHead">[^\n]*?</div>'),
            lambda _: f'<div class="videoHead" {attributes}>{video}</div>',
        )
    else:
        html = replace_anchor(
            html,
            "</head>",
            "<style>aside,#split,#memo{display:none!important}</style></head>",
        )
    names = escape(" / ".join(column["label"] for column in text_columns))
    return replace_anchor(
        html,
        re.compile(r'(?<=class="sheet" tabindex="0" aria-label=")[^"]*'),
        names,
    )


def fold(index, side, label, lang):
    direction = say(lang, "左" if side == "left" else "右", side)
    action = say(
        lang, f"{label}を{direction}に畳む", f"Fold {label} to the {direction}"
    )
    return (
        f'<button type="button" data-fold="{index}" data-side="{side}" '
        f'aria-label="{escape(action)}">{"‹" if side == "left" else "›"}</button>'
    )


def print_attributes(column):
    key, label = column["key"], escape(column["label"])
    printed = "yes" if column["print"] else "no"
    return f'data-column="{key}" data-label="{label}" data-print="{printed}"'


def replace_anchor(text, anchor, replacement, *, expected=1):
    """Refuse to build when a template edit removes or duplicates an anchor."""
    pattern = (
        re.compile(re.escape(anchor)) if isinstance(anchor, (str, bytes)) else anchor
    )
    edited, count = pattern.subn(
        lambda match: replacement(match) if callable(replacement) else replacement,
        text,
    )
    name = anchor if isinstance(anchor, (str, bytes)) else pattern.pattern
    require(
        count == expected,
        f"column template anchor {name!r}: expected {expected}, found {count}",
    )
    return edited


def column_viewer(script, folds, *, agreements=False):
    """Adapt the shared viewer only for configured columns."""
    script = replace_anchor(
        script,
        re.compile(
            rb'^const labels = \[\.\.\.document\.querySelectorAll\("nav button"\)\]'
            rb'\.map\(b => b\.textContent\)\.concat\("[^"]+"\);$',
            re.MULTILINE,
        ),
        b'const labels = [...document.querySelectorAll("nav button")].map(b => b.textContent)\n'
        b'  .concat(document.querySelector(".videoHead").childNodes[0].textContent);',
    )
    script = replace_anchor(
        script,
        re.compile(rb"^const kinds = [^\n]+;\nconst weights = [^\n]+;$", re.MULTILINE),
        b'const kinds = [...document.querySelectorAll(".columns>[data-column]")]\n'
        b'  .map(cell => cell.dataset.column === "implementation" ? "work" : cell.dataset.column);\n'
        + b"\n"
        + folds
        + b"\nconst weights = kinds.map(() => 1);",
    )
    restore = b'if (able && !able.dataset.open) { folded.set(kinds.indexOf("capability"), "left"); layout(); }'
    edits = (
        (b'weights[i]+"fr"', b'"minmax(0,"+weights[i]+"fr)"'),
        (b"function glide(i, change)", b"function glide(i, change, after)"),
        (b"function layout() {", b"function layout() {\n  rememberFolds();"),
        (
            restore,
            b'[...document.querySelectorAll(".columns>div,.videoHead")].forEach((cell, i) => {\n'
            b"  if (cell.dataset.startFolded) folded.set(i, cell.dataset.startFolded);\n"
            b"});\nrestoreFolds();",
        ),
        (b"change(); return;", b"change(); after(); return;"),
        (b"    layout();\n    hold();", b"    layout();\n    hold();\n    after();"),
        (
            b"button.onclick = () => glide(i, () => { folded.delete(i); layout(); });",
            b"button.onclick = e => glide(i, () => { folded.delete(i); layout(); }, "
            b"() => { if (e.detail === 0) focusFold(i, false); });",
        ),
        (
            b"button.onclick = () => glide(i, () => { folded.set(i, side); layout(); });",
            b"button.onclick = e => glide(i, () => { folded.set(i, side); layout(); }, "
            b"() => { if (e.detail === 0) focusFold(i, true); });",
        ),
        (b"article a", b"article a[data-time]"),
    )
    for anchor, replacement in edits:
        script = replace_anchor(script, anchor, replacement)
    return replace_anchor(
        script, b".agreement a", b".agreement a[data-time]", expected=int(agreements)
    )


def proof_assets(files, matching, *, proof_column=True, statements=False):
    """Adapt the viewer and print layout for aligned proof and statement rows."""
    if proof_column:
        files["src/viewer.js"] = replace_anchor(
            files["src/viewer.js"],
            b"drawings[kind]",
            b'(kind === "proof" ? drawings.capability : drawings[kind])',
        )
    if not matching:
        return
    files["src/matching-lists.js"] = replace_anchor(
        files["src/matching-lists.js"],
        b"      const open = lists.filter",
        b"""      if (row.hasAttribute("data-proof-list")) {
        const cells = row.querySelectorAll(":scope > [data-column]");
        const groups = [...cells].map(cell => [...cell.querySelectorAll(
          ".proposalPoints>li,.own>.points>li,.proofAlignedWork>.points>li,.proofPoints>li,.checks>li"
        )]);
        for (const group of groups) {
          for (const item of group) {
            item.style.minHeight = "";
            item.style.marginTop = "";
          }
        }
        const items = groups.filter((group, index) => (
          !cells[index].classList.contains("folded") &&
          group.length === size + Number(cells[index].dataset.column === "checks")
        ));
        for (let i = 0; i < size; i++) {
          const top = Math.max(...items.map(list => list[i].getBoundingClientRect().top));
          for (const list of items) {
            const gap = top - list[i].getBoundingClientRect().top;
            const previous = list[i - 1];
            if (previous) previous.style.minHeight = previous.getBoundingClientRect().height + gap + "px";
            else list[i].style.marginTop = gap + "px";
          }
        }
        continue;
      }
      const open = lists.filter""",
    )
    files["src/matching-lists.css"] = (
        replace_anchor(
            files["src/matching-lists.css"],
            b".proposalPoints,.own>.points,ul.checks",
            b".proposalPoints,.own>.points,ul.checks,.proofAlignedWork>.points,.proofPoints",
            expected=2,
        )
        + b"\n.proofPoints{padding-left:1.25em;overflow-wrap:anywhere}\n"
    )
    if statements:
        _statement_screen_assets(files)
    if "src/column-print.js" not in files:
        return
    files["src/column-print.js"] = replace_anchor(
        files["src/column-print.js"],
        b"  function printTable() {",
        b"""  function alignProof(body, row, size) {
    for (const work of row.querySelectorAll(".own,.proofAlignedWork")) {
      const [first, ...following] = work.querySelectorAll(":scope > .points");
      for (const next of following) {
        while (first.nextSibling !== next) first.lastElementChild.append(first.nextSibling);
        first.append(...next.children);
        next.remove();
      }
    }
    const cellLists = [...row.cells].map(cell => [cell, cell.querySelector(
      ".proposalPoints,.own>.points,.proofAlignedWork>.points,.proofPoints,ul.checks"
    )]);
    const lists = cellLists.map(([cell, list]) => [
      cell, list?.children.length === size + Number(list?.matches(".checks")) ? list : null
    ]);
    if (!lists.some(([, list]) => list)) return;
    body.classList.add("proofPrint");
    const pointRows = Array.from({length: size}, () => add(body, "tr"));
    const tail = add(body, "tr");
    for (const [cell, list] of lists) {
      if (!list) {
        cell.rowSpan = size + 2;
        continue;
      }
      const range = document.createRange();
      range.selectNodeContents(cell);
      range.setEndBefore(list);
      const before = range.cloneContents();
      range.selectNodeContents(cell);
      range.setStartAfter(list);
      const after = range.cloneContents();
      cell.replaceChildren(before);
      for (const [index, pointRow] of pointRows.entries()) {
        const node = list.cloneNode(false);
        const point = list.children[index].cloneNode(true);
        point.style.minHeight = "";
        point.style.marginTop = "";
        node.append(point);
        add(pointRow, "td").append(node);
      }
      const last = add(tail, "td");
      if (list.children.length > size) {
        const node = list.cloneNode(false);
        node.append(list.children[size].cloneNode(true));
        last.append(node);
      }
      last.append(after);
    }
  }

  function printTable() {""",
    )
    files["src/column-print.js"] = replace_anchor(
        files["src/column-print.js"],
        b'      } else if (block.matches(".agreementGroup, footer:not(:empty)")) {',
        b'        if (block.hasAttribute("data-proof-list")) alignProof(body, row, Number(block.dataset.matchingList));\n'
        b'      } else if (block.matches(".agreementGroup, footer:not(:empty)")) {',
    )
    files["src/column-print.css"] += b"""
@media print{
 .columnPrint .proofPrint tr:not(:first-child)>td{border-top:0}
 .columnPrint .proofPrint tr:not(:last-child)>td:not([rowspan]){border-bottom:0}
 .columnPrint .proofPrint td>:is(.proposalPoints,.points,.proofPoints,.checks){margin:0;padding-left:1.25em}
}
"""
    if statements:
        _statement_print_assets(files)


def _statement_screen_assets(files):
    js = "src/matching-lists.js"
    files[js] = replace_anchor(
        files[js],
        b'const cells = row.querySelectorAll(":scope > [data-column]");',
        b"""const cells = row.querySelectorAll(":scope > div");
        const statements = new Set((row.dataset.statements || "").split(",").map(Number));""",
    )
    files[js] = replace_anchor(
        files[js],
        b".proofAlignedWork>.points>li,.proofPoints>li",
        b".proofAlignedWork>.points>li,.cellBody>.proofPoints>li",
    )
    anchor = b"""          group.length === size + Number(cells[index].dataset.column === "checks")
        ));
        for (let i = 0; i < size; i++) {
          const top = Math.max(...items.map(list => list[i].getBoundingClientRect().top));
          for (const list of items) {
            const gap = top - list[i].getBoundingClientRect().top;
            const previous = list[i - 1];"""
    files[js] = replace_anchor(
        files[js],
        anchor,
        b"""          group.length && (group[0].closest(".proposalPoints")
            ? group.length === size
            : group.length === size - (row.dataset.statements ? statements.size : 0)
                + Number(Boolean(group[0].closest(".checks"))))
        )).map(group => {
          if (group[0].closest(".proposalPoints")) return group;
          const slots = [...group];
          for (let i = 0; i < size; i++) {
            if (statements.has(i + 1)) slots.splice(i, 0, null);
          }
          return slots;
        });
        for (let i = 0; i < size + Number(Boolean(row.dataset.statements)); i++) {
          const present = items.filter(list => list[i]);
          let top = Math.max(...present.map(list => list[i].getBoundingClientRect().top));
          if (i === size) {
            top = Math.max(top, ...items.flatMap(list => list.slice(0, size)
              .filter(Boolean).map(item => item.getBoundingClientRect().bottom)));
          }
          for (const list of present) {
            const gap = top - list[i].getBoundingClientRect().top;
            const previous = list.slice(0, i).filter(Boolean).at(-1);""",
    )
    files[js] = replace_anchor(
        files[js],
        b"  document.fonts.ready.then(schedule);",
        b'  window.addEventListener("beforeprint", align);\n  document.fonts.ready.then(schedule);',
    )
    css = "src/matching-lists.css"
    files[css] = replace_anchor(
        files[css],
        b"@media print{article[data-matching-list] li",
        b"@media print{article[data-matching-list]:not([data-statements]) li",
    )


def _statement_print_assets(files):
    js = "src/column-print.js"
    files[js] = replace_anchor(
        files[js],
        b"function alignProof(body, row, size) {",
        b"""function alignProof(body, row, size, statementPositions) {
    const statements = new Set(statementPositions ? statementPositions.split(",").map(Number) : []);""",
    )
    files[js] = replace_anchor(
        files[js],
        b'cell, list?.children.length === size + Number(list?.matches(".checks")) ? list : null',
        b"""cell, list?.children.length === size - (list?.matches(".proposalPoints") ? 0 : statements.size)
        + Number(list?.matches(".checks")) ? list : null""",
    )
    files[js] = replace_anchor(
        files[js],
        b"""for (const [index, pointRow] of pointRows.entries()) {
        const node = list.cloneNode(false);
        const point = list.children[index].cloneNode(true);""",
        b"""let index = 0;
      for (const [position, pointRow] of pointRows.entries()) {
        const target = add(pointRow, "td");
        if (statements.has(position + 1) && !list.matches(".proposalPoints")) continue;
        const node = list.cloneNode(false);
        const point = list.children[index++].cloneNode(true);""",
    )
    for anchor, replacement in (
        (b'add(pointRow, "td").append(node);', b"target.append(node);"),
        (b"list.children.length > size", b"list.children.length > index"),
        (
            b"list.children[size].cloneNode(true)",
            b"list.children[index].cloneNode(true)",
        ),
        (
            b"Number(block.dataset.matchingList));",
            b"Number(block.dataset.matchingList), block.dataset.statements);",
        ),
    ):
        files[js] = replace_anchor(files[js], anchor, replacement)
