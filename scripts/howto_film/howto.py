"""Record the bilingual, captioned tour of the example sheet."""

import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from example import arguments, check_tools, encode, launch_chromium

STORYBOARD = json.loads(
    Path(__file__).with_name("narration.json").read_text(encoding="utf-8")
)
CAPTIONS = STORYBOARD["captions"]

FRAME = """
<!doctype html>
<html lang="{lang}">
<meta charset="utf-8">
<style>
* {{ box-sizing: border-box }}
body {{ margin: 0; background: #dce6ee; color: #142f49; font: 28px 'Noto Sans CJK JP', sans-serif }}
header {{ display: flex; align-items: center; width: 1500px; height: 106px; margin: 0 auto;
          font-weight: 700; font-size: 30px }}
iframe {{ display: block; width: 1500px; height: 770px; margin: auto; background: white;
          border: 0; border-radius: 12px; box-shadow: 0 6px 26px #142f4955 }}
#card:not([hidden]) {{ position: absolute; inset: 0; display: grid; align-content: center;
    justify-content: center; gap: 18px; padding: 65px 120px; background: #f4f8fc;
    line-height: 1.45; text-align: center }}
#card p {{ margin: 0 }}
#card code {{ display: block; margin: 8px 0 22px; padding: 12px; color: white;
    background: #142f49; border-radius: 8px; font-size: 24px }}
#card.credit {{ gap: 10px; font-size: 24px }}
#card.credit p:nth-child(n+5) {{ font-size: 21px }}
#focus {{ position: absolute; pointer-events: none; border-radius: 8px; border: 4px solid #bc5b0a }}
</style>
<header id="caption"></header>
<iframe src="{sheet}" title="SciTeX SpecSheet"></iframe>
<div id="focus" hidden></div>
<section id="card" hidden></section>
</html>
"""


class Tour:
    """Capture a caption and the corresponding step in the viewer."""

    def __init__(self, page, folder, lang, voice):
        self.page = page
        self.folder = folder
        self.lang = lang
        self.frames = []
        self.starts = []
        self.voice = voice
        self.viewer = page.frame_locator("iframe")

    def finish_sentence(self):
        if not self.voice or not self.starts:
            return
        end = self.starts[-1] + 0.35 + self.voice[len(self.starts) - 1][1] + 0.55
        path, seconds = self.frames[-1]
        self.frames[-1] = (path, seconds + max(0, end - self.elapsed()))

    def elapsed(self):
        return sum(seconds for _, seconds in self.frames)

    def caption(self, index):
        self.finish_sentence()
        if index != len(self.starts):
            raise RuntimeError(f"Unexpected caption step {index + 1}.")
        self.starts.append(self.elapsed())
        self.page.locator("#caption").evaluate(
            "(node, text) => { node.textContent = text; }",
            CAPTIONS[index][self.lang == "en"],
        )

    def card(self, title, lines, *, commands=(), credit=False):
        self.page.locator("#card").evaluate(
            """(card, {title, lines, commands, credit}) => {
                card.replaceChildren();
                card.classList.toggle("credit", credit);
                const heading = document.createElement("h1");
                heading.textContent = title;
                if (title) card.append(heading);
                lines.forEach((line, index) => {
                    const paragraph = document.createElement("p");
                    paragraph.textContent = line;
                    card.append(paragraph);
                    if (commands[index]) {
                        const command = document.createElement("code");
                        command.textContent = commands[index];
                        card.append(command);
                    }
                });
                card.hidden = false;
            }""",
            {"title": title, "lines": lines, "commands": commands, "credit": credit},
        )

    def shot(self, seconds, control=None):
        focus = self.page.locator("#focus")
        if control is None:
            focus.evaluate("node => { node.hidden = true; }")
        else:
            control.scroll_into_view_if_needed()
            box = control.bounding_box()
            if box is None:
                raise RuntimeError("A control for this step did not appear.")
            focus.evaluate(
                """(node, box) => {
                    const {x, y, width, height} = box;
                    Object.assign(node.style, {left: x - 4 + "px", top: y - 4 + "px",
                        width: width + 8 + "px", height: height + 8 + "px"});
                    node.hidden = false;
                }""",
                box,
            )
        path = self.folder / f"{len(self.frames):03}.png"
        self.page.screenshot(path=path, animations="disabled")
        self.frames.append((path, seconds))

    def choose_party(self, party):
        self.viewer.locator(f'input[name="party"][value="{party}"] + span').click()

    def read_sheet(self):
        self.caption(0)
        title, *lines = (
            (
                "SciTeX SpecSheet の使い方",
                "仕様書・提案と実装・製品の録画",
                "↓",
                "1 枚の表で確かめる",
            )
            if self.lang == "ja"
            else (
                "How to use SciTeX SpecSheet",
                "Specification · Proposal and work · Product recording",
                "↓",
                "Check them in one table",
            )
        )
        self.card(title, lines)
        self.shot(5)
        self.page.locator("#card").evaluate("card => { card.hidden = true; }")

        self.viewer.locator("aside .videoHead [data-fold][data-side=right]").click()
        row = self.viewer.locator("article[data-row]").nth(1)
        self.caption(1)
        self.shot(4, row.locator('[data-column="spec"]'))
        self.caption(2)
        for key in ("proposal", "implementation", "proof"):
            self.shot(1.5, row.locator(f'[data-column="{key}"]'))
        self.caption(3)
        self.shot(4, row.locator('[data-column="implementation"]'))

        self.caption(4)
        self.choose_party("client")
        name = self.viewer.locator(".markName")
        name.fill("見本 太郎" if self.lang == "ja" else "Sam Sample")
        name.press("Enter")
        self.shot(4, name)

        self.caption(5)
        row = self.viewer.locator("article[data-row]").nth(1)
        check = row.locator(".todo input[type=checkbox]").first
        check.check()
        self.shot(4, check)

        self.caption(6)
        rail = self.viewer.locator("#right button").first
        rail.click()
        self.shot(4, self.viewer.locator("#movie"))

        self.caption(7)
        scene = row.locator("a[data-video]").first
        scene.click()
        movie = self.viewer.locator("#movie")
        movie.evaluate("video => video.pause()")
        # Show successive frames from the second scene at a steady pace.
        for index in range(12):
            time = 4 + index * 0.25
            movie.evaluate("(video, time) => { video.currentTime = time; }", time)
            movie.evaluate(
                """video => {
                    if (!video.seeking) return;
                    return Promise.race([
                        new Promise(done => video.addEventListener("seeked", done, {once: true})),
                        new Promise((_, fail) => setTimeout(() => fail(Error("Video seek timed out")), 5000)),
                    ]);
                }"""
            )
            self.shot(0.25)

    def share_memo(self, note):
        self.caption(8)
        self.viewer.locator("#memo").click()
        entry = self.viewer.locator("#entry")
        entry.fill(note)
        self.shot(2, entry)
        entry.press("Control+Enter")
        self.viewer.locator("#historyList").get_by_text(note, exact=True).wait_for()

        self.caption(9)
        share = self.viewer.locator("#shareNotes")
        self.shot(3, share)
        with self.page.expect_download() as download:
            share.click()
        path = self.folder / "record.json"
        download.value.save_as(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data["checks"] or not any(
            item["text"] == note for item in data["notes"]
        ):
            raise RuntimeError("The downloaded record is missing the check or memo.")
        return path

    def receive_memo(self, path, note):
        self.caption(10)
        self.choose_party("vendor")
        self.viewer.locator("#importNotes").set_input_files(path)
        kept = self.viewer.locator("#historyList").get_by_text(note, exact=True)
        kept.wait_for()
        checks = self.viewer.locator("article[data-row]").nth(1).locator(".todo")
        checks.locator('.by[data-by^="✓ "]').first.wait_for(state="attached")
        self.shot(3, checks)
        self.shot(3, kept)

        self.caption(11)
        title = CAPTIONS[11][self.lang == "en"]
        lines = (
            (
                "インストールする",
                "仕様書の文を表に入れ、元の PDF と照合する",
                "提案、実装、録画を書き足して、頁を作る",
            )
            if self.lang == "ja"
            else (
                "Install",
                "Put the specification into the table and compare it with the PDF",
                "Add proposal, work and recording, then build the page",
            )
        )
        self.card(
            title,
            lines,
            commands=(
                "pip install 'scitex-specsheet[pdf]'",
                "scitex-specsheet sheet create my-sheet spec.pdf",
                "scitex-specsheet page build my-sheet",
            ),
        )
        self.shot(7.5)
        self.finish_sentence()

    def credits(self, lines):
        self.card("", lines, credit=True)
        self.shot(7)


def open_tour(context, wrapper, workspace, lang, voice):
    page = context.new_page()
    page.emulate_media(reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(wrapper.as_uri())
    page.evaluate("document.fonts.ready")
    tour = Tour(page, workspace, lang, voice)
    tour.viewer.locator("article[data-row]").first.wait_for()
    return tour, errors


def record(args, workspace, voice):
    from playwright.sync_api import sync_playwright

    root = args.output_dir.resolve()
    sheet = root / args.lang / "index.html"
    if not sheet.is_file():
        raise RuntimeError(f"{sheet} is missing. Run example.py for {args.lang} first.")
    wrapper = workspace / "tour.html"
    wrapper.write_text(
        FRAME.format(lang=args.lang, sheet=sheet.as_uri()), encoding="utf-8"
    )
    viewport = {"width": 1_600, "height": 900}
    note = (
        "札の字を、もう少し大きく"
        if args.lang == "ja"
        else "Please print the number larger."
    )
    with sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        author = browser.new_context(viewport=viewport)
        sender, sender_errors = open_tour(author, wrapper, workspace, args.lang, voice)
        sender.read_sheet()
        path = sender.share_memo(note)
        author.close()

        reader = browser.new_context(viewport=viewport)
        receiver, reader_errors = open_tour(
            reader, wrapper, workspace, args.lang, voice
        )
        receiver.frames = sender.frames
        receiver.starts = sender.starts
        receiver.receive_memo(path, note)
        if len(receiver.starts) != len(CAPTIONS):
            raise RuntimeError("A caption step is missing from the film.")
        if voice:
            receiver.credits(STORYBOARD["credits"][args.lang])
        reader.close()
        browser.close()
        if errors := sender_errors + reader_errors:
            raise RuntimeError("\n".join(errors))
    return receiver.frames, [
        (file, start + 0.35) for (file, _), start in zip(voice, receiver.starts)
    ]


def read_voice(folder):
    if folder is None:
        print("No narration folder supplied. Making a silent film.")
        return []
    folder = folder.resolve()
    manifest = folder / "list.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or len(entries) != len(CAPTIONS):
        raise ValueError(
            f"{manifest}: expected {len(CAPTIONS)} sound files and durations."
        )
    voice = []
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, list) or len(entry) != 2:
            raise ValueError(
                f"{manifest}: entry {index} must contain a filename and seconds."
            )
        name, seconds = entry
        if (
            not isinstance(name, str)
            or not isinstance(seconds, (int, float))
            or isinstance(seconds, bool)
            or not math.isfinite(seconds)
            or seconds <= 0
        ):
            raise ValueError(
                f"{manifest}: entry {index} needs a filename and positive seconds."
            )
        file = (folder / name).resolve()
        if not file.is_relative_to(folder) or not file.is_file():
            raise ValueError(
                f"{manifest}: entry {index} must name a sound file inside the folder."
            )
        voice.append((file, seconds))
    return voice


def main():
    args = arguments(__doc__, narration=True)
    staged = None
    try:
        voice = read_voice(args.voice_dir)
        check_tools()
        root = args.output_dir.resolve()
        root.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            prefix="howto-", suffix=".pending.mp4", dir=root, delete=False
        ) as file:
            staged = Path(file.name)
        with TemporaryDirectory(prefix="howto-", dir=root) as folder:
            frames, speech = record(args, Path(folder), voice)
            encode(frames, staged, speech=speech)
        # Publish only after all recording, encoding and cleanup steps succeeded.
        staged.replace(root / f"howto_{args.lang}.mp4")
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"Cannot make the how-to film: {error}", file=sys.stderr)
        return 1
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
