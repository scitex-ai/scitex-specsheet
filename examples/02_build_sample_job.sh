#!/usr/bin/env bash
# An invented repository with a reading sheet: copy it, make a stand-in video, build the page.
# Usage: bash examples/02_build_sample_job.sh [OUTPUT_FOLDER]
set -eu
if ! command -v scitex-specsheet >/dev/null; then
    echo "Install scitex-specsheet from the checkout before running this example." >&2
    exit 127
fi
for tool in ffmpeg ffprobe pdftotext pdfimages; do
    if ! command -v "$tool" >/dev/null; then
        echo "Missing $tool. Install FFmpeg (ffmpeg, ffprobe) and Poppler (pdftotext, pdfimages)." >&2
        exit 127
    fi
done
here=$(cd "$(dirname "$0")" && pwd)
if (( $# > 1 )) || [[ ${1-} == "" && $# -eq 1 ]]; then
    echo "Usage: bash examples/02_build_sample_job.sh [OUTPUT_FOLDER]" >&2
    exit 2
fi
if (( $# )); then
    out=$1
    [[ "$out" == /* ]] || out="$PWD/$out"
else
    work=$(mktemp -d)
    out="$work/my-project"
fi
shopt -s dotglob nullglob
existing=("$out"/*)
if [[ -L "$out" || ( -e "$out" && ! -d "$out" ) || ${#existing[@]} -gt 0 ]]; then
    printf 'Output path %s is not an empty folder. Choose a fresh folder or omit OUTPUT_FOLDER.\n' "$out" >&2
    exit 1
fi
mkdir -p -- "$out"
mkdir -- "$out/demo"
# Copy the invented legacy project so the example exercises the import.
cp -Rf -- "$here/sample_project/." "$out/"
printf 'Sample project: %s\n' "$out"
# Stand-in for a screen recording: 3 s of the display, then 3 s of the printed slip.
# The words are drawn only where a Japanese font and ffmpeg's drawtext are there.
font=$(fc-match -f '%{file}' ':lang=ja' 2>/dev/null || true)
screen() { # colour, words
    if [ -n "$font" ] && ffmpeg -hide_banner -filters 2>/dev/null | grep -q ' drawtext '; then
        printf "color=c=%s:s=640x360:d=3,drawtext=fontfile=%s:text='%s':fontcolor=white:fontsize=52:x=(w-tw)/2:y=(h-th)/2" "$1" "$font" "$2"
    else
        printf 'color=c=%s:s=640x360:d=3' "$1"
    fi
}
ffmpeg -nostdin -n -loglevel error \
    -f lavfi -i "$(screen steelblue '受付番号  12')" \
    -f lavfi -i "$(screen seagreen '印刷した紙：12 番')" \
    -filter_complex concat=n=2:v=1:a=0 -pix_fmt yuv420p -c:v libx264 "$out/demo/demo.mp4"
scitex-specsheet page build "$out"
scitex-specsheet page lint "$out"
echo "Open the index.html path above or follow the viewer steps in the checkout README."
