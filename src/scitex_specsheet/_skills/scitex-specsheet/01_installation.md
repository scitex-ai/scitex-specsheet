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

To run the bundled examples, clone the repository and install from the root of
the checkout. Activate an existing project environment or create one first:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install '.[pdf]'
    scitex-specsheet --version

On Debian or Ubuntu, install `python3-venv` if venv support is missing.

- PDF checks and inspection need Poppler (`pdftotext`, `pdfimages`).
- Reading-sheet commands that validate video need `ffprobe`. Creating the demo
  video and making stills also need `ffmpeg`.
