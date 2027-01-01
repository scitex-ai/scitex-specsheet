"""Opt-in check of proposal sentences and checklist labels in finished HTML."""

import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

from . import project
from ._case import require
from ._table import LAST_CHECK, TOGETHER, UNANSWERED, UNANSWERED_EN
from .columns import config_path

VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
PAIRING_EXEMPT = {LAST_CHECK, TOGETHER}
MIN_SHARE = 0.25
STOPWORDS = {"a", "an", "the", "is", "of", "to", "and", "in", "was", "were"}


def ending_for(folder):
    path = config_path(folder)
    options = project._config(path).get("check_items")
    if options is None:
        return ""
    require(
        isinstance(options, dict)
        and isinstance(options.get("ending"), str)
        and options["ending"].strip()
        and options["ending"].rstrip() == options["ending"],
        f"{path}: check_items.ending must contain a nonempty ending without trailing whitespace",
    )
    return options["ending"]


@dataclass
class Row:
    proposal: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    columns: int = 0


class _FinishedPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.stack = []
        self.version = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        parent, role = self.stack[-1] if self.stack else ("", "")
        if (
            role == "hidden"
            or "rowExcerpts" in classes
            or "hidden" in attrs
            or tag in {"script", "style", "template"}
        ):
            role = "hidden"
        elif "sheetTitle" in classes:
            role = "sheet title"
        elif role == "sheet title" and "version" in classes:
            role = "version"
        if tag == "article" and "again" not in classes and "hidden" not in attrs:
            self.row = Row()
            self.rows.append(self.row)
        if self.row is not None:
            if tag == "div" and parent == "article":
                self.row.columns += 1
                key = attrs.get("data-column")
                proposal = (
                    key == "proposal" if key is not None else self.row.columns == 2
                )
                role = "proposal column" if proposal else ""
            elif role == "proposal column" and "cellBody" in classes:
                role = "proposal"
            if "hidden" in attrs or tag in {"script", "style", "template"}:
                role = "hidden"
            if role == "proposal" and tag == "li" and "data-statement" in attrs:
                role = "hidden"
            if role == "proposal" and tag in {"br", "p", "li"}:
                self.row.proposal.append("\n")
            if tag == "ul" and "checks" in classes and role != "hidden":
                role = "checks"
            if tag == "input" and role == "checks" and attrs.get("data-item"):
                self.row.boxes.append((attrs["data-item"], []))
            if tag == "span" and role == "checks" and self.row.boxes:
                role = "label"
        if tag not in VOID:
            self.stack.append((tag, role))

    def handle_endtag(self, tag):
        if (
            self.row is not None
            and tag in {"p", "li"}
            and self.stack
            and self.stack[-1][1] == "proposal"
        ):
            self.row.proposal.append("\n")
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break
        if tag == "article":
            self.row = None

    def handle_data(self, data):
        if not self.stack:
            return
        role = self.stack[-1][1]
        if role == "version":
            self.version.append(data)
        elif self.row is None:
            return
        elif role == "proposal":
            self.row.proposal.append(data)
        elif role == "label":
            self.row.boxes[-1][1].append(data)


def _sentences(text):
    if text.strip() in {UNANSWERED, UNANSWERED_EN}:
        return []
    pieces = re.split(r"(?<=[。！？!?])|(?<=\.)(?=\s|$)|\n+", text)
    skipped = {"", "—", "-", "同上", "as above"}
    return [
        part.strip()
        for part in pieces
        if part.strip().rstrip(".。").casefold() not in skipped
    ]


def _terms(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    japanese = re.findall(r"[一-龯ぁ-ゖァ-ヺ]+", text)
    words = set(re.findall(r"[a-z0-9]+", text)) - STOPWORDS
    for run in japanese:
        words.update(run[i : i + 2] for i in range(max(1, len(run) - 1)))
    return words


def _shares(boxes, sentences, ending):
    targets = [_terms(sentence) for sentence in sentences]
    scores = []
    for box in boxes:
        words = _terms(box.removesuffix(ending))
        scores.append([len(words & target) / max(1, len(words)) for target in targets])
    best = {-1: (0, 0.0, [])}
    for row in scores:
        next_best = {}
        for i, score in enumerate(row):
            prior = [best[j] for j in (i - 1, i) if j in best]
            if prior:
                count, total, path = max(prior, key=lambda candidate: candidate[:2])
                next_best[i] = (
                    count + (score >= MIN_SHARE),
                    total + score,
                    [*path, score],
                )
        best = next_best
    return best[len(sentences) - 1][2]


def check(path, ending):
    parser = _FinishedPage()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    require(parser.rows, "Check items: no proposal rows found in the finished page.")
    findings = []
    if not "".join(parser.version).strip():
        findings.append(
            "Check items: the finished page has no version. Set case.version and rebuild."
        )
    for i, row in enumerate(parser.rows, 1):
        boxes = [(key, " ".join("".join(parts).split())) for key, parts in row.boxes]
        for key, label in boxes:
            if not label.endswith(ending):
                findings.append(
                    f"Row {i}: item must end with {ending!r}: {label or key}"
                )
        paired = [label for key, label in boxes if key not in PAIRING_EXEMPT]
        sentences = _sentences("".join(row.proposal))
        if len(paired) < len(sentences) or paired and not sentences:
            findings.append(
                f"Row {i}: {len(sentences)} proposal sentences, {len(paired)} paired check items"
            )
        elif paired:
            for item, share in zip(paired, _shares(paired, sentences, ending)):
                if share < MIN_SHARE:
                    findings.append(
                        f"Row {i}: check item does not answer a sentence in its place: {item}"
                    )
    require(not findings, "\n".join(findings))
