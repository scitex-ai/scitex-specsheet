"""Read recording metadata and make preview stills."""

import base64
import json
import math
import subprocess
from fractions import Fraction

from ._case import require


def check_picture(path, name):
    """Check the format of a local viewer picture."""
    with path.open("rb") as stream:
        head = stream.read(2_000)
        kind = name.rsplit(".", 1)[1].lower()
        if kind == "svg":
            data = head + stream.read()
    fine = (
        head.startswith(b"\x89PNG\r\n\x1a\n")
        if kind == "png"
        else head.startswith(b"\xff\xd8")
        if kind != "svg"
        else b"<svg" in head and b"<script" not in data.lower()
    )
    require(fine, f"src/{name} is not a plain {kind} picture")


def media_info(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_type,duration,avg_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    streams = json.loads(result.stdout)["streams"]
    advice = "Use a playable MP4 with a video stream, duration, and frame rate."
    require(
        streams and streams[0]["codec_type"] == "video", f"{path}: no video. {advice}"
    )
    try:
        seconds = float(streams[0].get("duration") or 0)
        rate = float(Fraction(streams[0].get("avg_frame_rate") or 0))
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"{path}: invalid video metadata. {advice}") from error
    require(
        math.isfinite(seconds) and seconds > 0, f"{path}: invalid duration. {advice}"
    )
    require(rate > 0, f"{path}: invalid frame rate. {advice}")
    return seconds, rate


JPEG_URI = "data:image/jpeg;base64,"


def is_jpeg_uri(value):
    if not (isinstance(value, str) and value.startswith(JPEG_URI)):
        return False
    try:
        return (
            base64.b64decode(value[len(JPEG_URI) :], validate=True)[:2] == b"\xff\xd8"
        )
    except ValueError:
        return False


# A print-only still per clip, taken this far into the clip.
STILL_OFFSET = 1.5
STILL_WIDTH = 480


def grab_still(video, seconds):
    """One JPEG frame as a data URI, scaled to STILL_WIDTH px wide."""
    jpg = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-ss",
            str(seconds),
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            f"scale={STILL_WIDTH}:-2",
            "-q:v",
            "5",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout
    require(jpg[:2] == b"\xff\xd8", f"no frame at {seconds} s: {video}")
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode()
