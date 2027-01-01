"""The opt-in column layout for an offline sheet."""

import re
from html import escape

from ..storage import PROJECT_DIR, english_name
from . import project
from ._case import require, say

KEYS = ("spec", "proposal", "capability", "implementation", "checks", "video")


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
