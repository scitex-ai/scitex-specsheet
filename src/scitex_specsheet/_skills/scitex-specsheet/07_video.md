---
description: |
  [TOPIC] Video
  [DETAILS] How the chaptered video beside a sheet is made.
tags: [scitex-specsheet-video]
---

# The video

**Not in this package yet:** the film maker, the narration, the film checks and
the playback test. This package plays a finished MP4 inside a sheet and serves
byte ranges, so chapter links can seek. What follows is the method.

## Input: `film.json` (invented)

```json
{
  "note": "Sample data",
  "case": "../page/src/case.json",
  "chapters": [
    {"title": "番号を取る", "row": 1, "ref": "1.1", "scenes": [
      {"video": "recordings/take.webm", "from": 3, "to": 12,
       "say": "ボタンを押すと、番号が表示されます。"}
    ]}
  ]
}
```

- Paths start at `film.json`.
- With `case`, every chapter needs `row`, and chapters follow the row order.
- A scene has exactly one of `video`, `image`, `steps` (2 to 6 pictures of one size,
  appearing in turn) or `card` (icons with names).
- `say` is both narration and subtitle: 44 characters at most.
- A number of two or more digits in `say` needs `source`, an existing evidence file.
- `speed` is 1 to 8; faster playback is shown on screen.
- Cropping and zooming are refused: the whole screen is always shown.

## Steps

1. Record the real product being operated. Decide the expected result first.
2. `readings`: list how each sentence will be spoken. Doubtful readings stop the
   build until corrected in `read`.
3. `stills`: draw one picture per scene and look at them.
4. `build`: narrate, join and check.
5. Look at `edges.png`, the first and last picture of each scene, for frames from a
   neighbouring scene.
6. Copy the film to `page/src/`, and the times from `chapters.json` into `case.json`.

## Narration and timing

- Speech is synthesized locally, in Japanese. `language` changes only the closing
  credit, not the voice.
- Speech is adjusted towards 430 morae a minute.
- Each chapter opens with a 1-second title and two soft notes.
- A scene has 0.3 s before the voice and 0.5 s after, and lasts at least 2.5 s. A
  longer recording extends it; a shorter one holds its last picture.
- A jump of 2 s or more between consecutive scenes of one recording is stated on
  screen.
- A 4-second card at the end credits the voice.

Output: `film.mp4`, `film.srt`, `chapters.json`, `readings.txt`, `pace.json`,
`credit.txt`, `edges.png`.

## Checks on the finished film

- 1920×1080, 25 frames a second, audio present and equal left and right.
- Loudness −18 LUFS ± 2; pace within 5 %.
- No picture unchanged for 7 s; no dark stretch of 2 s.
- Chapter names and total length match `chapters.json`; the credit is present.

A separate playback test opens the page offline at 1440 and 390 px, follows every
time link and chapter, and rejects black intervals longer than one second.

These checks do not judge whether a scene proves its clause. A person must.

## Playback check

Install the `play` extra with `python -m pip install '.[play]'` from the
checkout, or `python -m pip install 'scitex-specsheet[play]'` for the
published package. Make `ffmpeg` and `ffprobe` available on `PATH`. Install
Chromium with `playwright install chromium`, or set
`SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE` to the path to an existing Chromium binary.

After `page build FOLDER` succeeds, run `scitex-specsheet page play FOLDER`
with the same folder. It opens the sheet offline in Chromium at 1440 px and
390 px, checks each clip and chapter seek, and rejects page errors, network
requests, overflow, and black intervals longer than one second.
