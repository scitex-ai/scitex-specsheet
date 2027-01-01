---
description: |
  [TOPIC] Case file
  [DETAILS] Fields of case.json, the source of a reading sheet.
tags: [scitex-specsheet-case-file]
---

# The case file

`case.json` lives in the [repository sheet directory](05_project-layout.md).
`scitex-specsheet page build FOLDER` copies it to the built page's `src/` and
prints the path to `index.html`. Rebuild after edits or new stills.

`scitex-specsheet sheet create FOLDER ORIGINAL.pdf` uses the PDF's headings
or one row per readable page, then verifies the draft against the PDF.
`"draft": true` permits empty answers and no video. Before export, fill in
the answers, set `"draft": false`, rebuild and lint. If the sheet has a film,
add the MP4 and at least one clip. For a sheet without a film, omit `video`
or use `"video": ""` and leave out clips and chapters. Each row then has its
own memo box. The checkbox beside each saved memo controls whether it is
included when you export the memos.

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
| `spec_pictures` | What picture pages say: `file`, `page`, and `words` or `none` |
| `chapters` | First at 0, ascending; must include every clip start in the main video |
| `version` | Printed on the page; required when rows have checks |
| row `checks`, `every_row` | Tick boxes. All rows have `checks` or none; in Japanese pages items are in the past tense |
| row `capability`, `capability_source` | An extra column |
| `order` | `spec`, `video` or `stacked` |
| `column_labels`, `tab`, `notes`, `default_rate` | Headings, tab name, footer, starting speed |
| `implementation_form` | `"state"` enforces one Japanese form for the implementation column |

In `implementation`, use `## ` for headings, `- ` for bullets, `**…**` for bold
and `![caption](src/name.png)` alone on a line for pictures. Indent bullets or
tasks under a point. Write `- [x] Finished` (or `- [X]`) and `- [ ] Open` for
fixed task signs. `page read` flags open tasks. Readers can tick row `checks`.
See [Columns, print and PDF excerpts](08_columns-and-excerpts.md).

## Agreement entries

Keep `spec` verbatim and put amendments in the row's `agreed` list. Each needs
`kind` (`adjusted`, `added` or `settled`), `state` (`decided` or `proposed`) and
`text`. For `decided` entries also give `date` and `where`. The row format
works for `implementation`, `clips` and `proof`. Use the top-level `agreed`
list for standalone `added` entries. **Agreed items only** shows and prints
decided entries and their proof. Clear it to print the sheet for `sheet validate`.

## Proof

Use a row's `proof` list to give one proof per proposal point. With
`proof_check`, proposal, implementation, proof and any row `checks` must
have the same counts. The box from `every_row` never counts. Build and lint
report the row and position of each fault.

Without a `pending` prefix, each proof must be nonempty and `"—"` is allowed
for any mark. If you set a nonempty `proof_check.pending`, a point marked
`[x]` needs actual proof, `[ ]` needs text starting with the prefix and an
unmarked point needs proof or `"—"`. The prefix is only for open tasks.

Set `"ticks_only": true` in `proof_check` to limit implementation lines to
`- [x] …`, `- [ ] …`, a picture or `"—"`. Headings, bold labels and other lines
fail with the row and line number. The default is false.

A proof point can be text or an object with `text` and `files`. Put files in
the sheet sources and use a filename, such as `{"file": "record.pdf", "page": 2}`.
PDF pages start at 1 and are checked with Poppler's `pdfinfo`. Pictures omit
`page`. Set the SHA-256 under the filename in `documents`. Build and lint
report the measured hash if yours is missing or differs. With `"share": true`
in the document settings, the ZIP includes the whole file. Otherwise the sheet
shows the filename and page without a link.

`proof_files` pictures stand below the points and go into the ZIP. Give each
an optional `caption` and set its SHA-256 in `documents` to check it.
Export stops if a `proof_files` document has `"share": false`.
The `proof` column takes row proof out of the implementation's Proof section.

For whole-row proof, use one string or an object with `text`, `clips` or
`files`. With `proof_check`, it must be nonempty (`"—"` is allowed) and it
does not count as a point. Proposal, implementation and any row checks
still need matching counts. On an agreement use proof text or `text` and `clips`.

### Proof from tests

Set `"results": {"server": "server.xml"}` and add the JUnit XML to the sources.
Use `{server.passed}`, `{server.failed}`, `{server.skipped}` or `{server.date}`
in proof. Errors count as failures. When used, the date is the earliest report
date as written, which can differ from the local date. The ZIP shows the values.

## Checks

Build checks fields, clip times and pictures. Lint and export also check
`spec` and `proposal` against source words, ignoring whitespace, and require
each `ref` in the specification and each `spec_pictures` word in a row.
Use `sheet validate` to fail on source text omitted from the page.

## Readability hints

Run `scitex-specsheet page read FOLDER` on a project root, built page or
library entry. It reads the current case, or `src/case.json` for a standalone
sheet. Hints flag long answers, repeated checks, plans under completed work, vague
words, hashes and local paths. The point limit applies when `proof_check` is off.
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

## Check items that follow a proposal

Use `"statements": [2]` when point 2 only gives a fact or reference.
The proposal must be a JSON list. Text with lines starting with dashes is refused.
The statement stays visible and needs no tick, proof or check item.
Set `"wording": "ja"` in `proof_check` to compare Japanese ticks to
promises in order. Set `"check_ending": "ことを確認した"` there to
compare each check with its tick plus that ending. Use
`"tick_notes": ["（試作）"]` to allow an extra note at the end of a tick.
Without `wording`, the check does not compare promises and ticks.
Under “Read these pairs yourself”, the build lists pairs that passed a looser
check because it could not reliably form the past tense. Read them for meaning.
Read proof entries yourself to spot swapped proofs.
Set `check_items: {ending: "を確認した。"}` in `config.yaml` for `page lint`.
Use either language. Set `case.version` and rebuild if the page has no
version. Each visible check label must use the ending and each proposal sentence
needs a paired check in order. Common final and joint checks, and standalone
`同上。` or `As above.`, need no pair.
