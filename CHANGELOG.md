# Changelog

## [0.6.3]

- Print each specification row once when the video column is excluded. Let a
  tall first row start below the title and continue on the next page.
- Draw links in sheet notes on screen and in print.
- Lay out quoted specification lines as one or more tables with optional
  headers. Keep numbers on one line and check the source words as before.
  Show when more columns are off-screen and repeat the row number below a
  full-width table in print with either default or configured columns.
- Recover unsaved added points after reloading or reopening a sheet.
- Warn when rebuilding removes a former row without a
  matching alias.

## [0.6.2]

- Draw pictures in proof lists and report pictures that cannot appear on a row.
  Preserve links to a location in a local result file.
- Keep identical legacy memos from different rows, film positions or writers
  separate when exchanging records. Two equal memos from before 0.6.2 on the
  same row, by the same writer in the same minute, may be shown as one when
  exchanged because old shares can omit seconds and change memo numbers.
- Add a finished film and its chapter links with `page add-film`. Keep the
  existing film filename and saved reading records.
- Keep row checks and edits when a film is added or renamed. Write row memos
  on sheets with or without a film.

- Keep narrow column headings on one line and align evidence with work and
  checks. Fold controls stay keyboard accessible when the headings need room.
  Keep the Confirmation fold controls visible beside an open video.

- Create sheets from the readable text of PDFs with pictures. Name the pages
  that need a human check. Distinguish specifications from public notices.

- Check a scitex-kkj PDF cut-out record against its original PDFs, row text,
  and delivered HTML. Report missing, changed, or misplaced highlights.

- Retry shared records in order after a connection failure. Keep refused
  records in the browser with a warning and continue sending the rest.
  Polling pauses when the page is hidden and leaves unchanged lists in place.

- Restore unfinished film and row memos when the page reopens. Clicking
  elsewhere on the page or tabbing out saves the memo.

- Start new sheets with six standard columns. Choose the four-column technical
  proposal form when creating a sheet or exporting a copy for print.
  The four-column ZIP leaves out recordings and saved review data.

- Check joined and continued row numbers in their own specification section.
  Label and verify a list item with the optional row field `item`.

## [0.6.1]

- Keep both memos when two devices give them the same number. This also applies
  to previously saved memos and memos shared as text. Rebuild existing sheets
  to load the fix.

## [0.6.0]

- Open the original PDF from a page mark and highlight the quoted lines.
  Unshared PDFs show only the cut-out. Find missing quotes with `page find-quotes`.
- Build and share sheets without a video. Write memos in the row, or below the
  video when the sheet has one. Save several memos in one fullscreen visit.
- Follow the current video scene in the table by default. Link to supporting
  results from work and proof, with explicit sharing for exported files.
- Show clearer column headings and fold controls. Flag combined ticks and ticks
  that state an intention.
- In fullscreen, the first Escape closes the memo and the second leaves
  fullscreen, in browsers with Keyboard Lock. Ctrl+M closes the memo in every browser.
- Show a small SpecSheet credit on the page and in print.

### Changed

- Lint fails on unknown case fields, including with `--internal`.
- A configured proof column starts folded.
- Build warns about invalid result links and shows them as text. Lint and export
  refuse invalid links in the case. Invalid links in saved edits only warn.
  Export leaves out their files and uses the latest edit for each row.

## [0.5.0]

- Check proof with `proof_check`: each promise needs its tick, its proof and its
  check item. Supporting files are checked by page and SHA-256. Proof can have
  its own column.
- Mark proposal lines that promise nothing with `statements`. The build says how
  many there are.
- Compare Japanese promises, ticks and check items in order with `wording`.
- PDF cut-outs open at paper size on phones and scroll sideways.
- Ctrl+M keeps the video in view, and notes can be written in full screen.
- Click the seek bar to play from that exact time. The hint shows the time and chapter.
- `version diff` leaves out excerpt labels and button text. `page read` names rows
  by their number in the specification.
- Name all wrong column settings in one message.
- The line on how the quotation was checked moves from the page to the build
  output. A red line stays when a part is missing or a clause has no answer.
- Keep row keys and saved records stable for scripts added to your own copy.

## [0.4.0]

Not published separately. These changes are part of 0.5.0.

- Stop a repository build when an excerpted PDF changed since the last build.
  Versions 0.3.0 and 0.3.1 checked this only for standalone sheets.
- `page build` names each excerpt PDF that it uses without a saved reference.
- `version keep` accepts a project folder and keeps its built page. It refuses a
  folder without one.
- The guides give examples that run as pasted.
- Organize the command line by command group. Commands and options are unchanged.

## [0.3.1]

- Pad PDF cut-outs without changing reference boxes, and find quotes on rotated pages in reading order.
- Reuse PDF page text across excerpts to speed up large sheets.
- Stop builds when the saved PDF references are empty or malformed. New source documents can be added.

## [0.3.0]

- Set column order, labels and A4 printing per page or project.
- Show PDF excerpts with page labels, verified source references and optional cut-outs.
- Match PDF quotes across line breaks, open cut-outs over the sheet, and allow
  readable document names and omission of quotes already visible in their cell.
- Align corresponding proposal, implementation and checklist items.
- Require `share: true` before a linked supporting file goes into the ZIP.

## [0.2.0]

- Inventory checks select the newest matching sheet, report scoped checks as partial,
  and can use settlement notes beside a byte-identical build.
- `sheet show-table` displays saved check results and printed version information.
- `page lint` reports a missing version on finished pages with check items.
- `page read` flags implementation claims paired with prototype notes and checks
  for configured wording.
- `version keep --only FILE` keeps selected files, and `version page` writes a
  local HTML history.

## [0.1.2]

First version on PyPI. 0.1.0 and 0.1.1 were tagged but not uploaded.

- PyMuPDF is no longer required. Install `scitex-specsheet[pdf]` to read or check PDF files; HTML sheets against Markdown originals work without it.

## [0.1.0]

First public version.

The former command names `sheet verify`, `sheet check-all`, `sheet new`, and
`page stills` remain callable with their existing options.

### Check

- Two-way check of a sheet against its specification, with pass records bound to the file's hash.
- One-way check of quoted cells.
- Font bullets, and kanji stored under the code of their radical, compare as the sign the reader sees.
- `sheet validate-all` checks every sheet in an inventory in one run.

### Build and read

- Set `SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE` instead of the previous Chromium override.

- A repository keeps its sheet in `.scitex/specsheet/`, linked to its own documents.
- `sheet create` starts a first draft from the original PDF.
- `page build|lint|export|extract-stills` builds, checks and packs a page.
- `page read` gives readability hints, `page look` measures the printed sheet, and `page play` tries the video links in a browser.
- Agreed and proposed requirements stand below their original rows, with an extract of the decided items.
- Optional proof with text, pictures, clips and test counts from JUnit XML.
- `version keep|list|diff|restore|sent` keeps every version of a page on your machine.

### Screen

- Command line and a local web screen, for this computer or one named machine, with an access key.
- Pages and screen in English; Japanese with `"lang": "ja"`.
- Agent skills.
