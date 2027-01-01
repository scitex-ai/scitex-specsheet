---
description: |
  [TOPIC] Proof and proposal checks
  [DETAILS] Proof entries, test results, and matching checks to promises.
tags: [scitex-specsheet-proof-and-checks]
---

# Proof and proposal checks

A configured proof or capability column starts folded unless a row has
only that evidence. Set `"capability_open": true` to start them open.
A column's own `"folded": true` or `false` overrides the case setting.

These entries go in the [case file](06_case-file.md).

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
CSV and TXT proof files open in a new tab with their file name and no preview.
Put them in `src/` as UTF-8 or CP932 and set `"share": true` for each file
under `documents` before exporting. Lint and export check their wording
against the same rules as the page. Export keeps the original bytes.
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

## Links to results

Use `[Read the result](src/report.pdf)` in work or proof. HTTPS links also
work. The words appear in the sheet and in print. Use a real file directly
in `src/`. For export, set `"share": true` for that file in `documents`.
An HTML result must be self-contained. Embed its assets in the file and
keep its wording suitable for sharing. A new local link in a browser edit
becomes clickable after you save the shared records and rebuild the page.
