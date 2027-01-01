"""Render the source words and optional PDF cut-outs."""

from html import escape

from ._case import say


def excerpt_part(
    part, lang, *, label_printed=False, show_quote=True, shown_name=None, heading=""
):
    printed = part.get("printed_page")
    if printed is None:
        page = say(lang, f"PDF {part['page']} ページ", f"PDF page {part['page']}")
    elif label_printed:
        page = say(lang, f"{printed} ページ", f"page {printed}")
    else:
        page = printed
    label = escape(str(page))
    if printed is None and shown_name is not None:
        label = say(lang, f"{part['page']} ページ", f"page {part['page']}")
    heading = f"{escape(heading)} · {label}" if heading else label
    quote = f"<q>{escape(part['quote'])}</q>" if show_quote else ""
    status = (
        ""
        if part["checked"]
        else f" <strong>{say(lang, 'プログラムでは未照合', 'not checked by program')}</strong>"
    )
    cutout = ""
    if "picture" in part and shown_name is not None:
        alt = escape(f"{shown_name}, {page}")
        width, height = part["paper_size"]
        cutout = (
            '<a class="excerptShown excerptOpen" href="#" aria-expanded="false">'
            f'<img alt="{alt}" style="--paper-width:{width:.4f}pt;'
            f'--paper-aspect:{width / height:.6f}" src="data:image/png;base64,{part["picture"]}">'
            f'</a><span class="excerptCutout" hidden><span>{label}</span>'
            f'<img alt="{alt}" style="--paper-width:{width:.4f}pt"></span>'
        )
    elif "picture" in part:
        button = say(lang, "PDF の切り抜きを表示", "Show PDF cut-out")
        size = part.get("paper_size")
        style = f' style="--paper-width:{size[0]:.4f}pt"' if size else ""
        cutout = (
            f' <button type="button" class="excerptToggle" aria-expanded="false">{button}</button>'
            f'<span class="excerptCutout" hidden><span>{label}</span>'
            f'<img alt=""{style} src="data:image/png;base64,{part["picture"]}"></span>'
        )
    return f'<li><span class="excerptPage">{heading}</span>{status}{quote}{cutout}</li>'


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
            )
            for part in excerpt["parts"]
        )
        blocks.append(f"<div><strong>{name}</strong><ol>{parts}</ol></div>")
    return (
        '\n<section class="rowExcerpts">' + "".join(blocks) + "</section>"
        if blocks
        else ""
    )


def render_shown_cutouts(excerpts, lang, labels):
    """Place the pictures of each source column together beneath the row."""
    groups = {"spec": [], "proposal": []}
    previous = {}
    for excerpt in excerpts:
        if not excerpt.get("cutout_shown"):
            continue
        column, document = excerpt["column"], excerpt["document"]
        column_label = labels[column]
        source = excerpt.get("label", document)
        heading = (
            column_label if source == column_label else f"{column_label} · {source}"
        )
        if previous.get(column) == document:
            heading = ""
        previous[column] = document
        parts = "".join(
            excerpt_part(
                part,
                lang,
                label_printed=True,
                show_quote=not part["quote_in_cell"],
                shown_name=source,
                heading=heading if index == 0 else "",
            )
            for index, part in enumerate(excerpt["parts"])
        )
        groups[column].append(f"<div><ol>{parts}</ol></div>")
    halves = "".join(
        f'<div class="shownSide">{"".join(sources)}</div>'
        for sources in groups.values()
        if sources
    )
    return (
        f'\n<section class="rowExcerpts shownExcerpts">{halves}</section>'
        if halves
        else ""
    )


def shown_cutout_assets(files):
    """Enable the same overlay for inline images without changing other pages."""
    from .columns import replace_anchor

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
    print_js = "src/column-print.js"
    if print_js in files:
        files[print_js] = replace_anchor(
            files[print_js],
            b'      } else if (block.matches(".agreementGroup, footer:not(:empty)")) {',
            b"""      } else if (block.matches(".shownExcerpts") && body) {
        const cell = add(add(body, "tr"), "td");
        cell.colSpan = Math.max(1, selected.length);
        const pictures = block.cloneNode(true);
        pictures.querySelectorAll(".excerptCutout").forEach(panel => panel.remove());
        cell.append(pictures);
      } else if (block.matches(".agreementGroup, footer:not(:empty)")) {""",
        )
    files[css] += b"""
.shownExcerpts{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:1rem}
.shownExcerpts>.shownSide{margin:0}
.shownSide>div+div{margin-top:.5rem}
body:has(#agreedOnly:checked) .shownExcerpts{display:none}
@media screen{
 .sheet:has(.shownExcerpts) .columns>div.folded>.reopen{height:100%}
 article[hidden]+.shownExcerpts,
 body:not(:has(#agreedOnly:checked)) article[hidden]+.shownExcerpts+.agreementGroup{display:none}
}
@media screen and (max-width:760px){
 .sheet:has(.shownExcerpts){container-type:inline-size}
 .shownExcerpts{position:sticky;left:46px;width:min(100%,calc(100cqi - 46px));grid-auto-flow:row}
}
.rowExcerpts .excerptOpen{display:block;width:fit-content;max-width:100%;margin:0;padding:0;border:0;cursor:zoom-in}
.excerptShown img{display:block;width:var(--paper-width);max-width:100%;height:auto}
@media print{
 article:has(+.shownExcerpts){break-after:avoid}
 .shownExcerpts{padding:2pt 0;border:0;gap:8pt;break-inside:auto}
 .excerptShown,.excerptShown img{break-inside:avoid}
 .excerptShown img{max-width:min(100%,calc(140mm * var(--paper-aspect)))}
 .shownExcerpts li{break-inside:avoid}
 .columnPrint .proofPrint tr:not(:first-child)>td:has(>.shownExcerpts){border-top:1px solid #888}
}
"""
