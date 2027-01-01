# Record the SpecSheet tour

Use a release checkout and install this package with its browser extra.
The scripts need FFmpeg, Playwright with Chromium, Fontconfig, and the
**Noto Sans CJK JP** font for captions in both languages.

```sh
python -m pip install '.[play]'
python -m playwright install chromium
python scripts/howto_film/example.py --lang en --output-dir demo --still
python scripts/howto_film/howto.py --lang en --output-dir demo
python scripts/howto_film/example.py --lang ja --output-dir demo
python scripts/howto_film/howto.py --lang ja --output-dir demo
```

The invented kiosk sheets are in `demo/en` and `demo/ja`. The picture for
the README is `demo/howto_en.png`. The films are `demo/howto_en.mp4` and
`demo/howto_ja.mp4`. A failed recording leaves the previous film in place.

## Add narration

`narration.json` contains the 12 captions, the English and Japanese narration,
and the Japanese pronunciation table. Record one sound file for each step
in the chosen language. In that language's audio folder, save `list.json` as
a JSON array of 12 pairs. Each pair holds a filename relative to the folder
and its measured duration in seconds, for example `["01.wav", 3.42]`.
Keep the files in step order.

```sh
python scripts/howto_film/howto.py --lang en --output-dir demo --voice-dir english-audio
python scripts/howto_film/howto.py --lang ja --output-dir demo --voice-dir japanese-audio
```

With no `--voice-dir`, the script prints a notice and makes a silent film.
With narration, the film ends with its voice credits.
