"""Render and validate links in work, proof and notes."""

import re
from html import unescape
from html.parser import HTMLParser

import click

from ..storage import english_name
from ._case import implementation_parts, require
from ._media import check_picture
from ._records import latest_text_edits, saved_records
from ._wording import check_wording, read_proof_text

LINK = re.compile(r"(?<!!)\[([^\[\]\n]+)\]\(([^()\s]+)\)")
LOCAL = re.compile(r"""src/([A-Za-z0-9_-][A-Za-z0-9_.-]*)(?:#[^\s<>"'\\]*)?""")
FILE_ENDINGS = (
    ".csv", ".htm", ".html", ".jpeg", ".jpg", ".json", ".md", ".mp4",
    ".pdf", ".png", ".srt", ".svg", ".txt", ".vtt", ".zip",
)


def local_name(target):
    match = LOCAL.fullmatch(target)
    return match[1] if match and ".." not in match[1] else None


def https(target):
    match = re.fullmatch(
        r"""https://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)(?::([0-9]{1,5}))?(?:[/?#][^\s<>"'\\*]*)?""",
        target,
    )
    return bool(match and (match[2] is None or 0 < int(match[2]) <= 65_535))


def _is_result_link(target, files):
    name = local_name(target)
    return https(target) or (name is not None and (files is None or name in files))


def bold_html(escaped):
    return re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", escaped)


def link_html(escaped, files=None, *, format_text=None):
    """Add links to escaped text, keeping their HTML out of inline formatting."""
    anchors = []
    marker = "\ue000"
    while marker in escaped:
        marker += "\ue000"

    def anchor(match):
        words, address = match.groups()
        if not _is_result_link(unescape(address), files):
            return match[0]
        label = format_text(words) if format_text else words
        html = f'<a class="resultLink" href="{address}" target="_blank" rel="noopener">{label}</a>'
        if format_text is None:
            return html
        anchors.append(html)
        return f"{marker}{len(anchors) - 1}{marker}"

    linked = LINK.sub(anchor, escaped)
    if format_text is None:
        return linked
    return re.sub(
        rf"{marker}([0-9]+){marker}",
        lambda match: anchors[int(match[1])],
        format_text(linked),
    )


def words_only(text):
    return LINK.sub(
        lambda match: match[1] if local_name(match[2]) or https(match[2]) else match[0],
        text,
    )


def wording_text(html, files):
    html = re.sub(r'(<a class="resultLink") href="[^"]*"', r"\1", html)
    return re.sub(
        r'(<script type="application/json" id="savedRecords">)(.*?)</script>',
        lambda match: (
            match[1]
            + LINK.sub(
                lambda link: link[1] if _is_result_link(link[2], files) else link[0],
                match[2],
            )
            + "</script>"
        ),
        html,
        flags=re.DOTALL,
    )


class _Dependencies(HTMLParser):
    """Find file references in linked HTML, including CSS and srcset."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.targets = []
        self.in_style = False

    def handle_starttag(self, tag, attrs):
        self.in_style = tag == "style"
        for name, value in attrs:
            if not value:
                continue
            if name in {
                "action",
                "background",
                "data",
                "formaction",
                "href",
                "poster",
                "src",
                "xlink:href",
            }:
                self.targets.append((tag == "a" and name == "href", value))
            elif name == "srcset" and not value.strip().lower().startswith("data:"):
                self.targets.extend(
                    (False, candidate.split()[0])
                    for candidate in value.split(",")
                    if candidate.strip()
                )
            elif name == "style":
                self.targets.extend((False, url) for url in _css_targets(value))

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.targets.extend((False, url) for url in _css_targets(data))


def _css_targets(text):
    return re.findall(
        r"""(?:url\(\s*|@import\s+)["']?([^"'\s)]+)""", text, re.IGNORECASE
    )


def _check_html(path, wording):
    parser = _Dependencies()
    text = path.read_text(encoding="utf-8-sig")
    parser.feed(text)
    for anchor, target in parser.targets:
        require(
            target.startswith(("#", "data:")) or (anchor and https(target)),
            f"{path.name}: use one self-contained HTML file (external reference {target})",
        )
    if wording:
        try:
            check_wording(text)
        except ValueError as error:
            raise ValueError(f"{path.name}: {error}") from None



def _looks_like_address(target):
    return (
        any(marker in target for marker in ("/", ":", '\\'))
        or target.lower().endswith(FILE_ENDINGS)
    )


def _result_file(target, src, documents, *, sharing, wording, checked):
    name = local_name(target)
    if name is None:
        require(
            not _looks_like_address(target) or https(target),
            f"invalid result link {target}",
        )
        return None
    require(
        name not in {"case.json", "records.json", "media.sha256.json", "excerpts.references.json"},
        f"{name} is an input to the sheet, not a result file",
    )
    path = src / name
    require(
        english_name(name) and path.is_file() and not path.is_symlink(),
        f"provide a real file in src/ for result link {name}",
    )
    if sharing:
        settings = documents.get(name) if isinstance(documents, dict) else None
        require(
            isinstance(settings, dict) and settings.get("share") is True,
            f"set documents share: true to export {name}",
        )
    if name not in checked:
        suffix = path.suffix.lower()
        if suffix in {".html", ".htm"}:
            _check_html(path, wording)
        elif suffix == ".svg":
            check_picture(path, name)
        elif wording and suffix in {".csv", ".txt", ".md", ".json"}:
            try:
                check_wording(read_proof_text(path))
            except ValueError as error:
                raise ValueError(f"{name}: {error}") from None
    return name


def result_files(case, src, *, sharing=False, wording=False, strict=True, warn=False, include_saved=True):
    """Return approved local files. Saved edits never make link checks fatal."""
    texts = [(where, text, strict) for where, text, _ in implementation_parts(case)]
    texts.extend(
        (f"notes[{index}]", note, strict)
        for index, note in enumerate(case.get("notes", []))
    )
    texts.extend(
        (f"records.json row {record['row']}", record["text"], False)
        for record in (latest_text_edits(saved_records(src)) if include_saved else ())
        if isinstance(record.get("text"), str)
    )
    names = set()
    for where, text, required in texts:
        if not isinstance(text, str):
            continue
        for match in LINK.finditer(text):
            try:
                name = _result_file(
                    match[2], src, case.get("documents"),
                    sharing=sharing, wording=wording or sharing, checked=names,
                )
            except (OSError, ValueError) as error:
                if required:
                    raise ValueError(f"{where}: {error}") from None
                if warn:
                    click.echo(f"Warning: {where}: {error}", err=True)
            else:
                if name:
                    names.add(name)
    return sorted(names)
