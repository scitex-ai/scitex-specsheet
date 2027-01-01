---
name: scitex-specsheet
description: |
  [WHAT] Check that a sheet quotes a specification completely and word for word; read sheets on screen beside their video and keep memos in files.
  [WHEN] Use when the user asks to "check this sheet against the specification", "did we leave a clause out", "pair requirements with proposal and implementation", "open the reading sheets", or to lay out such a job.
  [HOW] `scitex-specsheet sheet validate SHEET ORIGINAL...`; `scitex-specsheet gui serve FOLDER`.
tags: [scitex-specsheet]
---

# scitex-specsheet

A reading sheet has one row per clause: the specification verbatim, then the
proposal, then the implementation, with links to video chapters.

| Read | For |
|---|---|
| [01_installation.md](01_installation.md) | Install |
| [02_quick-start.md](02_quick-start.md) | First run |
| [03_python-api.md](03_python-api.md) | Python verification and saved passes |
| [04_cli-reference.md](04_cli-reference.md) | Commands and options |
| [20_env-vars.md](20_env-vars.md) | Environment variables |
| [05_project-layout.md](05_project-layout.md) | Where files go; generated or hand-edited |
| [06_case-file.md](06_case-file.md) | `case.json`, the source of a page |
| [07_video.md](07_video.md) | How the chaptered video is made |
| [08_columns-and-excerpts.md](08_columns-and-excerpts.md) | Display and print columns, quote PDF sources |
| [09_proof-and-checks.md](09_proof-and-checks.md) | Proof entries and checks that follow a proposal |

## What this package does

    scitex-specsheet spec inspect spec.pdf              # readable text; pages with pictures
    scitex-specsheet sheet validate sheet.html spec.pdf   # exit 0 = PASS, 1 = findings or not examined
    scitex-specsheet sheet status sheet.html            # is the pass still valid?
    scitex-specsheet page build path/to/sheet           # prints the path to index.html
    scitex-specsheet sheet add path/to/page --name sample-sheet
    scitex-specsheet gui serve                          # http://127.0.0.1:8052

Python: `verify_sheet`, `verify_quotes`, `why_not`. See the installation guide for PDF and video tools.

Build, lint, export or add stills to a managed reading sheet. Follow the
[quick start](02_quick-start.md) for the viewer's first visit.

## Rules

1. Never retype, shorten or correct the specification. Rows may only split it.
2. `sheet validate` ignores whitespace and reports missing, added, changed and moved text.
   `--quotes-only` checks quotes and says nothing about completeness.
3. The sheet needs a recognised column title, such as `Specification`
   (`SCITEX_SPECSHEET_TITLES` changes the pattern), and a printed version, such as
   `version v1.0 2030-01-01 09:00`. Count up when the content changes.
4. A pass belongs to the file's hash. Editing the sheet or an original ends it.
5. Look at every page reported as `picture` or `no text`. OCR is never used.
6. A pass does not see text drawn as outlines or ink covered by a shape. It does
   not judge whether the proposal or implementation meets the clause.
