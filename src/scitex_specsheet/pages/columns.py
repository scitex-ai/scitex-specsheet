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


def capability_file(row, src):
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
    return name


def column_headers(html, columns, lang, open_capability):
    """Replace the default headings after substituting the legacy template."""
    text_columns = [column for column in columns if column["key"] != "video"]
    nav = "".join(
        f"<button>{escape(column['label'])}</button>" for column in text_columns
    )
    html = re.sub(
        r"(<nav\b[^>]*>).*?(</nav>)", lambda m: m[1] + nav + m[2], html, count=1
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
    start = html.index('<div class="columns">') + len('<div class="columns">')
    end = html.index("</div></div>\n", start)
    html = html[:start] + "".join(heads) + html[end:]
    if columns[-1]["key"] == "video":
        label = columns[-1]["label"]
        video = escape(label) + fold(len(text_columns), "right", label, lang)
        attributes = print_attributes(columns[-1])
        html = re.sub(
            r'<div class="videoHead">.*?</div>',
            lambda _: f'<div class="videoHead" {attributes}>{video}</div>',
            html,
            count=1,
        )
    else:
        html = html.replace(
            "</head>",
            "<style>aside,#split,#memo{display:none!important}</style></head>",
            1,
        )
    names = escape(" / ".join(column["label"] for column in text_columns))
    return re.sub(
        r'(?<=class="sheet" tabindex="0" aria-label=")[^"]*',
        lambda _: names,
        html,
        count=1,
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


def column_viewer(script, folds):
    """Adapt the shared viewer only for configured columns."""
    start = script.index(b"const labels = ")
    end = script.index(b"const VIDEO = ", start)
    script = (
        script[:start]
        + (
            b'const labels = [...document.querySelectorAll("nav button")].map(b => b.textContent)\n'
            b'  .concat(document.querySelector(".videoHead").childNodes[0].textContent);\n'
        )
        + script[end:]
    )
    start = script.index(b"const kinds = ")
    end = script.index(b"\n", script.index(b"const weights = ", start))
    script = (
        script[:start]
        + (
            b'const kinds = [...document.querySelectorAll(".columns>[data-column]")]\n'
            b'  .map(cell => cell.dataset.column === "implementation" ? "work" : cell.dataset.column);\n'
            b"const weights = kinds.map(() => 1);"
        )
        + script[end:]
    )
    script = script.replace(b"const weights = ", folds + b"\nconst weights = ", 1)
    script = script.replace(
        b"function layout() {", b"function layout() {\n  rememberFolds();", 1
    )
    at = script.index(b"\n", script.index(b"if (able && !able.dataset.open)"))
    script = script[:at] + b"\nrestoreFolds();" + script[at:]
    script = script.replace(
        b"function glide(i, change)", b"function glide(i, change, after)"
    )
    script = script.replace(b"change(); return;", b"change(); after(); return;", 1)
    script = script.replace(
        b"    layout();\n    hold();", b"    layout();\n    hold();\n    after();", 1
    )
    script = script.replace(
        b"button.onclick = () => glide(i, () => { folded.delete(i); layout(); });",
        b"button.onclick = e => glide(i, () => { folded.delete(i); layout(); }, "
        b"() => { if (e.detail === 0) focusFold(i, false); });",
    ).replace(
        b"button.onclick = () => glide(i, () => { folded.set(i, side); layout(); });",
        b"button.onclick = e => glide(i, () => { folded.set(i, side); layout(); }, "
        b"() => { if (e.detail === 0) focusFold(i, true); });",
    )
    return script.replace(b"article a", b"article a[data-time]").replace(
        b".agreement a", b".agreement a[data-time]"
    )
