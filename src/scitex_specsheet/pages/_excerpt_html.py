"""Render the source words and optional PDF cut-outs."""

from html import escape

from ..storage import english_name
from ._case import say


def source_pdf(excerpts, shared, column):
    """Choose the first shared excerpt's earliest physical page."""
    for excerpt in excerpts:
        name = excerpt["document"]
        if (
            excerpt["column"] == column
            and name in shared
            and english_name(name)
            and name.lower().endswith(".pdf")
        ):
            return name, min(part["page"] for part in excerpt["parts"])
    return None


def source_label(text, excerpts, shared, column):
    pdf = source_pdf(excerpts, shared, column)
    if not text or pdf is None:
        return text
    name, page = pdf
    return f'<a class="sourcePdf" href="src/{name}#page={page}" target="_blank" rel="noopener">{text}</a>'


def shared_source_pdfs(excerpts, documents):
    shared = {
        name
        for name, settings in (documents or {}).items()
        if isinstance(settings, dict) and settings.get("share") is True
    }
    return sorted(
        {
            source[0]
            for row in excerpts.values()
            for column in ("spec", "proposal")
            if (source := source_pdf(row, shared, column)) is not None
        }
    )


def excerpt_part(part, lang, *, label_printed=False, show_quote=True):
    printed = part.get("printed_page")
    if printed is None:
        page = say(lang, f"PDF {part['page']} ページ", f"PDF page {part['page']}")
    elif label_printed:
        page = say(lang, f"{printed} ページ", f"page {printed}")
    else:
        page = printed
    label = escape(str(page))
    quote = f"<q>{escape(part['quote'])}</q>" if show_quote else ""
    status = (
        ""
        if part["checked"]
        else f" <strong>{say(lang, 'プログラムでは未照合', 'not checked by program')}</strong>"
    )
    cutout = ""
    if "picture" in part:
        button = say(lang, "PDF の切り抜きを表示", "Show PDF cut-out")
        size = part.get("paper_size")
        style = f' style="--paper-width:{size[0]:.4f}pt"' if size else ""
        cutout = (
            f' <button type="button" class="excerptToggle" aria-expanded="false">{button}</button>'
            f'<span class="excerptCutout" hidden><span>{label}</span>'
            f'<img alt=""{style} src="data:image/png;base64,{part["picture"]}"></span>'
        )
    return f'<li><span class="excerptPage">{label}</span>{status}{quote}{cutout}</li>'


def render_excerpts(excerpts, lang, labels=None, *, column=None):
    if not excerpts:
        return ""
    blocks = []
    for excerpt in excerpts:
        if any("only" in part for part in excerpt["parts"]):
            continue
        if column is not None and excerpt["column"] != column:
            continue
        source = excerpt.get("label", excerpt["document"])
        name = escape(source)
        if column is None:
            name = f"{escape(labels[excerpt['column']])} · {name}"
        parts = "".join(
            excerpt_part(
                part,
                lang,
                label_printed=column is not None,
                show_quote=excerpt.get("show_quote", True),
            )
            for part in excerpt["parts"]
        )
        blocks.append(f"<div><strong>{name}</strong><ol>{parts}</ol></div>")
    return (
        '\n<section class="rowExcerpts">' + "".join(blocks) + "</section>"
        if blocks
        else ""
    )
