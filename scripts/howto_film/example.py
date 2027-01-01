"""Build an invented kiosk sheet and its demonstration movie."""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

FONT = "Noto Sans CJK JP"


def arguments(description, *, still=False, narration=False):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--lang", choices=["en", "ja"], required=True)
    if still:
        parser.add_argument(
            "--still", action="store_true", help="Save a README picture."
        )
    if narration:
        parser.add_argument(
            "--voice-dir",
            type=Path,
            help="Folder with one audio file per step and their durations in list.json.",
        )
    return parser.parse_args()


def check_tools(*, sheet=False):
    commands = {"ffmpeg": "Install FFmpeg.", "fc-list": "Install Fontconfig."}
    if sheet:
        commands["scitex-specsheet"] = "Install SciTeX SpecSheet from this checkout."
    for name, remedy in commands.items():
        if not shutil.which(name):
            raise RuntimeError(f"{name} is missing. {remedy}")
    if importlib.util.find_spec("playwright") is None:
        raise RuntimeError(
            "Playwright is missing. Install scitex-specsheet[play] and Chromium."
        )
    fonts = subprocess.check_output(["fc-list", "--format", "%{family}\n"], text=True)
    if not any(FONT in family.split(",") for family in fonts.splitlines()):
        raise RuntimeError(
            f"The font {FONT} is missing. Install it and refresh Fontconfig."
        )


def launch_chromium(playwright):
    executable = Path(
        os.environ.get("SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE")
        or playwright.chromium.executable_path
    )
    if not executable.is_file():
        raise RuntimeError(
            "Chromium is missing. Run python -m playwright install chromium."
        )
    return playwright.chromium.launch(
        executable_path=executable, args=["--disable-dev-shm-usage"]
    )


def encode(frames, destination, *, speech=()):
    """Turn numbered stills and optional timed speech into a movie."""
    manifest = frames[0][0].parent / "frames.txt"
    manifest.write_text(
        "".join(f"file '{path.name}'\nduration {seconds}\n" for path, seconds in frames)
        + f"file '{frames[-1][0].name}'\n",
        encoding="utf-8",
    )
    duration = sum(seconds for _, seconds in frames)
    command = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "1",
        "-i",
        str(manifest),
    ]
    if speech:
        command.extend(speech_options(speech))
    else:
        command.append("-an")
    command.extend(
        [
            "-t",
            str(duration),
            "-vf",
            "fps=25,format=yuv420p",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-movflags",
            "+faststart",
            str(destination),
        ]
    )
    subprocess.run(command, check=True)


def speech_options(speech):
    inputs = []
    filters = []
    tracks = []
    for index, (path, start) in enumerate(speech, 1):
        inputs.extend(["-i", str(path)])
        track = f"[voice{index}]"
        filters.append(
            f"[{index}:a]aresample=48000,aformat=channel_layouts=mono,"
            f"adelay={round(start * 1000)}:all=1{track}"
        )
        tracks.append(track)
    filters.append(f"{''.join(tracks)}amix=inputs={len(tracks)}:normalize=0,apad[a]")
    return inputs + [
        "-filter_complex_threads",
        "1",
        "-filter_complex",
        ";".join(filters),
        "-map",
        "0:v",
        "-map",
        "[a]",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
    ]


def labels(lang):
    if lang == "ja":
        return {
            "client": "見本図書館",
            "vendor": "見本製作所",
            "project": "受付番号の機械",
            "title": "作り物の例",
            "columns": (
                "仕様書",
                "提案仕様",
                "実装等",
                "技術裏付け等",
                "確認事項",
                "動画",
            ),
            "screen": "お呼びした番号",
            "button": "押してください",
            "ticket": "番号札",
            "offline": "通信なし",
            "recording": "製品を試した録画（作り物）",
        }
    return {
        "client": "Example Library",
        "vendor": "Sample Maker",
        "project": "Queue kiosk",
        "title": "Invented example",
        "columns": (
            "Specification",
            "Proposal",
            "Implementation",
            "Evidence",
            "Confirmation",
            "Video",
        ),
        "screen": "Now serving",
        "button": "Press for a ticket",
        "ticket": "Ticket",
        "offline": "No network",
        "recording": "Recording of the product test (invented)",
    }


def requirements(lang):
    """Specification, proposal points, completed work, evidence, and scene name."""
    if lang == "ja":
        return [
            (
                "受付番号を、5 m 離れて読める大きさで表示すること。",
                ["番号を高さ 80 mm で表示する"],
                ["番号を高さ 80 mm で表示した"],
                "5 m から番号を読めた",
                "番号を表示",
            ),
            (
                "ボタンを押してから 3 秒以内に番号札を出すこと。",
                ["番号札を 3 秒以内に出す", "紙が少ない時に知らせる"],
                ["番号札を 3 秒以内に出した", "紙が少ない時に知らせた"],
                "番号札は 2.1 秒で出た",
                "番号札を出す",
            ),
            (
                "通信が切れても、番号を出し続けること。",
                ["番号を機械の中にも残す"],
                ["番号を機械の中にも残した"],
                "通信なしで番号が残った",
                "通信が切れた時",
            ),
        ]
    return [
        (
            "Show the queue number so that it can be read from 5 metres.",
            ["Show the number 80 mm high"],
            ["Showed the number 80 mm high"],
            "The number was readable from 5 m.",
            "Show the number",
        ),
        (
            "Print a ticket within 3 seconds after the button is pressed.",
            ["Print the ticket within 3 seconds", "Warn the staff when paper runs low"],
            [
                "Printed the ticket within 3 seconds",
                "Warned the staff when paper ran low",
            ],
            "The ticket appeared after 2.1 seconds.",
            "Print a ticket",
        ),
        (
            "Keep giving numbers when the network is down.",
            ["Keep the numbers on the kiosk too"],
            ["Kept the numbers on the kiosk too"],
            "The number stayed on screen with the network off.",
            "Network down",
        ),
    ]


def write_case(src, lang):
    words = labels(lang)
    rows = []
    for number, (spec, proposal, work, evidence, scene) in enumerate(
        requirements(lang), 1
    ):
        ref = f"1.{number}"
        marks = ["x", " "] if number == 2 else ["x"]
        checks = [
            f"{item}ことを確認した"
            if lang == "ja"
            else f"Confirmed: {item[0].lower()}{item[1:]}"
            for item in work
        ]
        rows.append(
            {
                "group": words["project"],
                "ref": ref,
                "source": words["columns"][0],
                "spec": f"{ref} {spec}",
                "proposal_source": words["columns"][1],
                "proposal": proposal,
                "status": "shown",
                "implementation": [
                    f"[{mark}] {item}" for mark, item in zip(marks, work)
                ],
                "proof": {"text": evidence},
                "checks": checks,
                "clips": [
                    {"id": f"scene-{number}", "start": (number - 1) * 4, "title": scene}
                ],
            }
        )

    keys = ("spec", "proposal", "implementation", "proof", "checks", "video")
    case = {
        "lang": lang,
        **{key: words[key] for key in ("client", "vendor", "project", "title")},
        "date": "2030-01-01",
        "version": "version v1.0 2030-01-01 09:00",
        "video": "product.mp4",
        "draft": False,
        "spec_text": "spec.md",
        "proposal_text": "proposal.md",
        "proof_check": {"ticks_only": True},
        "columns": [
            {"key": key, "label": label, "print": key != "video"}
            for key, label in zip(keys, words["columns"])
        ],
        "rows": rows,
        "chapters": [
            {key: row["clips"][0][key] for key in ("start", "title")} for row in rows
        ],
    }
    (src / "case.json").write_text(
        json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (src / "spec.md").write_text(
        "\n".join(row["spec"] for row in rows) + "\n", encoding="utf-8"
    )
    (src / "proposal.md").write_text(
        "\n".join(point for row in rows for point in row["proposal"]) + "\n",
        encoding="utf-8",
    )


KIOSK_STYLE = """
<style>
* { box-sizing: border-box }
body { margin: 0; background: #f6e7c8; color: #3a2a10; font: 24px 'Noto Sans CJK JP', sans-serif }
main { background: #8a5a1e; color: white; width: 360px; margin: 42px auto; border-radius: 22px;
       padding: 26px; text-align: center }
section { background: #fffdf7; color: #3a2a10; border-radius: 12px; padding: 18px }
strong { display: block; font-size: 100px; line-height: 1.25 }
button { font: inherit; font-weight: bold; border: 0; background: #e0a030; border-radius: 32px;
         margin: 24px auto; padding: 10px 25px }
button.pressed { background: white }
aside { position: absolute; top: 30px; right: 26px; border: 3px solid #b3261e;
        padding: 8px 16px; background: white; color: #b3261e }
footer { position: absolute; bottom: 0; width: 100%; background: #8a5a1e; color: white; padding: 8px 16px }
</style>
"""


def kiosk(words, number, *, pressed=False, ticket=False, offline=False):
    paper = f"<section>{words['ticket']} {number + 1}</section>" if ticket else ""
    network = f"<aside>{words['offline']}</aside>" if offline else ""
    button = "pressed" if pressed else ""
    return (
        f"{KIOSK_STYLE}<main><section>{words['screen']}<strong>{number}</strong></section>"
        f'<button class="{button}">{words["button"]}</button>{paper}</main>'
        f"{network}<footer>{words['recording']}</footer>"
    )


def record_kiosk(page, src, lang):
    words = labels(lang)
    scenes = [
        (kiosk(words, 22), 1.5),
        (kiosk(words, 23), 2.5),
        (kiosk(words, 23, pressed=True), 0.6),
        (kiosk(words, 23, ticket=True), 3.4),
        (kiosk(words, 24, offline=True), 1.5),
        (kiosk(words, 25, offline=True), 2.5),
    ]
    with TemporaryDirectory(prefix="product-", dir=src) as folder:
        workspace = Path(folder)
        frames = []
        for index, (markup, seconds) in enumerate(scenes):
            image = workspace / f"{index:02}.png"
            page.set_content(markup)
            page.evaluate("document.fonts.ready")
            page.screenshot(path=image)
            frames.append((image, seconds))
        movie = workspace / "product.mp4"
        encode(frames, movie)
        movie.replace(src / movie.name)


def make_sheet(args):
    from playwright.sync_api import sync_playwright

    folder = args.output_dir.resolve() / args.lang
    src = folder / "src"
    src.mkdir(parents=True, exist_ok=True)
    write_case(src, args.lang)
    with sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page(viewport={"width": 960, "height": 540})
        record_kiosk(page, src, args.lang)
        subprocess.run(["scitex-specsheet", "page", "build", str(folder)], check=True)
        if args.still:
            viewer = browser.new_page(viewport={"width": 1_500, "height": 940})
            viewer.goto((folder / "index.html").as_uri())
            viewer.locator(".sheetCredit").wait_for()
            viewer.evaluate("document.fonts.ready")
            viewer.screenshot(
                path=args.output_dir / f"howto_{args.lang}.png", full_page=True
            )
        browser.close()


def main():
    args = arguments(__doc__, still=True)
    try:
        check_tools(sheet=True)
        make_sheet(args)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"Cannot make the example: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
