---
description: |
  [TOPIC] Columns and excerpts
  [DETAILS] Configure reading-sheet columns and print, align items, and quote PDF sources.
tags: [scitex-specsheet-columns-and-excerpts]
---

# Columns, print and PDF excerpts

New sheets start with Specification, Proposal, Technical basis, Implementation,
Checks and Video. Without a film, the page leaves out Video.

Use `sheet create FOLDER ORIGINAL.pdf --form technical-proposal` to start with
the first four columns. For an existing sheet run
`page export FOLDER --zip proposal.zip --form technical-proposal`. This copy uses the original four columns
and their supporting figures and links. It leaves out the film, excerpts from
source PDFs, checks and saved review records. Unpack the
copy, open its page and use Print for A4 landscape.

- Technical basis: related technology, published modules and research experience.
- Implementation: work done for this case, one completed item per `- [x] ...` line.
- Both columns can use short lists, figures, tables as images, and links.

For example, a desk lamp proposal could have this row. Put the two pictures in
`src/` beside the case file using the same filenames.

```json
{
  "ref": "Desk lamp",
  "group": "Lighting",
  "source": "Lamp requirements",
  "spec": "The lamp shall illuminate the reading desk.",
  "proposal": "Use a low-voltage desk lamp.",
  "proposal_source": "Lamp proposal",
  "status": "shown",
  "proof": "Low-voltage lighting module.\n![Module](src/module.png)\n- [Module guide](https://example.org/module)",
  "implementation": "- [x] Installed the lamp.\n![Lamp](src/lamp.png)\n- [Wiring](https://example.org/wiring)",
  "clips": []
}
```

## Column layout and print

Set `columns` to an ordered list of objects with `key`, `label` and boolean
`print`. A list in `case.json` overrides the project default in `config.yaml`.

```json
"columns": [
  {"key": "spec", "label": "Requirements", "print": true},
  {"key": "proposal", "label": "Plan", "print": true},
  {"key": "proof", "label": "Proof", "print": true},
  {"key": "video", "label": "Demonstration", "print": false}
]
```

The keys are `spec`, `proposal`, `capability`, `implementation`, `checks`,
`proof` and `video`. Include `spec` once and put `video` last if present. The browser
remembers folded columns. A4 landscape print lists each folded or excluded
column by name. A capability cell can link to a local supporting file with
`"capability_link": {"file": "evidence.pdf", "page": 2}`. The exported ZIP then
contains the whole file, so the build stops until the case allows it with
`"documents": {"evidence.pdf": {"share": true}}`. Permission for cut-outs is not
permission to share the file.

With configured columns, a row can use lists of single-line points for
`proposal`, `implementation` and `checks`. The first two fields also accept
plain bullet lists in their existing text format. When the lengths match,
the viewer lines up corresponding items across the three columns. Unequal
lengths produce a warning with the three counts.

The `proof` column takes the row's proof out of the implementation cell. When
the point counts match, corresponding proof points line up with the proposal
and implementation. On a narrow screen, choose the proof button above the
table to scroll to that column. The [queue kiosk example](06_case-file.md#example-invented)
builds, lints and exports a sheet with this column.
With `proof_check` enabled, a count mismatch stops the build and lint.
The message lists proposal, implementation, proof points and any row checks,
excluding whole-row proof and the box from `every_row`.

## PDF excerpts

Install with `python -m pip install 'scitex-specsheet[excerpts]'`.
Keep the PDF with the editable case or link it using
[the project layout](05_project-layout.md). Add `excerpts` to the row.

| Layout | Editable case and PDFs | Built sources and saved references |
| --- | --- | --- |
| Standalone | `FOLDER/src/` | `FOLDER/src/` |
| Repository | `REPOSITORY/.scitex/specsheet/` | `REPOSITORY/.scitex/specsheet/page/src/` |

```json
"excerpts": [
  {
    "column": "spec", "document": "manual.pdf",
    "parts": [
      {"page": 1, "quote": "The green light marks the start."},
      {"page": 2, "printed_page": 7, "quote": "Turn the dial one notch."}
    ]
  }
]
```

Use `spec` or `proposal`. Parts are in reading order. PDF pages and
`occurrence` count from 1. Set `occurrence` or `bbox` when the same words recur.
A `bbox` is `[left, top, right, bottom]` in points from the unrotated page's
top-left corner. On a scan, give a box and type the words. The page marks these
words as “not checked by program.” On a page with text, the box must contain
the quoted words. The comparison ignores whitespace, including PDF line breaks,
except between two digits: “1 20” is not “120”. Quote a number that the PDF
breaks over two lines with a space at the break. If a scan has a text layer,
the program compares the quote with that layer, not with the picture.
The viewer shows the quote as written in the case file.

The build saves PDF fingerprints in `excerpts.references.json` in the built
sources folder shown above. Keep that file between builds. The build stops
if it is empty or malformed, or if a referenced PDF changes. You can add a
new PDF and quote it. To accept an intended change, check the affected
quotes, remove the saved reference file at that path, and build again.

To include cut-outs in a shareable page, set
`"documents": {"manual.pdf": {"cutout": true}}` in the case.
The words and printed page label (or PDF page number) appear on screen and in
print. Set `documents["manual.pdf"].label` to show a readable name in both places.
Cut-outs open over the sheet on hover, focus or tap and close with Escape.
They add about 3 points of margin within the page, leave the saved box at its
exact coordinates, and show a rotated page as a PDF reader shows it.
On a phone, tap to open a cut-out at paper size and scroll sideways.

Set `"show_quote": false` on a row or under `documents["manual.pdf"]` to omit
the duplicate excerpt text. Every affected quote must already appear in its own
specification or proposal cell, ignoring whitespace. The document and page
remain visible, along with the button if cut-outs are enabled.
For quotes spanning several list points, write the quote with the same line breaks as the cell.

## Check a cut-out record from scitex-kkj

Install `scitex-specsheet[pdf]`. When a sheet comes with `cutouts.json`, check
it against the case, original PDFs and the delivered HTML.

```python
from scitex_specsheet.pages.cutouts import check_cutouts

findings = check_cutouts(
    case,
    "src/cuts",
    {"spec": "src/specification.pdf", "proposal": "src/proposal.pdf"},
    page="index.html",
)
for finding in findings:
    print(finding)
```

`case` is the loaded case object. Its picture paths are relative to the parent
of the cut-out folder by default. Set `source_root` if they use another base.
An empty list means the check passed. If the record is absent, the check only
reports that no check was possible.
