---
description: |
  [TOPIC] CLI reference
  [DETAILS] Every command and option.
tags: [scitex-specsheet-cli-reference]
---

# CLI reference

| Command | Does |
|---|---|
| `spec inspect PDF` | Shows the readable text and the pages with pictures |
| `sheet validate SHEET ORIGINAL...` | Compares a sheet with the originals. `--quotes-only` checks quotes only, and `--from TEXT` starts at a unique phrase |
| `sheet create FOLDER ORIGINAL.pdf` | Creates and verifies a draft with unanswered rows from the original text |
| `sheet validate-all [--last]` | Checks the local inventory or reads the last saved report |
| `sheet show-table [--json]` | Shows saved results, printed versions, and check times for listed sheets |
| `sheet status SHEET` | Says whether the last pass still holds |
| `page build FOLDER` | Builds a repository sheet under `.scitex/specsheet/page/` or a standalone sheet in place, then prints the path to `index.html` |
| `page add-film BUILT SHEET` | Copies a finished film and assigns chapters to rows |
| `page lint FOLDER [--internal]` | Checks the page and its quotes. `--internal` allows internal wording and skips verbatim quote checks |
| `page export FOLDER --zip FILE [--include NAME]` | Packs the page and any selected SRT or VTT files from `src/` |
| `page find-quotes FOLDER [--write]` | Looks for missing PDF excerpts. Without `--write`, reports matches without editing the case. |
| `page read FOLDER [--strict]` | Checks readability of the current case without building, and fails on hints in strict mode |
| `page look FOLDER` | Measures the printed sheet and checks text clipping and overlap at both screen widths |
| `page play FOLDER` | Uses offline Chromium to exercise video links and chapters at desktop and phone widths |
| `page extract-stills FOLDER` | Adds a still per clip for printing |
| `sheet add FOLDER [--library DIR] [--name N]` | Lists a built sheet in the SpecSheet library or a directory under the SpecSheet home |
| `gui serve [FOLDER]` | Opens the library, a reading sheet, or a collection. Use the access key on the first visit. |

`scitex-specsheet --help` is authoritative.

## Open an exported sheet

Run `scitex-specsheet page export FOLDER --zip reading-sheet.zip` with your
built sheet. Use a new archive filename with ASCII letters, digits, hyphens,
underscores or dots in an existing directory. Start the filename with a letter,
digit, hyphen or underscore.

Extract the whole ZIP and open `index.html` in a browser. Keep the `src/`
directory beside it so the styles, controls and video load offline.

## Check an inventory

Create `sheets.yaml` in the SpecSheet home. Relative paths start there.

```yaml
sheets:
  - name: Counter display
    ours: "pages/display-*.html"
    originals: [originals/display.pdf]
    built: build/index.html
  - name: Receipt excerpt
    ours: pages/receipt.html
    originals: [originals/receipt.md]
    mode: quotes
    start: "Print one receipt per order."
  - name: Receipt
    stopped: Awaiting review
scan: [pages]
```

`sheet validate-all` defaults to a full check for each active entry. An
`ours` pattern with `*`, `?` or brackets selects the newest matching file by
modification time. No match is a failure. With `mode: quotes`, only the quoted
cells are compared. With `start`, the check starts at a unique phrase in the
originals. A successful check with either setting reports `PARTIAL`. The scan
still requires current full passes. If the delivered file has no settlement
notes beside it, `built` can supply those notes when the two sheets have
identical bytes.

Stopped entries appear in the
report without affecting the exit status. `--last` reports missing or
stale runs. The command does not set up a timer. To add a daily check
yourself, use your scheduler with the absolute path to the command.
For example, a cron entry can be written as:

```cron
0 9 * * * /absolute/path/to/scitex-specsheet sheet validate-all
```

`sheet show-table` shows the name, file, printed version and stamp, specification
version, saved result and time of the last check. Add `--json` for structured
output. These are historical results for the current file bytes. Use
`sheet status` to check whether an earlier pass still holds.

## Local versions

Set `--store DIR` before the subcommand to use a different bare local
store. The default is `versions` under the SpecSheet home. Use lowercase
letters, digits and hyphens for the version series name.

- `version keep NAME FOLDER --why REASON` keeps the built page. Pass the
  project root or the built page folder. Run `page build` first.
  Repeat `--only FILE` to keep selected files alongside `index.html`.
  Paths are relative to the built page. Include every asset needed for a restore.
- `version page NAME OUTPUT.html` writes kept versions, recipient labels, and row
  changes to a new standalone HTML file.
- `version list NAME` shows IDs, printed labels, local keep times, reasons, and local handover marks.
- `version diff NAME OLD NEW` shows changed sentences by row.
- `version restore NAME VERSION TARGET` verifies stored video hashes and
  creates a fresh target directory.
- `version sent NAME VERSION --to LABEL --at ISO-DATE` records an existing
  handover locally.

Videos are stored once per content hash outside Git objects. Version
selectors accept an ID prefix or a unique part of the printed version.
When two snapshots have the same printed label, copy the ID from the
row you want in `version list NAME` and use it as `VERSION`.

## Printed and screen readability

Run `page look FOLDER` with the optional `play` extra and Chromium. The
command prints offline with the sheet’s A4 print settings and measures
letter sizes on the resulting PDF. It also checks clipping, overlapping
text, narrow columns, and short rows broken across pages. Screen checks
use 1440 px and 390 px. Pictures are outside the measurement.

The printed minimum is 6 points by default. Set
`look: {min_points: 6}` in `config.yaml` to change it. A finding gives
the page or screen width and the row where it was detected.

## Help and automation

Use `-V` for the installed version, `--help-recursive` to read all public
command help, or root `--json` to list the command tree. `sheet status`,
`spec inspect`, `version list`, and `version diff` also accept `--json`
for results. A failed status check still exits with status 1.

`sheet create`, `sheet add`, `page build`, `page export`, and
`version restore` accept `--dry-run` to describe the operation without
writing files. `--yes` (or `-y`) is accepted for scripts. These commands
run without prompts by default.
