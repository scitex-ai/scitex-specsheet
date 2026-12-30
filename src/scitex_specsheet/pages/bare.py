"""Scripts and styles without their comments, for a copy that goes to a client.

Our comments may name a mail, a case or a client a detail comes
from. Whitespace stays, so line numbers do too.
"""

import os
import re

INTERNAL = re.compile(os.environ.get("SCITEX_SPECSHEET_INTERNAL_WORDS") or r"(?!)", re.I)
BEFORE_REGEX = re.compile(r"(?:^|[(,=:\[!&|?{};+\-*%~^<>]|\b(?:return|typeof|case|in|of|delete|void|throw|new|else|do))\s*$")


def css(text):
    return re.sub(r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|/\*.*?\*/""", lambda m: m[1] or "", text, flags=re.S)


def js(text):
    out, i, n = [], 0, len(text)
    stack = []  # open ${ of template strings: how many { inside each
    tail = ""   # the last code before here, to tell a regular expression from a division

    def until(stop):
        """From a quote to its end; for a template also to the next ${."""
        nonlocal i
        start = i
        i += 1
        while i < n and text[i] != stop:
            if text[i] == "\\":
                i += 1
            elif stop == "`" and text.startswith("${", i):
                i += 2
                stack.append(0)
                return text[start:i]
            i += 1
        i += 1
        return text[start:i]

    while i < n:
        c = text[i]
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            i = text.index("*/", i) + 2
            continue
        if c in "'\"`":
            piece = until(c)
        elif c == "}" and stack and stack[-1] == 0:  # back in the template string
            stack.pop()
            piece = until("`")
        elif c == "/" and BEFORE_REGEX.search(tail):
            start, inside = i, False
            i += 1
            while text[i] != "/" or inside:
                if text[i] == "\\":
                    i += 1
                elif text[i] in "[]":
                    inside = text[i] == "["
                i += 1
            i += 1
            piece = text[start:i]
        else:
            if stack:
                stack[-1] += (c == "{") - (c == "}")
            piece = c
            i += 1
        out.append(piece)
        tail = (tail + piece)[-40:]
    return re.sub(r"[ \t]+(?=\n|\Z)", "", "".join(out))


def bare(name, data):
    """The content of src/<name> for a client; stops if something internal is left."""
    if not name.endswith((".js", ".css")):
        return data
    text = (js if name.endswith(".js") else css)(data.decode("utf-8"))
    left = INTERNAL.search(text)
    if left:
        line = text.count("\n", 0, left.start()) + 1
        raise ValueError(f"{name}:{line}: internal wording in a client copy: {left[0]!r}")
    return text.encode("utf-8")
