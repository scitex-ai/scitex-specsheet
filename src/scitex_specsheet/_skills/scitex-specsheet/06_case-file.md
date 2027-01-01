---
description: |
  [TOPIC] Case file
  [DETAILS] Fields of case.json, the source of a reading sheet.
tags: [scitex-specsheet-case-file]
---

# The case file

`case.json` lives in the [repository sheet directory](05_project-layout.md).
`scitex-specsheet page build FOLDER` copies it into the built page's `src/` and
prints the path to `index.html`. Use `page lint FOLDER` to check the built page
or `page export FOLDER --zip sheet.zip` to pack it for handover. Rebuild after
editing the repository case or adding stills.

To start from an original with readable PDF text, run
`scitex-specsheet sheet create FOLDER ORIGINAL.pdf`. The generated draft uses the
original headings when detected and otherwise uses one row per readable page.
The command verifies the generated HTML against the PDF. The draft leaves
answers and video empty so the reader can fill them in.

## Example (invented)

```json
{
  "client": "Example Library",
  "vendor": "Sample Maker",
  "project": "Queue kiosk",
  "title": "Specification, proposal and implementation",
  "date": "Reading meeting",
  "version": "version v1.0 2030-01-01 09:00",
  "video": "demo.mp4",
  "spec_text": "spec.pdf",
  "proposal_text": "proposal.pdf",
  "chapters": [
    {"start": 0, "title": "Take a number"},
    {"start": 12.5, "title": "Print a receipt"}
  ],
  "rows": [
    {
      "group": "Display", "ref": "1.1", "source": "Specification p.1",
      "spec": "The kiosk shall show the queue number.",
      "proposal_source": "Proposal p.2",
      "proposal": "The number appears after the button is pressed.",
      "status": "shown",
      "implementation": "## Done\n- The number is shown on the main screen.",
      "clips": [{"id": "c1", "start": 0, "title": "Take a number"}]
    },
    {
      "group": "Printing", "ref": "1.2", "source": "Specification p.1",
      "spec": "The kiosk shall print a receipt.",
      "proposal_source": "", "proposal": "",
      "status": "shown",
      "implementation": "A receipt is printed.",
      "clips": [{"id": "c2", "start": 12.5, "title": "Print a receipt"}]
    }
  ]
}
```

## Required

- Top level: `client`, `vendor`, `project`, `title`, `date`, `video` (an MP4 in `src/`), `rows`.
- Row: `group`, `ref`, `source`, `spec`, `status`, `implementation`, `clips`
  (may be empty). `proposal` and `proposal_source` are both filled, or both `""`
  when nothing answers the clause; the page then says so.
- Clip: unique `id`, `title`, `start` in seconds; optional `video` for another MP4.
  The page needs at least one clip.

`status` is a working marker, hidden unless `show_status` is true.

## Optional

| Field | Effect |
|---|---|
| `lang` | `"ja"` for a Japanese page; English otherwise |
| `spec_text`, `proposal_text`, `capability_text` | Source PDF or `.md` in `src/`. An entry may be `{"file", "column", "from", "ignore_lines", "raw"}` |
| `spec_pictures` | What picture pages say: `file`, `page`, and `words` or `none` |
| `chapters` | First at 0, ascending; must include every clip start in the main video |
| `version` | Printed on the page; required when rows have checks |
| row `checks`, `every_row` | Tick boxes. All rows have `checks` or none; in Japanese pages items are in the past tense |
| row `capability`, `capability_source` | An extra column |
| `order` | `spec`, `video` or `stacked` |
| `column_labels`, `tab`, `notes`, `default_rate` | Headings, tab name, footer, starting speed |
| `implementation_form` | `"state"` enforces one Japanese form for the implementation column |

In `implementation`, `## ` is a heading, `- ` a point, `**…**` bold, and
`![caption](src/name.png)` alone on a line a picture.
Write `- [x] Finished work` (or `- [X]`) and `- [ ] Open work` for
static task signs. Indent a task to put it under another point. Ordinary
indented points keep their bullets.
Use the row’s `checks` field for items readers can tick and record. `page read`
flags an open task in the implementation text.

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
`"capability_link": {"file": "evidence.pdf", "page": 2}`.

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
the quoted words.

Keep the build's source fingerprints in `src/excerpts.references.json` with the
case. A change to a referenced PDF stops the build. To include cut-outs in a
shareable page, set `"documents": {"manual.pdf": {"cutout": true}}` in the case.
The words and printed page label (or PDF page number) appear on screen and in
print. Cut-outs open on hover, focus or tap and close with Escape.

## Agreement entries

Add an optional `agreed` array to a row. Amendments appear below the row,
so keep `spec` verbatim. Give each entry a `kind` (`adjusted`, `added`, or
`settled`), a `state` (`decided` or `proposed`), and `text`. A decided
entry requires a nonempty `date` and `where` (for example, a meeting or mail).
Optional `implementation` and `clips` use the same format as on a row.
Put an `added` entry with no related row in the top-level `agreed` array.
It appears under Standalone additions after the table rows.

Choose **Agreed items only** to see and print just the decided entries.
Clear the option to return to the full sheet and print it for `sheet validate`.

## Proof

On a row or an agreement entry, set `proof` to a string in the implementation
format, or to an object with `text` and `clips`. For example:

```json
{
  "proof": {
    "text": "The receipt shows the queue number.\n![Printed receipt](src/receipt.png)",
    "clips": [{"id": "receipt-proof", "start": 12.5, "title": "Read the receipt"}]
  }
}
```

Proof appears at the end of the implementation, including in print. The
agreed-only view includes the proof attached to each displayed agreement.

### Proof from tests

Add `"results": {"server": "server.xml"}` at the top level and make the
JUnit XML file available as a sheet source. In proof text, use
`{server.passed}`, `{server.failed}`, `{server.skipped}`, or
`{server.date}`. Failures and errors both count as failed. The date is
the earliest date in a report timestamp and is required only when used.
The date is taken as written. A UTC timestamp ending in `Z` can have a date one day earlier than the local date.
Exported sheets contain the rendered proof values.

## Checks

The page builder validates fields, clip times and pictures. Its lint and export
steps also require each `spec` and `proposal` to stand in its source document
(ignoring whitespace), each `ref` to be a number used in the specification, and
words listed in `spec_pictures` to appear in a row. Text left out is stated on the
page but does not fail lint; use `sheet validate` for completeness.

## Readability hints

Run `scitex-specsheet page read FOLDER` to check the case without building.
For a managed sheet, the project root, generated page folder, and library
entry all use the current `.scitex/specsheet/case.json`, even if the page
has yet to be rebuilt. For a standalone copy, pass the folder containing
`index.html`; the check reads its bundled `src/case.json`.

Hints cover long answers and sentences, too many rows or list points,
repeated checks, plans under completed work, vague wording, and technical
text such as hashes of 12 or more characters and local paths. Quoted
specification text is excluded. `--strict` exits with status 1 when hints are found.

You can set project limits and list wording to flag in `config.yaml`
(defaults shown):

```yaml
readability:
  max_rows: 60
  max_points: 5
  max_answer_chars: 220
  max_sentence_chars: 70
  forbidden_words: []
```

Use a list of nonempty text for `forbidden_words`. The check looks for
literal phrases, ignoring case, in row and agreement wording (including
check labels) and in case notes. Original specification text is excluded.
Findings name the row, agreement, or note and omit the matched phrase.

A row marked `implemented`, `実装済み`, or `実装した` is flagged when
the case notes call the work a prototype. A bold `**Status: Implemented**`
or `**状態：実装した**` line in the implementation text can also mark the row.

Add `"read_exception": "Reason for keeping this wording"` to an individual
row whose wording needs an exception.

## Check items that follow a proposal

Set `check_items: {ending: "を確認した。"}` in `config.yaml` to enable this
check in `page lint`. The ending can be set in either language. Lint reads
the version shown on the finished page, the finished proposal, and visible
check labels. Set `case.version` and rebuild if the finished page has no
version. Each proposal sentence needs a matching item in the same order.
The common final and joint-review
items must use the ending and are exempt from pairing. A standalone
`同上。` or `As above.` needs no paired item.
