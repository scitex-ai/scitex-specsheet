---
description: |
  [TOPIC] Quick start
  [DETAILS] Check a sheet against its specification and read it on screen.
tags: [scitex-specsheet-quick-start]
---

# Quick start

The package README includes a small HTML sheet and Markdown original you
can create by pasting one shell block. Run `sheet validate` to record a pass
and `sheet status` with the same SpecSheet home to check it. Full HTML
(`.html`) verification uses the `class="columns"` heading and `article`
rows shown in the README. For an ordinary HTML table, `--quotes-only`
checks individual quotes.

Get the matching release checkout as shown under **Get the examples** in the
README. Run `bash examples/01_verify_sheet.sh` from its root to see an
intentional word mismatch. For your own files, run
`scitex-specsheet sheet validate SHEET ORIGINAL`.
Exit 0 means PASS. Exit 1 means findings or an error that prevented checking.

For the reading-sheet demo, install FFmpeg and Poppler and run this from the checkout:

```bash
demo=$(mktemp -d)
SCITEX_SPECSHEET_DIR="$demo/specsheet" bash examples/02_build_sample_job.sh "$demo/sample"
printf 'Access-key file: %s\n' "${SCITEX_SPECSHEET_KEY_FILE:-$demo/specsheet/access.key}"
SCITEX_SPECSHEET_DIR="$demo/specsheet" scitex-specsheet gui serve "$demo/specsheet/library"
```

After the server starts, read the printed access-key file from another
terminal. On the first visit, replace `KEY` in `http://127.0.0.1:8052/?key=KEY` with the
value from that file. The browser remembers access. The sample sheet is in
Japanese. Click a clip to play its video. Press Ctrl+C in the server terminal
to stop the viewer.

The sample script runs `page lint` to check its generated reading sheet.

To open an existing offline reading sheet, pass the directory with its
`index.html` and `src/` to `scitex-specsheet gui serve FOLDER`.
