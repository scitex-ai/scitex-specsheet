"""Record the bilingual, captioned tour of the example sheet."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from example import arguments, check_tools, encode, launch_chromium

CAPTIONS = {
    "en": (
        "One table shows what was asked and what was done.",
        "Choose your side and enter your name.",
        "Tick the work you have confirmed.",
        "Open the video to see the product test.",
        "Select a scene to see the work behind that row.",
        "Save a memo at the current time in the video.",
        "Save the checks and memo to share with the other side.",
        "Open the shared record to see the checks and the memo.",
        "To make a sheet, start with the specification. See the quick start in the README.",
    ),
    "ja": (
        "仕様書と、した事を、1 枚の表に並べます。",
        "自分の側を選んで、名前を入れます。",
        "確かめた所にチェックを入れます。",
        "動画を開くと、製品を試した録画が見られます。",
        "行の動画リンクで、その場面を見ることができます。",
        "気づいた事を録画の時刻と一緒に記録します。",
        "チェックとメモを、相手に渡せるファイルにまとめます。",
        "相手の画面でファイルを開くと、チェックとメモが届きます。",
        "シートは仕様書から作ります。README の手順をご覧ください。",
    ),
}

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
#focus {{ position: absolute; pointer-events: none; border-radius: 8px; border: 4px solid #bc5b0a }}
</style>
<header id="caption"></header>
<iframe src="{sheet}" title="SciTeX SpecSheet"></iframe>
<div id="focus" hidden></div>
</html>
"""


class Tour:
    """Capture a caption and the corresponding step in the viewer."""

    def __init__(self, page, folder, lang):
        self.page = page
        self.folder = folder
        self.lang = lang
        self.frames = []
        self.viewer = page.frame_locator("iframe")

    def caption(self, index):
        self.page.locator("#caption").evaluate(
            "(node, text) => { node.textContent = text; }", CAPTIONS[self.lang][index]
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
        self.shot(4)

        self.caption(1)
        self.choose_party("client")
        name = self.viewer.locator(".markName")
        name.fill("見本 太郎" if self.lang == "ja" else "Sam Sample")
        name.press("Enter")
        self.shot(4, name)

        self.caption(2)
        row = self.viewer.locator("article[data-row]").nth(1)
        check = row.locator(".todo input[type=checkbox]").first
        check.check()
        self.shot(4, check)

        self.caption(3)
        rail = self.viewer.locator("#right button")
        self.viewer.locator("aside .videoHead [data-fold][data-side=right]").click()
        rail.click()
        self.shot(4, self.viewer.locator("#movie"))

        self.caption(4)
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
        self.caption(5)
        self.viewer.locator("#memo").click()
        entry = self.viewer.locator("#entry")
        entry.fill(note)
        self.shot(2, entry)
        entry.press("Control+Enter")
        self.viewer.locator("#historyList").get_by_text(note, exact=True).wait_for()

        self.caption(6)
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
        self.caption(7)
        self.choose_party("vendor")
        self.viewer.locator("#importNotes").set_input_files(path)
        kept = self.viewer.locator("#historyList").get_by_text(note, exact=True)
        kept.wait_for()
        self.shot(5, kept)

        self.caption(8)
        self.viewer.locator("header").evaluate("header => header.scrollIntoView()")
        self.shot(5)


def open_tour(context, wrapper, workspace, lang):
    page = context.new_page()
    page.emulate_media(reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(wrapper.as_uri())
    page.evaluate("document.fonts.ready")
    tour = Tour(page, workspace, lang)
    tour.viewer.locator("article[data-row]").first.wait_for()
    return tour, errors


def record(args, workspace):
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
        sender, sender_errors = open_tour(author, wrapper, workspace, args.lang)
        sender.read_sheet()
        path = sender.share_memo(note)
        author.close()

        reader = browser.new_context(viewport=viewport)
        receiver, reader_errors = open_tour(reader, wrapper, workspace, args.lang)
        receiver.frames = sender.frames
        receiver.receive_memo(path, note)
        reader.close()
        browser.close()
        if errors := sender_errors + reader_errors:
            raise RuntimeError("\n".join(errors))
    return receiver.frames


def main():
    args = arguments(__doc__)
    staged = None
    try:
        check_tools()
        root = args.output_dir.resolve()
        root.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            prefix="howto-", suffix=".pending.mp4", dir=root, delete=False
        ) as file:
            staged = Path(file.name)
        with TemporaryDirectory(prefix="howto-", dir=root) as folder:
            frames = record(args, Path(folder))
            encode(frames, staged)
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
