"""Render the requirements table and assemble the offline viewer."""

import hashlib
import json
import re
from html import escape, unescape
from pathlib import Path
from string import Template

from ._case import column_labels, japanese, read_object, require, say
from ._credit import credit_image
from ._excerpt_html import render_excerpts
from ._filmless import layout as filmless_layout
from ._filmless import row_memo_assets
from ._matching_lists import prepare_lists
from ._pdf_mark import has_pdf_marks
from ._table import (
    CHECKS_LABEL,
    LAST_CHECK,
    TOGETHER,
    TOGETHER_NOTE,
    capability_open,
    has_capability,
    has_checks,
    quote_line,
    render_agreements,
    render_row,
    row_keys,
    unanswered,
)
from .bare import bare
from .columns import (
    column_headers,
    column_viewer,
    configured_columns,
    default_heading,
    proof_assets,
    replace_anchor,
)
from .english import ITEM_WORDS, translate

WALKTHROUGH = "index.html"
# The former name: kept as a small page that opens the new one.
FORMER = "requirements-walkthrough.html"
FORWARD = f"""<!DOCTYPE html><meta charset="utf-8"><title>読み合わせ資料</title>
<meta http-equiv="refresh" content="1;url={WALKTHROUGH}"><script>location.replace("{WALKTHROUGH}"+location.hash)</script>
<p><a href="{WALKTHROUGH}">読み合わせ資料を開く</a></p>
"""
TEMPLATE = Path(__file__).resolve().parent / "templates"


def row_was(src, rows, version=""):
    """src/row_was.json: names of rows in earlier versions (an earlier build)."""
    path = Path(src) / "row_was.json"
    if not path.is_file():
        return {}
    known = set(row_keys(rows))
    found = {}
    for old, new in read_object(path).items():
        if isinstance(new, dict):
            require(
                all(isinstance(key, str) for key in new.values()),
                f"{path}: use row names as text in each version map",
            )
            new = {version: key for version, key in new.items() if key in known}
        elif new is not None:
            require(
                isinstance(new, str),
                f"{path}: use a row name or a version map for {old}",
            )
        if new and (isinstance(new, dict) or new in known):
            found[old] = new
    return found


def table_rows(case):
    """Yield (row, clip, first) with one clip each.

    With "order": "video" the rows follow the recording from its start, so the
    table can be read alongside the video; supplementary files come after the
    main recording and rows without a clip come last.
    """
    main = case.get("video", "")
    keys = row_keys(case["rows"])
    if case.get("order") == "stacked":
        for i, row in enumerate(case["rows"]):
            yield row, list(row.get("clips", [])), True, keys[i]
        return
    items = []
    for i, row in enumerate(case["rows"]):
        for k, clip in enumerate(row.get("clips") or [None]):
            items.append((i, k, row, clip))
    if case.get("order") == "video":
        items.sort(
            key=lambda x: (
                x[3] is None,
                x[3] is not None and x[3].get("video", main) != main,
                x[3]["start"] if x[3] else 0,
                x[0],
                x[1],
            )
        )
    seen = set()
    for i, _, row, clip in items:
        yield row, clip, i not in seen, keys[i]
        seen.add(i)


def row_now(record, was):
    """The name today of the row a record was made for (the page does the same in valid())."""
    now = was.get(record["row"], record["row"])
    return (
        now.get(record.get("version"), record["row"]) if isinstance(now, dict) else now
    )


def film_was(page, chapters):
    """The chapter tables of the earlier films, oldest first: a note belongs to a scene, not to a
    second of the file. Taken over from the page that is being replaced."""
    if not page.is_file():
        return []
    old = page.read_text(encoding="utf-8")
    kept = re.search(
        r'<script type="application/json" id="filmWas">(.*?)</script>', old, re.DOTALL
    )
    was = json.loads(kept[1].replace("<\\/", "</")) if kept else []
    table = re.search(r'data-chapters="([^"]*)"', old)
    former = json.loads(unescape(table[1])) if table else []
    if former and former != chapters and former not in was:
        was.append(former)
    return was


def film_parts(page, case):
    """Films that were separate and are chapters of the main film now: {file: chapter title}.
    Notes written on such a film move with it. Kept from the page that is being replaced."""
    old = page.read_text(encoding="utf-8") if page.is_file() else ""
    kept = re.search(
        r'<script type="application/json" id="filmParts">(.*?)</script>', old, re.DOTALL
    )
    parts = json.loads(kept[1].replace("<\\/", "</")) if kept else {}
    new = case.get("film_parts") or {}
    titles = {c.get("title") for c in case.get("chapters", [])}
    require(
        isinstance(new, dict) and all(t in titles for t in new.values()),
        "film_parts: {file: title of a chapter}",
    )
    return {**parts, **new}


BUTTON_WORDS = (
    (
        "相手のファイルにあるチェックと変更を、この画面に加えます",
        "Add the ticks and changes from the other side's file",
    ),
    (
        "この画面で付けたチェックと変更を、1 つのファイルにします",
        "Put your ticks and changes in one file",
    ),
    ("インポート", "Import"),
    ("エクスポート", "Export"),
)


def buttons(lang, text):
    if lang != "ja":
        for ja, en in BUTTON_WORDS:
            text = text.replace(ja, en)
    return text


# Download names stay in English even when the viewer displays Japanese.
MEMO_FILENAMES = (
    (
        r'const base = mainSource.replace(/\.mp4$/i,"");',
        'const filenameStem = text => text.replace(/[^A-Za-z0-9._-]+/g, "-")'
        '.replace(/^[._-]+|[._-]+$/g, "") || "specsheet";\n  '
        r'const base = filenameStem(mainSource.replace(/\.mp4$/i,""));',
    ),
    ('base+"-会議メモ-"+records.size+".txt"', 'base+"-notes-"+records.size+".txt"'),
    ('base+"-会議メモ-共有用.json"', 'base+"-notes-shared.json"'),
    (
        r'''(document.title+"_確認事項_"+t).replace(/[\\/:*?"<>|\s]+/g,"-")+".md"''',
        'filenameStem(document.title)+"-checks-"+t+".md"',
    ),
)


def page_file(name, lang):
    """Load the template, applying common download names before translating its text."""
    text = (TEMPLATE / name).read_text(encoding="utf-8")
    if name == "memo.js":
        # These fragments share one closure and one translation pass.
        draft = (TEMPLATE / "memo-drafts.js").read_text(encoding="utf-8")
        text = replace_anchor(text, "  const rowPrefix", draft + "  const rowPrefix")
        for part in ("memo-delivery.js", "memo-exchange.js", "memo-checks.js"):
            text += (TEMPLATE / part).read_text(encoding="utf-8")
        for old, new in MEMO_FILENAMES:
            require(
                text.count(old) == 1, f"{name}: download template not found: {old!r}"
            )
            text = text.replace(old, new)
    if lang != "ja":
        text = translate(name, text)
    if name == "memo.js":
        text = "\n".join((page_file("memo-editor.js", lang), page_file("memo-threads.js", lang), text))
    return text


def outputs(
    case,
    rates,
    saved=(),
    was=None,
    client=False,
    src=None,
    check_ending="",
    *,
    excerpts=None,
    warn_lists=False,
    result_names=None,
):
    video = case.get("video", "")
    columns = configured_columns(case, Path(src) if src is not None else None)
    filmless = not video
    if filmless and columns:
        columns = [column for column in columns if column["key"] != "video"]
    case, matching = prepare_lists(case, columns, warn=warn_lists)
    if matching:
        matching = {
            key: matching[i]
            for i, key in enumerate(row_keys(case["rows"]))
            if i in matching
        }
    keys = {column["key"] for column in columns or ()}
    documents = case.get("documents")
    shared = (
        {
            name
            for name, options in documents.items()
            if isinstance(options, dict) and options.get("share") is True
        }
        if isinstance(documents, dict)
        else set()
    )
    excerpts = excerpts or {}
    excerpt_labels = column_labels(case) | {
        column["key"]: column["label"] for column in columns or ()
    }
    extra = "checks" in keys if columns else has_checks(case)
    lang = "ja" if japanese(case) else "en"
    label = say(lang, CHECKS_LABEL, "Checks")
    item_words = dict(ITEM_WORDS) if lang == "en" else {}
    if check_ending:
        space = " " if lang == "en" and check_ending[0].isalnum() else ""
        item_words[LAST_CHECK] = (
            say(lang, "仕様への適合", "Specification compliance") + space + check_ending
        )
        item_words[TOGETHER] = (
            say(lang, "双方の閲覧", "Joint review") + space + check_ending
        )
    able = "capability" in keys if columns else has_capability(case)
    able_label = escape(
        case.get("capability_label")
        or say(lang, "履行能力説明", "Supporting information")
    )
    work_fold = 3 if able else 2
    standalone = case.get("agreed", [])
    agreements = bool(standalone or any(row.get("agreed") for row in case["rows"]))
    proof = any(row.get("proof") or row.get("proof_files") for row in case["rows"])
    toggle = say(lang, "協議で決まった事だけ", "Agreed items only")
    assets = [
        "viewer.css",
        "viewer.js",
        "chapter-tooltip.js",
        "memo.js",
        "task-signs.js",
        "marks.js",
    ]
    if agreements or proof:
        assets.append("agreed.css")
    html = Template(page_file(WALKTHROUGH, lang)).substitute(
        agreement_css=(
            '\n<link rel="stylesheet" href="src/agreed.css">'
            if agreements or proof
            else ""
        ),
        agreement_toggle=(
            f'\n<label class="agreementToggle"><input type="checkbox" id="agreedOnly"> {toggle}</label>'
            if agreements
            else ""
        ),
        agreement_title=(
            f'\n<h2 class="agreementPrintTitle">{toggle}</h2>' if agreements else ""
        ),
        standalone_agreements=(
            "\n" + render_agreements(standalone, video, lang, result_names=result_names)
            if standalone
            else ""
        ),
        # Without "checks" the page is unchanged; the video keeps fold key 3.
        extra_head=(
            f'\n<div class="todo"><button data-fold="{work_fold + 1}" data-side="left">‹</button>{label}<button data-fold="{work_fold + 1}" data-side="right">›</button></div>'
            if extra
            else ""
        ),
        # One pair for the whole page, at the top.
        exchange=buttons(
            lang,
            '\n<button id="pasteChecks" title="インポート: 相手のファイルにあるチェックと変更を、この画面に加えます" aria-label="インポート">'
            '<svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M8 11l4 4 4-4M4 14v6h16v-6"/></svg></button>'
            '\n<button id="shareChecks" title="エクスポート: この画面で付けたチェックと変更を、1 つのファイルにします" aria-label="エクスポート">'
            '<svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V4M8 8l4-4 4 4M4 14v6h16v-6"/></svg></button>'
            if extra
            else "",
        ),
        # The browser tab: a short name the reader recognises.
        tab=escape(case.get("tab") or case["project"]),
        spec_label=escape(column_labels(case)["spec"]),
        proposal_label=escape(column_labels(case)["proposal"]),
        work_label=default_heading("implementation", lang),
        extra_nav=f"<button>{label}</button>" if extra else "",
        video_fold=work_fold + (2 if extra else 1),
        work_fold=work_fold,
        capability_nav=f"<button>{able_label}</button>" if able else "",
        capability_head=(
            f'\n<div class="cap" data-open="{"1" if capability_open(case) else ""}"><button data-fold="2" data-side="left">‹</button>{able_label}<button data-fold="2" data-side="right">›</button></div>'
            if able
            else ""
        ),
        **{
            k: escape(case[k]) for k in ("client", "vendor", "project", "title", "date")
        },
        video_source=f' src="src/{escape(video)}"' if video else "",
        rates=escape(json.dumps(rates)),
        # Playback speed the video starts at.
        default_rate=escape(str(case.get("default_rate", 1))),
        chapters=escape(json.dumps(case.get("chapters", []), ensure_ascii=False)),
        rows="\n".join(
            render_row(
                r,
                video,
                c,
                f,
                k,
                case.get("show_status", False),
                extra,
                case.get("every_row", False),
                unanswered(r, case),
                able,
                lang,
                case.get("draft", False),
                item_words,
                columns,
                matching.get(k),
                excerpts.get(k, ()) if f else (),
                shared=shared,
                documents=case.get("documents"),
                result_names=result_names,
            )
            + (
                render_excerpts(
                    excerpts.get(k, ()),
                    lang,
                    excerpt_labels,
                )
                if not columns and f and excerpts
                else ""
            )
            + (
                "\n"
                + render_agreements(
                    r["agreed"], video, lang, r["ref"], result_names=result_names
                )
                if f and r.get("agreed")
                else ""
            )
            for r, c, f, k in table_rows(case)
        ),
        notes="".join(f"<p>{escape(n)}</p>" for n in case.get("notes", [])),
        notes_mail=escape(case.get("notes_mail", "")),
        notes_subject=escape(case.get("notes_subject", "")),
        credit_icon=credit_image(case),
        version=escape(case.get("version", "")),
        # Inside a script element only "</" could end it early.
        saved=json.dumps(saved, ensure_ascii=False).replace("</", "<\\/"),
        row_was=json.dumps(was or {}, ensure_ascii=False).replace("</", "<\\/"),
    )
    if result_names:
        index = f'<script type="application/json" id="resultLinkFiles">{json.dumps(result_names)}</script>'
        html = html.replace("</head>", index + "</head>", 1)
    if columns:
        html = column_headers(html, columns, lang, case)
        assets.extend(("column-print.css", "column-print.js"))
        html = html.replace(
            "</head>", '<link rel="stylesheet" href="src/column-print.css"></head>', 1
        )
        html = html.replace(
            "</body>", '<script src="src/column-print.js"></script></body>', 1
        )
    if excerpts:
        assets.extend(("excerpts.css", "excerpts.js"))
        html = html.replace(
            "</head>", '<link rel="stylesheet" href="src/excerpts.css"></head>', 1
        )
        html = html.replace(
            "</body>", '<script src="src/excerpts.js"></script></body>', 1
        )
    if has_pdf_marks(excerpts):
        assets.extend(("paper.css", "paper.js"))
        html = html.replace(
            "</head>", '<link rel="stylesheet" href="src/paper.css"></head>', 1
        )
        html = html.replace("</body>", '<script src="src/paper.js"></script></body>', 1)
    if matching:
        assets.extend(("matching-lists.css", "matching-lists.js"))
        html = html.replace(
            "</head>", '<link rel="stylesheet" href="src/matching-lists.css"></head>', 1
        )
        html = html.replace(
            "</body>", '<script src="src/matching-lists.js"></script></body>', 1
        )
    was_film = (
        film_was(Path(src).parent / WALKTHROUGH, case.get("chapters", []))
        if src is not None
        else []
    )
    parts = (
        film_parts(Path(src).parent / WALKTHROUGH, case)
        if src is not None
        else case.get("film_parts") or {}
    )
    for name, value in (("filmParts", parts), ("filmWas", was_film)):
        if value:
            data = json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
            require(html.count("</body>") == 1, "body end not found in template")
            first = '<script src="src/viewer.js'
            require(html.count(first) == 1, "viewer.js not found in template")
            html = html.replace(
                first,
                f'<script type="application/json" id="{name}">{data}</script>{first}',
            )
    if src is not None:
        require(html.count("</header>") == 1, "header not found in template")
        html = html.replace("</header>", "</header>\n" + quote_line(case, src), 1)
    if case.get(
        "every_row"
    ):  # once, above the first mark; an attribute, so that the search does not find it
        key = ' data-column="checks"' if columns else ""
        cell = (
            f'<div{key} class="todo"><div class="cellHead"></div><div class="cellBody">'
        )
        note = say(
            lang,
            TOGETHER_NOTE,
            "This mark records that both looked together. Acceptance is done separately.",
        )
        html = html.replace(
            cell, f'{cell}<p class="togetherNote" data-words="{note}"></p>', 1
        )
    # A case may keep only 記録 and メールで送る among the note tools.
    if case.get("notes_scope"):
        require(
            isinstance(case["notes_scope"], str)
            and html.count('<section id="notebook"') == 1,
            "notes_scope",
        )
        html = html.replace(
            '<section id="notebook"',
            f'<section id="notebook" data-scope="{escape(case["notes_scope"])}"',
            1,
        )
    if case.get("note_tools") == "minimal":
        require(html.count("<body>") == 1, "body tag not found in template")
        html = html.replace("<body>", '<body class="minimal-notes">', 1)
    if item_words:  # display labels for stable checklist IDs
        section = '<script type="application/json" id="savedRecords">'
        require(html.count(section) == 1, "saved records not found in template")
        words = json.dumps(item_words, ensure_ascii=False)
        html = html.replace(
            section,
            f'<script type="application/json" id="itemWords">{words}</script>\n{section}',
        )
    files = {"src/" + n: page_file(n, lang).encode() for n in assets}
    if not video:
        html = replace_anchor(
            html, re.compile(r'<button id="follow"[^<]*</button>\n'), ""
        )
        html = html.replace(
            "</head>",
            "<style>aside,#split,#memo{display:none!important}</style></head>",
            1,
        )
        files["src/viewer.js"] = files["src/viewer.js"].replace(
            b'video.getAttribute("src").slice(4)',
            b'(video.getAttribute("src") || "").slice(4)',
        )
    if agreements:
        files["src/viewer.js"] = files["src/viewer.js"].replace(
            b'"article a"', b'"article a, .agreement a"'
        )
    if columns:
        files["src/viewer.js"] = column_viewer(
            files["src/viewer.js"],
            (TEMPLATE / "column-folds.js").read_bytes(),
            agreements=agreements,
        )
    statements = any(row.get("statements") for row in case["rows"])
    if "proof" in keys or statements:
        proof_assets(
            files, matching, proof_column="proof" in keys, statements=statements
        )
    if not columns and (
        'class="sourcePdf"' in html
        or 'class="proofFile"' in html
        or (shared and 'class="proofSources"' in html)
    ):
        files["src/viewer.js"] = files["src/viewer.js"].replace(
            b"article a", b"article a[data-time]"
        )
    if filmless:
        html = filmless_layout(html, files, TEMPLATE)
    html = row_memo_assets(html, files, TEMPLATE)
    if client:  # a client's copy carries no comments
        files = {name: bare(name, data) for name, data in files.items()}
    # Over http a browser may keep an old script beside the new page: the address changes
    # with the content. Not for the film, whose name is part of the store of ticks and memos.
    html = re.sub(
        r'(?<=")(src/[\w.-]+\.(?:js|css))(?=")',
        lambda m: (
            m[1]
            + (
                "?v=" + hashlib.sha256(files[m[1]]).hexdigest()[:8]
                if m[1] in files
                else ""
            )
        ),
        html,
    )
    files[WALKTHROUGH] = html.encode()
    forward = (
        FORWARD
        if lang == "ja"
        else (
            FORWARD.replace("読み合わせ資料を開く", "Open the reading sheet").replace(
                "読み合わせ資料", "Reading sheet"
            )
        )
    )
    files[FORMER] = forward.encode()
    return files
