"""Locate a row's own number and list item in the specification's text layer."""

import re
from dataclasses import dataclass, field

WIDTH = str.maketrans("０１２３４５６７８９（）", "0123456789()")
CIRCLED = (
    "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚㉛㉜㉝㉞㉟㊱㊲㊳㊴㊵㊶㊷㊸㊹㊺㊻㊼㊽㊾㊿"
)
NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)*\.?")
SUBNUMBER = re.compile(rf"\s*(\(\s*[0-9]+\s*\)|[{CIRCLED}]|・\s*[0-9]+)")
SPACE = re.compile(r"\s+")
BULLET = re.compile(r"[•●■▪◆➢◦○□・]|[-*+]\s")


def _markers(line):
    """Return a numeric prefix as typed parts, and its end in the original line."""
    value = line.translate(WIDTH)
    number = NUMBER.match(value)
    parts, end = [], 0
    if number:
        parts.extend((0, part) for part in number[0].rstrip(".").split("."))
        end = number.end()
    while match := SUBNUMBER.match(value, end):
        marker = SPACE.sub("", match[1])
        kind = 1 if marker.startswith("(") else 3 if marker.startswith("・") else 2
        parts.append((kind, marker))
        end = match.end()
    if (
        0 < end < len(value)
        and value[end - 1].isdigit()
        and value[end].isascii()
        and value[end].isalnum()
    ):
        return (), 0
    return tuple(parts), end


def number_parts(ref):
    """Return the comparable parts of a number, or an empty tuple for a text label."""
    parts, end = _markers(ref)
    return parts if end == len(ref) else ()


@dataclass
class _Section:
    path: tuple
    start: int
    body: int
    line_end: int
    after: int
    end: int
    ancestors: tuple
    dotted: bool
    children: list = field(default_factory=list)
    bullets: list = field(default_factory=list)


def _path(parts, dotted, previous):
    kind = parts[0][0]
    if kind:
        prior = previous.path if previous else ()
        return tuple(part for part in prior if part[0] < kind) + parts
    if previous and len(parts) == 1 and not dotted:
        # In a dotted chapter, a separate bare 1, 2, ... can be its subheading.
        chapter = previous.ancestors[0] if previous.ancestors else previous
        if len(chapter.path) == 1 and chapter.dotted:
            prior = previous.path[1:2]
            expected = int(prior[0][1]) + 1 if prior and prior[0][0] == 0 else 1
            if int(parts[0][1]) == expected:
                return chapter.path + parts
    return parts


class RowNumbers:
    """Index the source once and match rows without changing their quoted words."""

    def __init__(self, text, lines, clean):
        self.text = text
        self.sections = {}
        self.previous = {}
        self.matches = {}
        stack = []
        offset = 0
        for line in lines:
            self._line(line.strip(), offset, stack, clean)
            offset += len(clean(line))

    def _line(self, line, offset, stack, clean):
        parts, marker_end = _markers(line)
        if not parts:
            if stack and (bullet := BULLET.match(line)):
                stack[-1].bullets.append((offset, offset + len(clean(bullet[0]))))
            return
        dotted = line[:marker_end].endswith(".")
        path = _path(parts, dotted, stack[-1] if stack else None)
        if stack:
            stack[-1].after = min(stack[-1].after, offset)
        while stack and (
            path[: len(stack[-1].path)] != stack[-1].path or path == stack[-1].path
        ):
            stack.pop().end = offset
        limit = len(self.text)
        section = _Section(
            path,
            offset,
            offset + len(clean(line[:marker_end])),
            offset + len(clean(line)),
            limit,
            limit,
            tuple(stack),
            dotted,
        )
        if bullet := BULLET.match(line[marker_end:].lstrip()):
            section.bullets.append((section.body, section.body + len(clean(bullet[0]))))
        if stack:
            stack[-1].children.append(section)
        stack.append(section)
        self.sections.setdefault(path, []).append(section)

    def _list(self, section):
        if section.bullets and section.children:
            return []
        if section.children:
            return [(child.start, child.body, child.end) for child in section.children]
        return [
            (start, body, end)
            for (start, body), end in zip(
                section.bullets,
                [start for start, _ in section.bullets[1:]] + [section.end],
            )
        ]

    def _quote_starts(self, section, part):
        if self.text.startswith(part, section.start, section.end):
            return section.start
        at = self.text.find(part, section.body, section.end)
        if 0 <= at < section.after:
            return at
        # A first row may start in an upper heading and carry the first item.
        # Every character before the last number must come from those headings.
        first = section.start
        for parent in reversed(section.ancestors):
            if parent.line_end != first:
                break
            first = parent.start
            at = self.text.find(part, first, section.after)
            if first <= at < parent.line_end and at + len(part) > section.body:
                return at
        return -1

    def match(self, ref, part, item):
        """Return (offset, error, hint). Advance only when the match is accepted."""
        path = number_parts(ref)
        if not path:
            return -1, "number", False
        previous = self.previous.get(path)
        sections = [previous[0]] if previous else self.sections.get(path, ())
        repeats = self.matches.get((path, part), ())
        wrong_item = False
        for section in sections:
            items = self._list(section) if item is not None else []
            if items:
                if item > len(items):
                    wrong_item = True
                    continue
                start, body, end = items[item - 1]
                at = self.text.find(part, start, end)
                if at < 0 or at not in (start, body) or at + len(part) != end:
                    wrong_item = True
                    continue
                if at in repeats:
                    return at, "", False
            elif repeats:
                return min(repeats), "", item is not None
            elif previous:
                at = self.text.find(part, previous[1], section.after)
            else:
                at = self._quote_starts(section, part)
            if at < 0 or previous and at < previous[1]:
                continue
            self.previous[path] = section, at + len(part)
            self.matches.setdefault((path, part), set()).add(at)
            return at, "", item is not None and not items
        return -1, "item" if wrong_item else "order" if previous else "number", False
