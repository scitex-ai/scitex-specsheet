# scitex-specsheet

<p align="center"><a href="https://scitex.ai"><img src="https://raw.githubusercontent.com/scitex-ai/scitex-specsheet/main/docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="80"></a></p>

<p align="center"><b>Check that a sheet quotes its specification completely and word for word.</b></p>

<p align="center"><a href="#installed-guides">Documentation</a> · <a href="#installation">Installation</a></p>

<!-- scitex-badges:start -->
<p align="center">
  <a href="https://pypi.org/project/scitex-specsheet/"><img src="https://img.shields.io/pypi/v/scitex-specsheet?label=pypi" alt="pypi"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="python"></a>
  <a href="#installed-guides"><img src="https://img.shields.io/badge/docs-included-blue" alt="docs"></a>
</p>
<p align="center">
  <a href="https://github.com/scitex-ai/scitex-specsheet/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-specsheet/ci.yml?branch=main&amp;label=tests" alt="tests"></a>
  <a href="https://codecov.io/gh/scitex-ai/scitex-specsheet"><img src="https://img.shields.io/codecov/c/github/scitex-ai/scitex-specsheet/main?label=cov" alt="cov"></a>
</p>
<!-- scitex-badges:end -->

## Problem and Solution

| Problem | Solution |
| --- | --- |
| A reading sheet can omit a clause or change its wording. | Compare it with the original and report discrepancies. |
| Files can change after someone checks them. | Tie each saved pass to the files that were checked. |
| It can be hard to match a demonstration to a clause. | Open the reading sheet beside its video and jump to the relevant chapter. |

## How-to films

The tour shows how to check a row, jump to its recording, and share ticks and memos.

[Watch in English](https://raw.githubusercontent.com/scitex-ai/scitex-specsheet/main/docs/howto_en.mp4) · [日本語で見る](https://raw.githubusercontent.com/scitex-ai/scitex-specsheet/main/docs/howto_ja.mp4)

![An example reading sheet with the specification, proposal, evidence, implementation, and confirmation columns](https://raw.githubusercontent.com/scitex-ai/scitex-specsheet/main/docs/howto_sheet.png)

[Record the tour in English or Japanese](https://github.com/scitex-ai/scitex-specsheet/tree/main/scripts/howto_film).

<details>
<summary>English voice credits</summary>

Voice: synthesized with Kokoro-82M (Apache License 2.0).<br>
Part of its training audio:<br>
Koniwa "tnc" (Television Nishinippon Corporation, CC BY 3.0),<br>
The SIWIS French Speech Synthesis Database (CC BY 4.0).

<https://huggingface.co/hexgrad/Kokoro-82M><br>
<https://github.com/koniwa/koniwa><br>
<https://creativecommons.org/licenses/by/3.0/><br>
<https://hdl.handle.net/10283/2353><br>
<https://creativecommons.org/licenses/by/4.0/>

</details>

<details>
<summary>日本語版の音声クレジット</summary>

音声：Kokoro-82M（Apache License 2.0）による合成音声<br>
学習に使われた音声の一部：<br>
Koniwa「tnc」（テレビ西日本、CC BY 3.0）<br>
The SIWIS French Speech Synthesis Database（CC BY 4.0）

<https://huggingface.co/hexgrad/Kokoro-82M><br>
<https://github.com/koniwa/koniwa><br>
<https://creativecommons.org/licenses/by/3.0/><br>
<https://hdl.handle.net/10283/2353><br>
<https://creativecommons.org/licenses/by/4.0/>

</details>

## Quick Start

### Verify a sheet and check its saved pass

After installation, paste this into a Bash terminal. It uses an invented
specification and keeps the files and saved pass in a temporary directory.

```bash
work=$(mktemp -d)
printf '1. The kiosk shall print a receipt.\n' > "$work/spec.md"
cat > "$work/sheet.html" <<'HTML'
<p>version v1.0 2030-01-01 09:00</p>
<div class="columns"><div>Specification</div></div>
<article><div>1. The kiosk shall print a receipt.</div></article>
HTML
SCITEX_SPECSHEET_TITLES= SCITEX_SPECSHEET_DIR="$work/state" scitex-specsheet sheet validate "$work/sheet.html" "$work/spec.md"
SCITEX_SPECSHEET_TITLES= SCITEX_SPECSHEET_DIR="$work/state" scitex-specsheet sheet status "$work/sheet.html"
```

Both commands print `PASS`. If you used `--quotes-only` or `--from`,
`sheet status` also reports the scope of the pass. Full HTML (`.html`) verification uses the
`class="columns"` heading and the first `div` of each `article`, as shown
above. For an ordinary HTML table with a `Specification` header, use
`sheet validate --quotes-only` to check individual quotes. For a PDF original,
install Poppler and pass the PDF in place of the Markdown (`.md`) file.

Get the [release checkout](#get-the-examples) and run
`bash examples/01_verify_sheet.sh` from its root to see a single
intentional word change reported as a failure. The script exits successfully
when it finds that change.

### Open a reading sheet beside its video

With FFmpeg and Poppler installed, run these commands from the release checkout.
They use a fresh library so the sample opens by itself.

```bash
demo=$(mktemp -d)
SCITEX_SPECSHEET_DIR="$demo/specsheet" bash examples/02_build_sample_job.sh "$demo/sample"
printf 'Access-key file: %s\n' "${SCITEX_SPECSHEET_KEY_FILE:-$demo/specsheet/access.key}"
SCITEX_SPECSHEET_DIR="$demo/specsheet" scitex-specsheet gui serve "$demo/specsheet/library"
```

After the server starts, read the printed access-key file from another
terminal. Replace `KEY` in `http://127.0.0.1:8052/?key=KEY` with its value
and open the link in your browser. The browser remembers access. The sample sheet
is in Japanese because its `case.json` sets `"lang": "ja"`. Click a clip to
play the demonstration, and press Ctrl+C in the server terminal when done.

The sample script runs `page lint` on the generated reading sheet. Use
`page lint FOLDER` to check the generated page and its quotes after your own
`page build FOLDER`. Proof can show test counts and dates from JUnit XML.
Use `page play FOLDER` to exercise clip and chapter links offline. Read
`scitex-specsheet dev skills get 07_video.md` for browser setup.
Add a finished `film.mp4` and `chapters.json` with
`scitex-specsheet page add-film film/built FOLDER --row 'Demo=1.2'`.
Then rebuild and run `page lint` and `page play`.
Use `sheet create FOLDER ORIGINAL.pdf` to create a
verified first draft with unanswered rows from a readable original PDF.
Add `--source-kind specification` or `--source-kind notice` to name the source.
The draft and command output list PDF pages that still need a human check.
Use `page read FOLDER` for readability hints, or `--strict` to fail on them. Set `check_items.ending` in the project
configuration to have `page lint` pair proposal sentences with their check items
and check the finished page's version. `page read` flags prototype notes beside
implementation claims and checks wording configured in `readability.forbidden_words`.
Use `sheet validate-all` to check the local inventory and `--last` to read
the report. Inventory entries can select the latest matching filename or
request a partial check. Use `sheet show-table --json` to read saved results without
rechecking. Use `version keep` to retain local page versions, `version page`
to write an HTML history, and `version restore` to recreate a snapshot in a
fresh folder. Use `page look`
to check actual printed letter sizes and the paper and screen layout.

For the CLI reference and project layout, see [Installed guides](#installed-guides).

### Choose columns and show where a quote comes from

Set column order, headings and print choices in `case.json` or the project
config. A4 landscape print lists folded and omitted columns. PDF excerpts
show the original words and page number, with a cut-out only for sources
marked for it.

With `scitex-specsheet[excerpts]` installed, run
`bash examples/03_columns_and_excerpts.sh ./column-example` from the checkout
and open the HTML path it prints. The example makes its own PDF.

## Installation

Use Python 3.10 or later.

- Released versions: `python -m pip install 'scitex-specsheet[pdf]'`. Without `[pdf]` it
  works on HTML sheets and Markdown originals, not on PDF files. For the video
  playback check, use `python -m pip install 'scitex-specsheet[play]'` or
  `python -m pip install 'scitex-specsheet[all]'`. Read
  `scitex-specsheet dev skills get 07_video.md` for browser and media setup.
- Latest source: `python -m pip install 'scitex-specsheet[pdf] @ git+https://github.com/scitex-ai/scitex-specsheet.git'`.

### Get the examples

The examples are in the Git repository. In Bash on Linux, macOS, or WSL,
install the release with all features in a fresh environment, then clone its tag.
Run the example scripts from that checkout root.

```bash
python3 -m venv specsheet-env
source specsheet-env/bin/activate
python -m pip install 'scitex-specsheet[all]'
release=$(scitex-specsheet --version | awk '{print $NF}')
git clone --depth 1 --branch "v$release" https://github.com/scitex-ai/scitex-specsheet.git
cd scitex-specsheet
```

If you already have the release with `[all]` installed, start at `release=...`.
`[all]` includes `[pdf]`, `[excerpts]` and `[play]`. If system Python
cannot create a virtual environment, install its venv support, for example
`python3-venv` on Debian or Ubuntu.

PDF inspection and PDF source checks use Poppler (`pdftotext`, `pdfimages`).
Reading-sheet commands that validate a video need `ffprobe`. The video example,
`page extract-stills`, and `page play` also use `ffmpeg`.

### Installed guides

The wheel includes the guides for your installed version. To read the newest ones
before installing, open them [on GitHub](https://github.com/scitex-ai/scitex-specsheet/blob/main/src/scitex_specsheet/_skills/scitex-specsheet/SKILL.md).

```bash
scitex-specsheet dev skills list
scitex-specsheet dev skills get 04_cli-reference.md
scitex-specsheet dev skills install specsheet-guides
```

The last command copies the guides to a new folder. Open `specsheet-guides/SKILL.md`
for the index, or use `dev skills get FILENAME` to read one in the terminal.

## Architecture

```mermaid
flowchart LR
  O[original specification] --> R[source.py: read]
  S[sheet] --> V[verify.py: compare]
  R --> V
  V --> P[pass or findings, bound to the file hash]
```

<sub><b>Figure 1.</b> How the sheet and its original are compared.</sub>

`source.py` reads the original (text layer, table columns, page numbers,
pictures). `verify.py` compares it with the sheet and records the result under
the hash of the checked file, so an edited file has no pass.

A pass compares characters with spaces removed. HTML checks skip markup
marked `hidden` and preserve numeric superscripts and subscripts. Recheck
HTML passes saved before the visible-text fix. Full PDF checks compare small
text too, with page and clause references set aside as labels. PDF checks
reject text that the PDF reader identifies as unpainted or fully transparent
in the specification column.
Recheck PDF passes saved before these changes. CSS-dependent visibility, text
drawn as outlines, and ink covered by other shapes require visual review.

## Four Interfaces

| Interface | Entry |
|---|---|
| Python | `scitex_specsheet.verify_sheet`, `verify_quotes`, `why_not` |
| Command line | `scitex-specsheet <noun> <verb>` |
| Skills | `scitex-specsheet dev skills list` |
| Web | `scitex-specsheet gui serve` for reading sheets and checking uploads. The upload check can also be mounted from `scitex_specsheet._django`. |

<sub><b>Table 1.</b> SpecSheet entry points.</sub>

A repository keeps its case, source links, generated page, and notes in
`.scitex/specsheet/`. Successful builds add a link to the library under
`~/.scitex/specsheet/`, alongside verification records and the access key.
Use English names for files and link aliases.
The screen listens on loopback by default.

Built pages and the screen are in English; `"lang": "ja"` in `case.json` gives a
Japanese page.

To open it from another machine of yours, name one address to listen on and
the machines that may connect. Only this app's pages are served.

```bash
scitex-specsheet sheet add path/to/sheet --name sample-sheet
scitex-specsheet gui serve --host 192.168.1.10 --client 192.168.1.20
```

The screen is English with a switch to Japanese (the SciTeX language cookie). A
sheet keeps the language of its `case.json`. On the served screen the name box
starts with your git `user.name`, or your account name; a reader on another
machine types their own.

## Environment Variables

| Name | Meaning |
|---|---|
| `SCITEX_SPECSHEET_DIR` | SpecSheet home for the library index, verification records and access key (default `~/.scitex/specsheet`) |
| `SCITEX_SPECSHEET_TITLES` | Regular expression for the title of the quoted column |
| `SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE` | Optional path to an existing Chromium executable for browser checks |

<sub><b>Table 2.</b> Settings for storage, verification and browser checks.</sub>

## SciTeX Ecosystem

```mermaid
flowchart LR
  SDK[SciTeX SDK] -->|App shell and shared controls| SpecSheet[SciTeX SpecSheet]
```

<sub><b>Figure 2.</b> The SDK provides the web app shell and shared controls.</sub>

## Part of SciTeX

scitex-specsheet is part of [SciTeX](https://scitex.ai).

Licensed under AGPL-3.0-only. Contributions: see [CONTRIBUTING.md](https://github.com/scitex-ai/scitex-specsheet/blob/main/CONTRIBUTING.md).

>Four Freedoms for Research
>
>0. The freedom to **run** your research anywhere — your machine, your terms.
>1. The freedom to **study** how every step works — from raw data to final manuscript.
>2. The freedom to **redistribute** your workflows, not just your papers.
>3. The freedom to **modify** any module and share improvements with the community.
>
>AGPL-3.0 — because we believe research infrastructure deserves the same freedoms as the software it runs on.

<p align="center"><a href="https://scitex.ai"><img src="https://raw.githubusercontent.com/scitex-ai/scitex-specsheet/main/docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="40"></a></p>
