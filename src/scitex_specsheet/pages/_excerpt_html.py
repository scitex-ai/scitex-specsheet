"""Render the source words and optional PDF cut-outs."""

from html import escape

from ._case import say


def excerpt_part(part, lang, *, label_printed=False, show_quote=True, shown_name=None):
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
    if "picture" in part and shown_name is not None:
        alt = escape(f"{shown_name}, {page}")
        cutout = (
            '<a class="excerptShown excerptOpen" href="#" aria-expanded="false">'
            f'<img alt="{alt}" src="data:image/png;base64,{part["picture"]}">'
            f'</a><span class="excerptCutout" hidden><span>{label}</span>'
            f'<img alt="{alt}"></span>'
        )
    elif "picture" in part:
        button = say(lang, "PDF の切り抜きを表示", "Show PDF cut-out")
        cutout = (
            f' <button type="button" class="excerptToggle" aria-expanded="false">{button}</button>'
            f'<span class="excerptCutout" hidden><span>{label}</span>'
            f'<img alt="" src="data:image/png;base64,{part["picture"]}"></span>'
        )
    return f'<li><span class="excerptPage">{label}</span>{status}{quote}{cutout}</li>'


def render_excerpts(excerpts, lang, labels=None, *, column=None):
    if not excerpts:
        return ""
    blocks = []
    for excerpt in excerpts:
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
                shown_name=source if excerpt.get("cutout_shown") else None,
            )
            for part in excerpt["parts"]
        )
        blocks.append(f"<div><strong>{name}</strong><ol>{parts}</ol></div>")
    return (
        '\n<section class="rowExcerpts">' + "".join(blocks) + "</section>"
        if blocks
        else ""
    )


def shown_cutout_assets(files):
    """Enable the same overlay for inline images without changing other pages."""
    from .columns import replace_anchor

    viewer = "src/viewer.js"
    files[viewer] = replace_anchor(
        files[viewer],
        b"cell.getBoundingClientRect().left - sheet.getBoundingClientRect().left",
        b'cell.getBoundingClientRect().left - byId("steps").getBoundingClientRect().right',
    )
    js, css = "src/excerpts.js", "src/excerpts.css"
    files[js] = replace_anchor(
        files[js],
        b'querySelectorAll(".excerptToggle")',
        b'querySelectorAll(".excerptToggle,.excerptOpen")',
    )
    files[js] = replace_anchor(
        files[js],
        b'    part.addEventListener("pointerenter",',
        b"""    if (control.matches(".excerptOpen")) {
      control.addEventListener("click", event => {
        event.preventDefault();
        if (active === control) {
          close();
          return;
        }
        panel.querySelector("img").src = control.querySelector("img").src;
        open(control);
        pinned = active === control;
      });
      continue;
    }
    part.addEventListener("pointerenter",""",
    )
    files[css] += b"""
.rowExcerpts .excerptOpen{display:block;width:fit-content;max-width:100%;margin:0;padding:0;border:0;cursor:zoom-in}
.excerptShown img{display:block;max-width:100%;height:auto}
@media print{
 .excerptShown,.excerptShown img{break-inside:avoid}
 .excerptShown img{max-height:140mm}
 .columnPrint :is(tbody,tr):has(.excerptShown),.rowExcerpts:has(.excerptShown){break-inside:auto}
 .rowExcerpts li:has(.excerptShown){break-inside:avoid}
}
"""
