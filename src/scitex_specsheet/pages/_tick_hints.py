"""Find check items that may need a more specific result."""

import re
import unicodedata

NUMBERED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
ITEM = rf"(?:\(\d+\)|[{NUMBERED}]|第\d+[^\d\s、と~〜・]{{0,4}}|項目\d+)"
BUNDLE = re.compile(
    rf"項目\d+\s*[~〜]\s*\d+|{ITEM}\s*(?:[~〜、・と]|及び|並びに|から)\s*{ITEM}"
    r"|(?:全|各)(?:項目|工程|項番|機能|画面|帳票|章)"
    r"|(?:すべて|全て)の(?:項目|工程|項番|機能|画面|帳票|章)"
)
INTENT = re.compile(
    r"(?:重視|配慮|留意|考慮|尊重|意識|目標と|目的と)した$"
    r"|(?:目指|心がけ|心掛け|努め)[しめ]?た$"
    r"|(?i:\b(?:aimed|intended|tried|sought) to\b|\bmade an effort to\b)"
)
COMPLETED = re.compile(r"(?m)^\s*(?:(?:[-*+]|・)\s*)?\[[xX]\][ \t]+([^\n]+)")


def tick_hints(text):
    """Suggest dividing a combined tick or naming what could be checked."""
    normalized = "".join(
        char if char in NUMBERED else unicodedata.normalize("NFKC", char)
        for char in text
    ).rstrip(" 。.!！?")
    bundle = BUNDLE.search(normalized)
    if bundle:
        yield f"one tick covers several items ({bundle[0]}). Consider a tick for each item."
    if INTENT.search(normalized):
        yield "a tick states an intention. Say what was checked or observed."
