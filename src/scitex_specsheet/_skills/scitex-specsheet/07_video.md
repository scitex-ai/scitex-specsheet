---
description: |
  [TOPIC] Video
  [DETAILS] How the chaptered video beside a sheet is made.
tags: [scitex-specsheet-video]
---

# The video

Give SpecSheet a finished MP4. It plays the video beside the sheet and
lets readers jump to clips and chapters. Use `page extract-stills FOLDER`
to make one still per clip for print. Film editing, narration, and checks
of the finished film's sound and picture require other tools.

Put the MP4 with the case files. Set `video` to its name and list chapter
and clip starts in seconds. See the [case example](06_case-file.md) for a
complete sheet and the README's video demo for a two-chapter example.

## Add a finished film

Put `film.mp4` and `chapters.json` in the same folder. The JSON file is a
list of chapters with a unique `title`, a `start` in seconds, and an optional
sheet row `ref`. The first chapter starts at zero.

```sh
scitex-specsheet page add-film film/built reading-sheet --row 'Show the receipt=1.2'
scitex-specsheet page build reading-sheet
scitex-specsheet page lint reading-sheet
scitex-specsheet page play reading-sheet
```

A chapter with a matching `ref` links to that row. Use `--row 'TITLE=REF'`
to assign or override a link. Repeat the option for more chapters. Unassigned
chapters stay in the playlist. At least one chapter must link to a row.
Use `--dry-run` to check chapter mappings first.

The command updates the source case and main video. It keeps the main
video's existing filename, or uses `film.mp4` on a sheet with no main video.
Keep that name later so video memos still find it. The command leaves
memo and check records and supplemental videos alone. Give the sheet its
new version in `case.json` before rebuilding.

## Playback check

Install the `play` extra with `python -m pip install '.[play]'` from the
checkout, or `python -m pip install 'scitex-specsheet[play]'` for the
published package. Make `ffmpeg` and `ffprobe` available on `PATH`. Install
Chromium with `playwright install chromium`, or set
`SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE` to the path to an existing Chromium binary.

After `page build FOLDER` succeeds, run `scitex-specsheet page play FOLDER`
with the same folder. If you set `columns`, include `implementation` for
the clip links and `video` for the player. The check opens the sheet offline in Chromium at 1440 px and
390 px, checks each clip and chapter seek, and rejects page errors, network
requests, overflow, and black intervals longer than one second.
