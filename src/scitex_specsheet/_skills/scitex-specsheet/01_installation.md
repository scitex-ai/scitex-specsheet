---
description: |
  [TOPIC] Installation
  [DETAILS] Install a release, the latest source, or a checkout for the examples.
tags: [scitex-specsheet-installation]
---

# Installation

Use Python 3.10 or later.

- Released versions: `python -m pip install 'scitex-specsheet[pdf]'`. Without `[pdf]` it
  works on HTML sheets and Markdown originals, not on PDF files. For the video
  playback check, use `python -m pip install 'scitex-specsheet[play]'` or
  `python -m pip install 'scitex-specsheet[all]'`. See the
  [playback setup](07_video.md#playback-check) for the browser and media tools.
- Latest source: `python -m pip install 'scitex-specsheet[pdf] @ git+https://github.com/scitex-ai/scitex-specsheet.git'`.

The example scripts are in Git. To get the checkout for your installed release,
run the README's **Get the examples** commands. The `[all]` extra covers the
PDF and excerpt examples and adds the playback check. Run the scripts from the
checkout root with the release environment active.

On Debian or Ubuntu, install `python3-venv` if venv support is missing.

- PDF checks and inspection need Poppler (`pdftotext`, `pdfimages`).
- Reading-sheet commands that validate video need `ffprobe`. Creating the demo
  video and making stills also need `ffmpeg`.

Run `scitex-specsheet dev skills list` to find the guides in the installed
package. Read one with `scitex-specsheet dev skills get 02_quick-start.md`,
or copy them to a new folder with
`scitex-specsheet dev skills install specsheet-guides`.
