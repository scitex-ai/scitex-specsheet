---
description: |
  [TOPIC] Case file
  [DETAILS] Fields of case.json, the source of a reading sheet.
tags: [scitex-specsheet-case-file]
---

# The case file

`case.json` lives in the [repository sheet directory](05_project-layout.md).
Build and check warn about unknown fields. Lint asks you to fix them.
Field names starting with `_` are reserved for your own notes.
`scitex-specsheet page build FOLDER` copies it to the built page's `src/` and
prints the path to `index.html`. Rebuild after edits or new stills.

`scitex-specsheet sheet create FOLDER ORIGINAL.pdf` uses the PDF's headings
or one row per readable page, then verifies the draft against the PDF.
Use `--source-kind specification` for a specification or `--source-kind notice`
for a public notice. In an existing case, set `"source_kind"` to the same value.
Without it, the sheet calls the source a registered document.
PDF pages with pictures or drawings but no readable text are listed for human
review on the sheet and in the command output. Pages with both readable text
and large pictures also need review. `sheet verify` still reports these pages.
`"draft": true` permits empty answers and no video. Before export, fill in
the answers, set `"draft": false`, rebuild and lint. If the sheet has a film,
add the MP4 and at least one clip. For a sheet without a film, omit `video`
or use `"video": ""` and leave out clips and chapters. Use **+ Memo** in a row
to open its editor, including in a draft. If you add a film later, the row
memos stay in their rows. Memos about a playback time appear below the film.
The checkbox beside each saved memo controls whether it is included when you
export the memos.

An unfinished point entered via the add button stays in its editor after a
reload or close. It joins the list and shares only after you save it. If a
build warns that a former row has no current name, use `src/row_was.json`
to point that old row to its new name when they are the same requirement.

## Specification tables

Keep the original words in `spec`. To display consecutive lines as a table,
add `spec_table` to the same row. Count lines from 1 within `spec`.

```json
{
  "spec": "Table 2.1 Queue counts\nMode Count\nOn 10",
  "spec_table": {"start_line": 2, "head": 1, "rows": [["Mode", "Count"], ["On", "10"]]}
}
```

Set `head` to the number of header rows, or omit it for a table without
headers. For several tables in one specification row, give `spec_table`
a list of objects. Their lines cannot overlap.

Use the same number of cells in each row. The text across the cells must match
the corresponding original line, including punctuation. The PDF quote check
still uses `spec`. Scroll wide tables sideways on screen. On paper the
specification text and its tables can use the full width of the sheet.

## Example (invented)

Run in Bash with SpecSheet, `ffmpeg` and `ffprobe` to build, lint and export a standalone sheet.

```bash
demo=$(mktemp -d)
mkdir "$demo/src"
printf '1.1 The kiosk shall show the queue number.\n' > "$demo/src/spec.md"
printf '%s\n' 'Show the queue number.' 'Print a receipt.' 'Have staff guide visitors.' \
  > "$demo/src/proposal.md"
ffmpeg -nostdin -n -loglevel error -f lavfi -i color=c=steelblue:s=320x240:d=4 \
  -c:v libx264 -pix_fmt yuv420p "$demo/src/demo.mp4"
ffmpeg -nostdin -n -loglevel error -i "$demo/src/demo.mp4" -frames:v 1 "$demo/src/screen.png"
ffmpeg -nostdin -n -loglevel error -f lavfi -i color=c=gold:s=320x240 \
  -frames:v 1 "$demo/src/record.png"
digest=$(python -c 'import hashlib, pathlib, sys
print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' "$demo/src/record.png")
cat > "$demo/src/case.json" <<JSON
{
  "client": "Example Library", "vendor": "Sample Maker",
  "project": "Queue kiosk", "title": "Queue number display",
  "date": "2030-01-01", "version": "version v1.0 2030-01-01 09:00",
  "draft": false, "video": "demo.mp4",
  "spec_text": "spec.md", "proposal_text": "proposal.md",
  "columns": [
    {"key": "spec", "label": "Specification", "print": true},
    {"key": "proposal", "label": "Proposal", "print": true},
    {"key": "implementation", "label": "Implementation", "print": true},
    {"key": "proof", "label": "Proof", "print": true},
    {"key": "video", "label": "Demonstration", "print": false}
  ],
  "proof_check": {"pending": "Pending:"},
  "documents": {"record.png": {"sha256": "$digest"}},
  "chapters": [{"start": 0, "title": "Show the number"}],
  "rows": [{
      "group": "Display", "ref": "1.1", "source": "Specification",
      "spec": "1.1 The kiosk shall show the queue number.",
      "proposal_source": "Proposal", "status": "shown",
      "proposal": ["Show the queue number.", "Print a receipt.", "Have staff guide visitors."],
      "implementation": ["[x] Tested the display", "[ ] Set up the printer", "Staff guide visitors"],
      "proof": [
        {"text": "Captured a frame in the display test.", "files": [{"file": "record.png"}]},
        "Pending: waiting for the printer.", "—"
      ],
      "proof_files": [{"file": "screen.png", "caption": "Sample kiosk display"}],
      "clips": [{"id": "c1", "start": 0, "title": "Show the number"}]
  }]
}
JSON
scitex-specsheet page build "$demo"
scitex-specsheet page lint "$demo"
scitex-specsheet page export "$demo" --zip "$demo-sheet.zip"
```

## Required

- Top level: `client`, `vendor`, `project`, `title`, `date`, `rows`.
- Row: `group`, `ref`, `source`, `spec`, `status`, `implementation`.
  Fill both `proposal` and `proposal_source` or use `""` for both if unanswered.
- If a sheet has a film, put the MP4 in `src/` and add at least one clip
  before finishing the draft. Each clip
  needs a unique `id`, a `title` and a `start` in seconds. Use `video` to override its MP4.

`status` is a working marker, hidden unless `show_status` is true.

## Optional

| Field | Effect |
|---|---|
| `lang` | `"ja"` for a Japanese page; English otherwise |
| `spec_text`, `proposal_text`, `capability_text` | Source PDF or `.md` in `src/`. An entry may be `{"file", "column", "from", "ignore_lines", "raw"}` |
| `source_kind` | `specification` or `notice`, when known |
| `spec_pictures` | What picture pages say: `file`, `page`, and `words` or `none` |
| `chapters` | First at 0, ascending; must include every clip start in the main video |
| `version` | Printed on the page; required when rows have checks |
| row `checks`, `every_row` | Tick boxes. All rows have `checks` or none; in Japanese pages items are in the past tense |
| row `item` | List position within the row number, starting at 1 |
| row `capability`, `capability_source` | An extra column |
| `order` | `spec`, `video` or `stacked` |
| `column_labels`, `tab`, `notes`, `default_rate` | Headings, tab name, footer (supports links), starting speed |
| `implementation_form` | `"state"` enforces one Japanese form for the implementation column |

In `implementation`, use `## ` for headings, `- ` for bullets, `**…**` for bold
and `![caption](src/name.png)` alone on a line for pictures. Indent bullets or
tasks under a point. Write `- [x] Finished` (or `- [X]`) and `- [ ] Open` for
fixed task signs. `page read` flags open tasks. Readers can tick row `checks`.
To add a small image beside the credit, put a PNG or SVG in `src/` and
set `"credit_icon": "name.png"` in the case file. The export includes the image.

See [Columns, print and PDF excerpts](08_columns-and-excerpts.md).

## Agreement entries

Keep `spec` verbatim and put amendments in the row's `agreed` list. Each needs
`kind` (`adjusted`, `added` or `settled`), `state` (`decided` or `proposed`) and
`text`. For `decided` entries also give `date` and `where`. The row format
works for `implementation`, `clips` and `proof`. Use the top-level `agreed`
list for standalone `added` entries. **Agreed items only** shows and prints
decided entries and their proof. Clear it to print the sheet for `sheet validate`.

See [Proof and proposal checks](09_proof-and-checks.md) for proof and check items.

A linked HTML result runs with the rights of the sheet's own address, so link only to HTML files you own.

## Checks

Build checks fields, clip times and pictures. Lint and export also check
`spec` and `proposal` against source words, ignoring whitespace, and require
each `ref` in the specification and each `spec_pictures` word in a row.
Use `sheet validate` to fail on source text omitted from the page.

Use the source's number in `ref`. If heading `5` contains `(1)`, write
`"ref": "5(1)"`. Full-width and half-width digits and brackets match in the
number. Circled digits keep their own meaning. Keep the quoted words as printed.
For two rows under the same number, put the earlier quote first. The same
quote can appear in more than one row. If lint cannot match the section but
finds both the number and the quote in the source, it gives a hint and accepts
the row. For the third entry of a list under that number, add `"item": 3`.
Lint rejects the wrong item in a list it can read and gives a hint if it cannot
read the list.

If you change an existing row's `ref`, keep its ticks, memos and edits with
`row_was.json` beside `case.json`. Find the old and new row names in the
`data-row` attributes of the two built pages. Use the old name as the JSON
key and the new name as its value. A row name still used by another current
row cannot be redirected.

## Readability hints

Run `scitex-specsheet page read FOLDER` on a project root, built page or
library entry. It reads the current case, or `src/case.json` for a standalone
sheet. Hints flag long answers, repeated checks, plans under completed work, vague
words, hashes and local paths. If a proof names only a file, say what the file
shows. The point limit applies when `proof_check` is off.
`--strict` exits 1 on hints. Defaults in `config.yaml`:
```yaml
readability:
  max_rows: 60
  max_points: 5
  max_answer_chars: 220
  max_sentence_chars: 70
  forbidden_words: []
```

`forbidden_words` matches nonempty phrases, ignoring case, in rows, agreements,
check labels and notes. It omits the matched phrase from findings and skips
quoted specification text. Prototype notes trigger a hint for rows marked
`implemented`, `実装済み`, `実装した` or with bold `Status: Implemented` or
`状態：実装した` lines. Give a row's `read_exception` a reason to keep its wording.
