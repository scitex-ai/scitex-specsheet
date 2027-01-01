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
