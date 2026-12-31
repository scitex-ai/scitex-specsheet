"""Exercise a built viewer in an offline Chromium session."""

import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import checkitems
from ._case import implementation_parts, japanese, read_object, require
from .build import media_info, validate

WIDTHS = (1440, 390)
LINKS = "a[data-id][data-video][data-time]"
DURATION = re.compile(r"black_start:([\d.]+).*?black_duration:([\d.]+)")
END_MARK = re.compile(r"lavfi\.black_end=([\d.]+)")


def _black_check(path):
    output = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "info",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            "blackdetect=d=0:pix_th=0.02:pic_th=0.995,metadata=mode=print:key=lavfi.black_end",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    ).stderr
    periods = DURATION.findall(output)
    ends = END_MARK.findall(output)
    for index, (start, duration) in enumerate(periods):
        seconds = float(duration)
        # FFmpeg reports the last frame timestamp at EOF, excluding that frame.
        if index >= len(ends):
            seconds = media_info(path)[0] - float(start)
        require(seconds <= 1, f"{path.name}: black picture lasts {seconds:.2f} seconds")


def _chapters(case, filename, ordered):
    if filename == case["video"] and case.get("chapters"):
        return [(item["start"], item["title"]) for item in case["chapters"]]
    chapters = {0: "導入" if japanese(case) else "Introduction"}
    for clip in ordered:
        if clip.get("video", case["video"]) == filename:
            chapters[clip["start"]] = clip["title"]
    return sorted(chapters.items())


def _label(seconds, title):
    hours, rest = divmod(int(seconds), 3600)
    prefix = f"{hours}:" if hours else ""
    return f"{prefix}{rest // 60:02}:{rest % 60:02}　{title}"


def _play_at(page, action, path, seconds):
    page.evaluate("window.specsheetSeeked = false")
    action()
    page.wait_for_function(
        """([url, start]) => {
            const video = document.getElementById("movie");
            if (!(window.specsheetSeeked && video.currentSrc === url && !video.seeking &&
                  video.readyState >= 2 && video.videoWidth && video.videoHeight &&
                  Math.abs(video.currentTime - start) <= 0.35)) return false;
            video.pause();
            return true;
        }""",
        arg=[path.as_uri(), seconds],
        timeout=2500,
    )


def _check_browser(browser, folder, case, clips, width):
    error_type = _playwright_api().Error

    context = browser.new_context(
        offline=True, viewport={"width": width, "height": 900}
    )
    problems = []

    def allowed(url):
        parts = urlsplit(url)
        if parts.scheme in {"data", "blob", "about"}:
            return True
        return (
            parts.scheme == "file"
            and not parts.netloc
            and Path(unquote(parts.path)).resolve().is_relative_to(folder)
        )

    def route_request(route):
        if allowed(route.request.url):
            route.continue_()
        else:
            problems.append("network request or a file outside the sheet")
            route.abort()

    def route_socket(socket):
        problems.append("network request")
        socket.close()

    context.route("**/*", route_request)
    context.route_web_socket("**/*", route_socket)
    page = context.new_page()
    page.on("pageerror", lambda _: problems.append("page error"))
    page.on(
        "request",
        lambda request: (
            problems.append("network request or a file outside the sheet")
            if not allowed(request.url)
            else None
        ),
    )
    page.set_default_timeout(2500)
    label = "open the sheet"
    try:
        page.goto((folder / "index.html").as_uri(), wait_until="load")
        require(not problems, problems[0] if problems else "")
        require(
            page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
            "page is wider than the viewport",
        )
        page.locator("#movie").evaluate(
            """video => video.addEventListener("seeked", () => { window.specsheetSeeked = true; })"""
        )
        links = page.locator(LINKS)
        rows = links.evaluate_all(
            """links => links.map(link => [link.dataset.id, link.dataset.video,
                                           Number(link.dataset.time), link.lastChild.textContent])"""
        )
        require(
            sorted(row[0] for row in rows) == sorted(clips),
            "video links do not match the clip IDs in case.json",
        )
        sources = {case["video"]: None}
        for index, (key, filename, start, title) in enumerate(rows):
            label = f"clip {key}"
            clip = clips[key]
            require(
                (filename, start, title)
                == (clip.get("video", case["video"]), clip["start"], clip["title"]),
                f"{label} differs from case.json",
            )
            _play_at(page, links.nth(index).click, folder / "src" / filename, start)
            sources[filename] = links.nth(index)
        checked_chapters = 0
        ordered = [clips[row[0]] for row in rows]
        for filename, link in sources.items():
            label = f"chapter menu for {filename}"
            if link is not None:
                clip = clips[link.get_attribute("data-id")]
                _play_at(page, link.click, folder / "src" / filename, clip["start"])
            elif page.locator("#back").is_visible():
                page.locator("#back").click()
            chapters = _chapters(case, filename, ordered)
            menu = page.locator("#jump")
            expected = [_label(start, title) for start, title in chapters]
            page.wait_for_function(
                """([url, count]) => document.getElementById("movie").currentSrc === url &&
                    document.getElementById("jump").options.length === count""",
                arg=[(folder / "src" / filename).as_uri(), len(expected)],
            )
            require(
                menu.locator("option").all_text_contents() == expected,
                f"{label} differs from case.json",
            )
            for index, (start, title) in enumerate(chapters):
                label = f"chapter {index + 1} in {filename}"
                _play_at(
                    page,
                    lambda: menu.select_option(index=index),
                    folder / "src" / filename,
                    start,
                )
                checked_chapters += 1
        require(not problems, problems[0] if problems else "")
        require(
            page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
            "page is wider than the viewport",
        )
        return checked_chapters
    except (ValueError, error_type) as error:
        reason = (
            problems[0]
            if problems
            else str(error)
            if isinstance(error, ValueError)
            else "could not load the picture and seek within 0.35 seconds"
        )
        raise ValueError(f"{width}px, {label}: {reason}") from error
    finally:
        context.close()


def _playwright_api():
    try:
        from playwright import sync_api
    except ImportError as error:
        raise ValueError(
            "Install scitex-specsheet[play] and run playwright install chromium."
        ) from error
    return sync_api


@contextmanager
def browser_session():
    playwright = _playwright_api()
    with playwright.sync_playwright() as runtime:
        override = os.environ.get("SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE")
        executable = override or runtime.chromium.executable_path
        if not Path(executable).is_file() and not override:
            executable = shutil.which("chromium") or shutil.which("chromium-browser")
        require(
            executable and Path(executable).is_file(),
            "Chromium is unavailable. Run playwright install chromium or set SCITEX_SPECSHEET_CHROMIUM_EXECUTABLE.",
        )
        try:
            browser = runtime.chromium.launch(executable_path=executable)
        except playwright.Error as error:
            raise ValueError(
                "Chromium could not start. Check your Playwright Chromium installation."
            ) from error
        try:
            yield browser
        finally:
            browser.close()


def check(folder):
    folder = folder.resolve()
    src = folder / "src"
    require(
        not src.is_symlink() and not (src / "case.json").is_symlink(),
        "Use a real src directory and case.json to check playback.",
    )
    case = read_object(src / "case.json")
    files = validate(case, src, check_ending=checkitems.ending_for(folder))
    require(
        case["video"], "Add a video to the draft and rebuild before checking playback."
    )
    clips = {
        clip["id"]: clip for _, _, group in implementation_parts(case) for clip in group
    }
    with browser_session() as browser:
        reports = [
            (width, len(clips), _check_browser(browser, folder, case, clips, width))
            for width in WIDTHS
        ]
    for filename in files:
        _black_check(src / filename)
    return reports
