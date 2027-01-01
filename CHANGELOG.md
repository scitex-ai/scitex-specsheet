# Changelog

## [0.5.0]

- Require proof for plain proposals and ticked rows, and reject unknown marks, invalid dashes and pending proof for completed work.
- Match proof to proposal and implementation points, check supporting files,
  and show proof in an optional column.
- Keep excerpt labels and button text out of version diffs.
- Show readable PDF cut-outs below the row on screen and in print when configured.
- Keep the video in view with Ctrl+M and allow notes in full screen.
- Keep proposal statements visible, check Japanese tick wording, and report
  column settings together.

- Keep PDF list markers out of cell matching, label proof sources, and use row references in readability hints.

- Open cut-outs at paper size on phones, with sideways scrolling for wide pictures.

- Keep row keys on repeated clips, allow a local storage notice, and omit repeated Proof headings in the proof column.

## [0.4.0]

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
