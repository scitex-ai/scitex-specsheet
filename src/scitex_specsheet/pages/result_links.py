"""Render and validate links in our work and proof cells."""

import re
from html import unescape
from html.parser import HTMLParser

from ..storage import english_name
from ._case import implementation_parts, require
from ._records import saved_records
from ._wording import check_wording

LINK = re.compile(r"(?<!!)\[([^\[\]\n]+)\]\(([^()\s]+)\)")
LOCAL = re.compile(r"src/([A-Za-z0-9_-][A-Za-z0-9_.-]*)")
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


def link_html(escaped):
    """Add links to text that is already escaped."""

    def anchor(match):
        words, address = match.groups()
        target = unescape(address)
        if not (local_name(target) or https(target)):
            return match[0]
        return f'<a class="resultLink" href="{address}" target="_blank" rel="noopener">{words}</a>'

    return LINK.sub(anchor, escaped)


def words_only(text):
    return LINK.sub(
        lambda match: match[1] if local_name(match[2]) or https(match[2]) else match[0],
        text,
    )


def wording_text(html):
    html = re.sub(r'(<a class="resultLink") href="[^"]*"', r"\1", html)
    return re.sub(
        r'(<script type="application/json" id="savedRecords">)(.*?)</script>',
        lambda match: match[1] + words_only(match[2]) + "</script>",
        html,
        flags=re.DOTALL,
    )


def result_texts(case, saved):
    for where, text, _ in implementation_parts(case):
        if isinstance(text, str):
            yield where, text
    for index, record in enumerate(saved):
        if record.get("kind") == "text" and isinstance(record.get("text"), str):
            yield f"records.json checks[{index}]", record["text"]
    for number, row in enumerate(case["rows"]):
        proof = row.get("proof")
        if isinstance(proof, list):
            for index, item in enumerate(proof, 1):
                yield (
                    f"row {number}.proof[{index}]",
                    item.get("text", "") if isinstance(item, dict) else item,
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


def result_files(case, src, *, sharing=False, wording=False):
    """Return local result links after checking their targets."""
    names = set()
    documents = case.get("documents") or {}
    for where, text in result_texts(case, saved_records(src)):
        for match in LINK.finditer(text):
            target = match[2]
            name = local_name(target)
            if name is None:
                looks_like_address = (
                    any(marker in target for marker in ("/", ":", '\\'))
                    or target.lower().endswith(FILE_ENDINGS)
                )
                require(
                    not looks_like_address or https(target),
                    f"{where}: invalid result link {target}",
                )
                continue
            require(
                name
                not in {
                    "case.json",
                    "records.json",
                    "media.sha256.json",
                    "excerpts.references.json",
                },
                f"{where}: {name} is an input to the sheet, not a result file",
            )
            path = src / name
            require(
                english_name(name) and path.is_file() and not path.is_symlink(),
                f"{where}: provide a real file in src/ for result link {name}",
            )
            if sharing:
                settings = documents.get(name) if isinstance(documents, dict) else None
                require(
                    isinstance(settings, dict) and settings.get("share") is True,
                    f"{where}: set documents share: true to export {name}",
                )
            if name not in names and path.suffix.lower() in {".html", ".htm"}:
                _check_html(path, wording or sharing)
            names.add(name)
    return sorted(names)
