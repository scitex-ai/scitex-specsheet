# Examples

`bash examples/01_verify_sheet.sh` checks an invented sheet with one changed word.
The script succeeds when the verifier reports that intentional difference.

`bash examples/02_build_sample_job.sh` needs FFmpeg (`ffmpeg`, `ffprobe`)
and Poppler (`pdftotext`, `pdfimages`). It copies an invented repository, makes
`demo/demo.mp4`, and builds the page in the copy under `.scitex/specsheet/page/`.
It also adds a link to the library.
The script prints the temporary project path. Pass a new or empty folder as
the first argument to choose where it goes. Open the sample with
`scitex-specsheet gui serve` and the
[first-visit access key](../README.md#quick-start). You can also open the
`index.html` path printed by the build directly in a browser.

## Reading sheet and technical proposal

The invented queue display has twelve requirements, a source PDF, a separate
response PDF, diagrams, checks and a chapter for each row. Run from the
checkout with FFmpeg and Poppler installed.

```bash
python -m pip install -e '.[excerpts]' scitex scitex-session
python examples/04_tender_reading_sheet.py --folder /tmp/queue-reading-example
```

Open `index.html` to read the six-column sheet with its recording. Extract
`proposal.zip` and open its `index.html` for the four-column copy. Print that
copy on A4 landscape. Use a new output folder each time.
