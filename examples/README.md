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
