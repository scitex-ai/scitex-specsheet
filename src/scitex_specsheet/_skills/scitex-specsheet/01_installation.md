---
description: |
  [TOPIC] Installation
  [DETAILS] Install from a checkout and what the machine needs.
tags: [scitex-specsheet-installation]
---

# Installation

Install from a checkout with Python 3.10 or later. Use an existing
project environment or create one first:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install .
    scitex-specsheet --version

On Debian or Ubuntu, install `python3-venv` if venv support is missing.

- PDF checks and inspection need Poppler (`pdftotext`, `pdfimages`).
- Reading-sheet commands that validate video need `ffprobe`. Creating the demo
  video and making stills also need `ffmpeg`.
