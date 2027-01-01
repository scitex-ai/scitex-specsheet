---
description: |
  [TOPIC] Columns and excerpts
  [DETAILS] Configure reading-sheet columns and print, align items, and quote PDF sources.
tags: [scitex-specsheet-columns-and-excerpts]
---

# Columns, print and PDF excerpts

## Column layout and print

Set `columns` to an ordered list of objects with `key`, `label` and boolean
`print`. A list in `case.json` overrides the project default in `config.yaml`.

```json
"columns": [
  {"key": "spec", "label": "Requirements", "print": true},
  {"key": "proposal", "label": "Plan", "print": true},
  {"key": "video", "label": "Demonstration", "print": false}
]
```

The keys are `spec`, `proposal`, `capability`, `implementation`, `checks`
and `video`. Include `spec` once and put `video` last if present. The browser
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

## PDF excerpts

Install with `python -m pip install 'scitex-specsheet[excerpts]'`.
Put the PDF in `src/` and add `excerpts` to the row.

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

Keep `src/excerpts.references.json` and `src/excerpts.sources.json` with the case.
They record the source fingerprints and the PDFs used in the previous build.
The build stops if a saved reference is missing or malformed, or if a
referenced PDF changes. Adding a new PDF and quoting it is allowed. After
checking each affected quote against an intended change, delete
`src/excerpts.references.json` and build again. To include cut-outs in a
shareable page, set `"documents": {"manual.pdf": {"cutout": true}}` in the case.
The words and printed page label (or PDF page number) appear on screen and in
print. Set `documents["manual.pdf"].label` to show a readable name in both places.
Cut-outs open over the sheet on hover, focus or tap and close with Escape.
They add about 3 points of margin within the page, leave the saved box at its
exact coordinates, and show the words upright on pages saved with rotation.

Set `"show_quote": false` on a row or under `documents["manual.pdf"]` to omit
the duplicate excerpt text. Every affected quote must already appear in its own
specification or proposal cell, ignoring whitespace. The document and page
remain visible, along with the button if cut-outs are enabled.
