"""Read recording metadata and make preview stills."""

import base64
import hashlib
import json
import math
import re
import subprocess
from fractions import Fraction

from ._case import pictures, require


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


PICTURE_MARK = re.compile(r"!\[[^\]\n]*\]\(")


def check_row_pictures(row, src, columns):
    """Keep picture references out of quoted, hidden and check text."""
    visible = {column["key"] for column in columns or ()}
    ref = row["ref"]
    for field in ("spec", "proposal", "checks"):
        value = row.get(field, "")
        items = value if isinstance(value, list) else [value]
        require(
            not any(PICTURE_MARK.search(item) for item in items if isinstance(item, str)),
            f"{ref}: {field}: place the picture under implementation or proof",
        )
    if row.get("capability"):
        if columns and "capability" not in visible:
            require(
                not PICTURE_MARK.search(row["capability"]),
                f"{ref}: capability: show the column or move the picture to proof",
            )
        else:
            check_pictures(row["capability"], src, f"{ref}: capability")
    if columns and "implementation" not in visible:
        require(
            not PICTURE_MARK.search(row["implementation"]),
            f"{ref}: implementation: show the column or move the picture to proof",
        )
        if "proof" not in visible:
            proof = row.get("proof", "")
            items = proof if isinstance(proof, list) else [proof]
            require(
                not any(
                    PICTURE_MARK.search(item.get("text", "") if isinstance(item, dict) else item)
                    for item in items
                ),
                f"{ref}: proof: show the proof or implementation column to draw the picture",
            )


def check_pictures(text, src, where):
    """Every ![…](…) must be a picture in src/; a web address or a missing file stops the build."""
    names = pictures(text)
    require(
        len(PICTURE_MARK.findall(text)) == len(names),
        f"{where}: a picture stands on its own line as ![説明](src/name.png), png, jpg or svg",
    )
    for name in names:
        path = src / name
        require(
            path.is_file() and not path.is_symlink(),
            f"{where}: missing or linked picture: src/{name}",
        )
        try:
            check_picture(path, name)
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error


def media_manifest(src, names):
    """Record each referenced MP4 once, including supplements, without loading it all."""
    digests = {}
    for name in sorted(names):
        digest = hashlib.sha256()
        with (src / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digests[name] = digest.hexdigest()
    return (json.dumps(digests, ensure_ascii=False, indent=2) + "\n").encode()
