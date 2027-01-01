"""The opt-in column layout for an offline sheet."""

import re
from html import escape

from ..storage import PROJECT_DIR, english_name
from . import project
from ._case import require, say

KEYS = ("spec", "proposal", "capability", "implementation", "proof", "checks", "video")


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
    keys = set()
    for index, column in enumerate(columns):
        item = f"{where}[{index}]"
        require(
            isinstance(column, dict), f"{item}: use an object with key, label and print"
        )
        key = column.get("key")
        require(key in KEYS, f"{item}: unknown column key {key!r}")
        require(key not in keys, f"{item}: duplicate column key {key!r}")
        require(
            key != "video" or index == len(columns) - 1, f"{item}: video must be last"
        )
        label = column.get("label")
        require(
            isinstance(label, str) and label.strip(),
            f"{item}: label must be nonempty text",
        )
        require(
            type(column.get("print")) is bool, f"{item}: print must be true or false"
        )
        keys.add(key)
    require("spec" in keys, f"{where}: spec is required")
    return columns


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


def column_headers(html, columns, lang, open_capability):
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
        if key == "capability":
            attributes += f' class="cap" data-open="{"1" if open_capability else ""}"'
        if key == "checks":
            attributes += ' class="todo"'
        heads.append(
            f"<div {attributes}>{fold(index, 'left', label, lang)}{escape(label)}</div>"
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
    action = say(lang, f"{label}を畳む", f"Fold {label}")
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
        (b"function glide(i, change)", b"function glide(i, change, after)"),
        (b"function layout() {", b"function layout() {\n  rememberFolds();"),
        (restore, restore + b"\nrestoreFolds();"),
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


def proof_assets(files, matching):
    """Adapt the existing viewer and print layout only for the proof column."""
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
