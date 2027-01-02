"""Render requirement rows, checks, and the quotation summary."""

import hashlib
import re
from html import escape

from ..source import BULLETS
from ._case import AGREEMENT_KINDS, PICTURE, TASK, proof_parts, say
from ._excerpt_html import render_excerpts, source_label
from ._pdf_mark import mark_buttons
from .english import ITEM_WORDS
from .proofs import is_text_file, render_sources, text_file_link
from .quotes import quote_report
from .result_links import bold_html, link_html


def render_link(clip, main):
    t = clip["start"]
    hours, rest = divmod(int(t), 3600)
    stamp = (f"{hours}:" if hours else "") + f"{rest // 60:02}:{rest % 60:02}"
    name = clip.get("video", main)
    key = clip["id"]
    return (
        f'<a href="#chapter-{key}" data-id="{key}" data-time="{t}" data-video="{name}">'
        f"<time>▶ {stamp}</time>{escape(clip['title'])}</a>"
        # A still of the clip, shown only on paper, so a printout carries the
        # video as a storyboard.
        + (
            f'<img class="thumb" alt="" src="{escape(clip["thumb"])}">'
            if clip.get("thumb")
            else ""
        )
    )


CHECKS_LABEL = "確認事項"
# Both sides tick a row from top to bottom; this one always comes last.
LAST_CHECK = "仕様を満たすと確認した"
# "every_row": true gives every row without items one box of its own.
TOGETHER = "一緒に確認した"
TOGETHER_NOTE = "この印は、いっしょに見た記録です。検収は、別に行います。"


def has_checks(case):
    """The fourth column appears only when the rows carry "checks"."""
    return case.get("every_row", False) or any("checks" in row for row in case["rows"])


def render_checks(row, key, every=False, lang="en", words=None):
    """The checklist of one row. A tick is recorded under the item's own text: when
    the text changes it has to be ticked again, and moving an item keeps its tick."""
    alone = "" if row.get("clips") else " data-alone"  # had no clip: memo.js carry()
    # Records keep the Japanese words of the two added items; only what is shown differs.
    if words is None:
        words = ITEM_WORDS if lang == "en" else {}
    together = escape(words.get(TOGETHER, TOGETHER))
    if not row.get("checks") and every:
        return (
            f'<ul class="checks" data-every data-row="{escape(key)}"{alone}><li><label><input type="checkbox" data-row="{escape(key)}" '
            f'data-item="{TOGETHER}"><span>{together}</span></label><small class="by"></small></li></ul>'
        )
    if not row.get("checks"):  # readers can still add items there
        empty = "" if row.get("statements") else '<p class="none">—</p>'
        return f'{empty}<ul class="checks" data-row="{escape(key)}"{alone}></ul>'
    return (
        f'<ul class="checks" data-row="{escape(key)}"{alone}>'
        + "".join(
            f'<li><label><input type="checkbox" data-row="{escape(key)}" data-item="{escape(item)}"><span>{escape(words.get(item, item))}</span></label>'
            '<small class="by"></small></li>'
            for item in [*row["checks"], LAST_CHECK]
        )
        + "</ul>"
    )


POINT = re.compile(r"([ \t\u3000]*)(?:・\s*|[-*] +)(.*)")


# The state as a badge, and the day of a point when the mouse is over it.
STATE = re.compile(r"\*\*状態：([^*\n]+)\*\*")
DAY = re.compile(r"(.*\S)[ \u3000]*（(\d{4}-\d\d-\d\d)）[ \t]*")
GOOD, NONE = ("実装した", "対応した"), ("まだ実装していない", "まだ対応していない")


def render_state(name):
    kind = "good" if name in GOOD else "none" if name in NONE else "part"
    return f'<p><b class="state {kind}">{name}</b></p>'


def render_marks(text, lang="en", *, task_lists=True, result_names=None):
    """Our own text (実装) with its structure: easy to look over.

    Markdown: ``- `` (or ``・``) starts a point, an indented one a point below it,
    ``## `` a small heading, ``**…**`` bold, ``**状態：…**`` alone on its line a badge; a point
    that ends in ``（2030-01-01）`` shows that day under the mouse. Everything is escaped first, so only
    these marks become HTML. Lines without marks stay a paragraph as before.
    A point can start with [x] or [ ] for a static task sign.
    仕様 and 提案 quote documents and never come here. The capability quote
    uses this layout with task signs disabled. marks() in memo.js also
    renders implementation text edited on the page.
    """
    lines = [
        line
        if PICTURE.fullmatch(line) or STATE.fullmatch(line)
        else (
            link_html(line, result_names, format_text=bold_html)
            if task_lists
            else bold_html(line)
        )
        for line in escape(text).replace("\r\n", "\n").split("\n")
    ]
    if not any(
        POINT.fullmatch(line)
        or line.startswith("## ")
        or PICTURE.fullmatch(line)
        or STATE.fullmatch(line)
        for line in lines
    ):
        text = "\n".join(lines)
        return f"<p>{text}</p>"
    blocks, plain, points = [], [], []

    def item(text):
        day = DAY.fullmatch(text)
        title = f' title="{day[2]}"' if day else ""
        text = day[1] if day else text
        task = TASK.fullmatch(text) if task_lists else None
        if task:
            done = task[1].lower() == "x"
            label = (
                say(lang, "完了", "Done")
                if done
                else say(lang, "まだ完了していない", "Not yet done")
            )
            state = " taskDone" if done else ""
            return (
                f'<li class="taskPoint"{title}><span class="taskSign{state}" '
                f'role="img" aria-label="{label}"></span>{task[2]}'
            )
        return f"<li{title}>{text}"

    def close():
        """End the paragraph or the list that is open."""
        if "".join(plain).strip():
            blocks.append("<p>" + "\n".join(plain).strip() + "</p>")
        if points:
            days = [
                found[2]
                for own, below in points
                for t in (own, *below)
                if (found := DAY.fullmatch(t))
            ]
            if days and blocks and blocks[-1].startswith("<h4>"):
                blocks[-1] = blocks[-1].replace("<h4>", f'<h4 title="{max(days)}">', 1)
            blocks.append(
                '<ul class="points">'
                + "".join(
                    item(own)
                    + (
                        "<ul>" + "".join(item(b) + "</li>" for b in below) + "</ul>"
                        if below
                        else ""
                    )
                    + "</li>"
                    for own, below in points
                )
                + "</ul>"
            )
        plain.clear()
        points.clear()

    for line in lines:
        point = POINT.fullmatch(line)
        if point and point[1] and points:
            points[-1][1].append(point[2])
        elif point:
            if plain:
                close()
            points.append((point[2], []))
        elif line.startswith("## "):
            close()
            blocks.append(f"<h4>{line[3:].strip()}</h4>")
        elif state := STATE.fullmatch(line):
            close()
            blocks.append(render_state(state[1]))
        elif picture := PICTURE.fullmatch(line):
            close()
            blocks.append(picture_html(picture[2], picture[1], lang))
        else:
            if points:
                close()
            plain.append(line)
    close()
    return "".join(blocks)


def picture_html(name, caption, lang):
    return (
        f'<figure class="pic"><button type="button" title="{say(lang, "大きく表示", "Enlarge")}"><img src="src/{name}" alt="{caption}"></button>'
        f"<figcaption>{caption}</figcaption></figure>"
    )


UNANSWERED = "未対応：当社の書類に、答えの文がありません"
UNANSWERED_EN = "Open: our documents do not answer this"


def unanswered(row, case):
    """A clause that asks something of us and that our papers do not answer."""
    answered = row.get("proposal") or row.get("capability")
    return (
        "proposal_text" in case
        and not answered
        and row["implementation"].strip() != "—"
    )


def quote_line(case, src):
    """A red line above the table: a missing part of the specification, or unanswered clauses.

    Nothing stands there when all is well. The build reports the check instead.
    """
    lang = case.get("lang")
    whole, words = (
        quote_report(case, src)
        if case.get("spec_text")
        else (
            False,
            say(
                lang,
                "仕様書の原本を、登録していません。",
                "The original specification is not registered.",
            ),
        )
    )
    parts = [] if whole else [words]
    open_rows = sum(unanswered(row, case) for row in case["rows"])
    if open_rows:
        parts.append(
            say(
                lang,
                f"当社の書類に答えのない項目：{open_rows} 件（「未対応」の行）。",
                f"Items our documents do not answer: {open_rows} (rows marked Open).",
            )
        )
    text = say(lang, "", " ").join(parts)
    return f'<p id="quoted" class=short>{escape(text)}</p>' if text else ""


def has_capability(case):
    """The column 履行能力説明 is there only when a row has its text."""
    return any(str(row.get("capability") or "").strip() for row in case["rows"])


def capability_open(case):
    """Folded, unless it is all we say in some row (no proposal there); case.json "capability_open" decides."""
    if "capability_open" in case:
        return bool(case["capability_open"])
    return any(
        row.get("capability") and not row.get("proposal") for row in case["rows"]
    )


def render_capability(row, first, lang="en", linked=False):
    if not row.get("capability"):
        words = "<p>—</p>"
    elif first:
        words = render_marks(row["capability"], lang=lang, task_lists=False)
    else:
        words = f'<p class="same">{say(lang, "（" + escape(row["ref"]) + " と同じ）", "(same as " + escape(row["ref"]) + ")")}</p>'
    source = escape(row.get("capability_source") or "")
    if linked and (link := row.get("capability_link")):
        name, page = escape(link["file"]), link["page"]
        label = source or say(lang, f"{name} {page}ページ", f"{name}, page {page}")
        source = f'<a href="src/{name}#page={page}">{label}</a>'
    return f'\n<div><div class="cellHead"><small>{source}</small></div><div class="cellBody">{words}</div></div>'


def render_links(clips, main):
    if not clips:
        return ""
    return (
        '<ul class="links">'
        + "".join(f"<li>{render_link(clip, main)}</li>" for clip in clips)
        + "</ul>"
    )


def render_proof(entry, main, lang, files="", *, heading=True, result_names=None):
    text, clips = proof_parts(entry)
    if not (text.strip() or clips or files):
        return ""
    label = f"<h4>{say(lang, '証拠', 'Proof')}</h4>" if heading else ""
    return (
        f'<section class="proof">{label}'
        f"{render_marks(text, lang=lang, result_names=result_names)}{render_links(clips, main)}{files}</section>"
    )


def row_proof(row, main, lang, shared, in_column, documents, result_names=None):
    proof = row.get("proof")
    if isinstance(proof, list):
        items = []
        for item in proof:
            data = item if isinstance(item, dict) else {"text": item}
            lines = escape(data.get("text", "")).replace("\r\n", "\n").split("\n")
            text = "<br>".join(
                picture_html(picture[2], picture[1], lang)
                if (picture := PICTURE.fullmatch(line))
                else link_html(line, result_names)
                for line in lines
            )
            items.append(
                f"<li>{text}{render_sources(data, lang, shared, documents)}</li>"
            )
        contents = f'<ul class="proofPoints">{"".join(items)}</ul>' if items else ""
    else:
        files = (
            render_sources(proof, lang, shared, documents)
            if isinstance(proof, dict)
            else ""
        )
        contents = render_proof(
            row, main, lang, files, heading=not in_column, result_names=result_names
        )
    attachments = "".join(
        "<p>" + text_file_link(file["file"]) + "</p>"
        if is_text_file(file["file"])
        else picture_html(file["file"], escape(file.get("caption", file["file"])), lang)
        for file in row.get("proof_files", [])
    )
    contents += attachments
    if contents and not in_column and (isinstance(proof, list) or not proof):
        contents = f'<section class="proof"><h4>{say(lang, "証拠", "Proof")}</h4>{contents}</section>'
    return contents


def render_agreements(entries, main, lang, ref="", *, result_names=None):
    if not entries:
        return ""
    title = (
        ""
        if ref
        else f"<h2>{say(lang, '関連する仕様項目のない追加', 'Standalone additions')}</h2>"
    )
    sections = []
    for entry in entries:
        decided = entry["state"] == "decided"
        label = (
            say(lang, "協議で決定", "Agreed in talks")
            if decided
            else say(lang, "提案中", "Proposed")
        )
        kind = say(lang, *AGREEMENT_KINDS[entry["kind"]])
        details = " · ".join(
            escape(part)
            for part in (ref, entry.get("date"), entry.get("where"))
            if part
        )
        explanation = render_marks(
            entry.get("implementation", ""), lang=lang, result_names=result_names
        )
        clips = render_links(entry.get("clips", []), main)
        proof = render_proof(entry, main, lang, result_names=result_names)
        sections.append(
            f'<section class="agreement {entry["state"]}">'
            f'<div class="agreementBody"><div class="agreementMeta"><strong>{label}</strong> '
            f"<span>{kind}</span> <small>{details}</small></div>"
            f"<p>{escape(entry['text'])}</p>{explanation}{clips}{proof}</div></section>"
        )
    return f'<div class="agreementGroup">{title}{"".join(sections)}</div>'


def render_row(
    row,
    main,
    clip=None,
    first=True,
    key="",
    show_status=False,
    checks=False,
    every=False,
    open_row=False,
    capability=False,
    lang="en",
    draft=False,
    item_words=None,
    columns=None,
    matching=None,
    excerpts=(),
    shared=(),
    documents=None,
    result_names=None,
):
    """One table row with at most one play button.

    A requirement shown by several clips gets one row per clip. Its proposal and
    implementation text appear in full on its first row only; later rows repeat
    the requirement number so each row still reads on its own.
    """
    r = {k: escape(v) for k, v in row.items() if isinstance(v, str)}
    # A line break kept from the specification is shown as a line break: as
    # HTML whitespace it would read as an added space.
    for quoted in ("spec", "proposal"):  # both columns quote documents verbatim
        r[quoted] = (
            r[quoted].translate(BULLETS).replace("\r\n", "\n").replace("\n", "<br>")
        )
    # A list of clips gives one row per requirement with its play buttons
    # stacked one per line inside the cell.
    if isinstance(clip, list):
        link = render_links(clip, main)
    else:
        link = render_link(clip, main) if clip else ""
    # The status field is our internal working marker. It is shown only when a
    # case opts in.
    status = f"<em>{r['status']}</em>" if show_status else ""
    same = f'<p class="same">{say(lang, "（" + r["ref"] + " と同じ）", "(same as " + r["ref"] + ")")}</p>'
    # What both sides check together, as a fourth column.
    rest = ""
    if checks:
        cell = render_checks(row, key, every, lang, item_words) if first else same
        rest = f'<div class="todo"><div class="cellHead"></div><div class="cellBody">{cell}</div></div>'
    able = (
        render_capability(row, first, lang, linked=columns is not None).lstrip("\n")
        if capability
        else ""
    )
    # Every cell has a head (source, number) and a body, so that the text of all
    # columns starts at one height, also where the head is empty.
    spec_excerpts = render_excerpts(excerpts, lang, column="spec") if columns else ""
    spec_marks = mark_buttons(excerpts, lang, "spec")
    spec_source = source_label(r["source"], excerpts, shared, "spec")
    ref = f"<strong>{r['ref']}</strong>"
    if "item" in row:
        item = row["item"]
        ref += f" <sup>{say(lang, f'{item} つ目', f'item {item}')}</sup>"
    spec = (
        f'<div><div class="cellHead"><small>{spec_source}</small>{ref}{spec_marks}</div>'
        f'<div class="cellBody"><p>{r["spec"]}</p>{spec_excerpts}</div></div>'
    )
    # The explanation comes first and the play buttons after it.
    # It can be edited on the page, so its source text goes along.
    own = render_marks(row["implementation"], lang=lang, result_names=result_names)
    if draft and not row["implementation"].strip():
        own = f"<p>{say(lang, '未回答', 'Unanswered')}</p>"
    if checks:
        source = escape(row["implementation"].replace("\r\n", "\n"))
        own = f'<div class="own" data-row="{escape(key)}" data-text="{source}">{own}</div>'
    proof_column = any(column["key"] == "proof" for column in columns or ())
    proof_aligned = bool(
        matching
        and proof_column
        and isinstance(row.get("proof"), list)
        and len(row["proof"]) == len(matching)
    )
    statements = set(row.get("statements", []))
    if (proof_aligned or statements) and not checks:
        own = f'<div class="proofAlignedWork">{own}</div>'
    proof = (
        row_proof(row, main, lang, shared, proof_column, documents, result_names)
        if first
        else ""
    )
    if first:
        proposal = r["proposal"] or (
            f"<b>{say(lang, UNANSWERED, UNANSWERED_EN)}</b>" if open_row else "—"
        )
        if matching:
            items = "".join(
                f"<li{' data-statement' if number in statements else ''}>{escape(item)}</li>"
                for number, item in enumerate(matching, 1)
            )
            proposal = f'<ul class="proposalPoints">{items}</ul>'
        else:
            proposal = f"<p>{proposal}</p>"
        implementation = own + status + link + ("" if proof_column else proof)
        attributes = f'data-group="{r["group"]}" data-row="{escape(key)}"'
        if matching:
            attributes += f' data-matching-list="{len(matching)}"'
        if proof_aligned or statements:
            attributes += " data-proof-list"
        if statements:
            attributes += f' data-statements="{",".join(map(str, sorted(statements)))}"'
    else:
        proposal = same
        implementation = link + status
        attributes = f'data-group="{r["group"]}" data-row="{escape(key)}" class="again"'
    proposal_excerpts = (
        render_excerpts(excerpts, lang, column="proposal") if columns else ""
    )
    proposal_marks = mark_buttons(excerpts, lang, "proposal")
    proposal_source = source_label(r["proposal_source"], excerpts, shared, "proposal")
    proposal = (
        f'<div><div class="cellHead"><small>{proposal_source}</small>{proposal_marks}</div>'
        f'<div class="cellBody">{proposal}{proposal_excerpts}</div></div>'
    )
    implementation = f'<div><div class="cellHead"></div><div class="cellBody">{implementation}</div></div>'
    cells = dict(
        spec=spec,
        proposal=proposal,
        capability=able,
        implementation=implementation,
        checks=rest,
    )
    if proof_column:
        cells["proof"] = (
            f'<div><div class="cellHead"></div><div class="cellBody">{proof}</div></div>'
        )
    if columns is None:
        body = "\n".join(cell for cell in cells.values() if cell)
    else:
        body = "\n".join(
            cells[column["key"]].replace(
                "<div", f'<div data-column="{column["key"]}"', 1
            )
            for column in columns
            if column["key"] != "video"
        )
    if columns and columns[-1]["key"] == "video":
        body += f'\n<template class="videoPrint">{link}</template>'
    return f"<article {attributes}>\n{body}\n</article>"


def row_keys(rows):
    """The name of a row in the reader's records: from the client's own words (number and
    仕様), which no new film, order or text of ours changes. It does not use the clip,
    so that a new film keeps the ticks. Equal rows are counted."""
    keys, seen = [], {}
    for row in rows:
        words = re.sub(r"\s+", "", f"{row['ref']}|{row['spec']}")
        key = "spec-" + hashlib.sha256(words.encode()).hexdigest()[:12]
        n = seen[key] = seen.get(key, 0) + 1
        keys.append(key + (f"-{n}" if n > 1 else ""))
    return keys
