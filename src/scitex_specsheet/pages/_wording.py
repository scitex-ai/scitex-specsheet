"""Expected completed forms for Japanese promises."""

import re

I_E_KANA = (
    "いきぎしじちぢにひびぴみりえけげせぜてでねへべぺめれ"
    "イキギシジチヂニヒビピミリエケゲセゼテデネヘベペメレ"
)
ICHIDAN_STEM = re.compile(rf"[{I_E_KANA}㐀-鿿々\U00020000-\U000323af]$")
KURU = re.compile(r"(?:^|[がはへにとをもてで])くる$")
PAST = {
    "す": "した",
    "く": "いた",
    "ぐ": "いだ",
    "う": "った",
    "つ": "った",
    "ぶ": "んだ",
    "む": "んだ",
    "ぬ": "んだ",
}
NEGATIVE = {
    "か": "いていない",
    "が": "いでいない",
    "さ": "していない",
    "た": "っていない",
    "ら": "っていない",
    "わ": "っていない",
    "ば": "んでいない",
    "ま": "んでいない",
    "な": "んでいない",
}


def completed_forms(promise):
    """Return the expected forms, or an empty tuple when the ending is unknown."""
    if promise.endswith("です"):
        return ()
    for ending, done in (
        ("しない", "していない"),
        ("する", "した"),
        ("来る", "来た"),
        ("行く", "行った"),
        ("いく", "いった"),
        ("ます", "ました"),
        ("ある", "あった"),
    ):
        if promise.endswith(ending):
            return (promise.removesuffix(ending) + done,)
    if KURU.search(promise):
        return (promise[:-2] + "きた",)
    if promise.endswith("ない"):
        stem = promise[:-2]
        ending = NEGATIVE.get(stem[-1:])
        if ending:
            return (stem[:-1] + ending,)
        if ICHIDAN_STEM.search(stem):
            return (stem + "ていない",)
    elif promise.endswith("る"):
        stem = promise[:-1]
        forms = (stem + "った",)
        return forms + (stem + "た",) if ICHIDAN_STEM.search(stem) else forms
    elif ending := PAST.get(promise[-1:]):
        return (promise[:-1] + ending,)
    return ()


def loose_match(promise, tick):
    """Apply the existing fallback when the verb ending cannot be determined."""
    if promise.endswith("ない"):
        prefix, endings, limit = promise[:-3], ("ていない", "でいない"), 6
    else:
        prefix, endings, limit = promise[:-2], ("た", "だ"), 4
    return (
        tick.startswith(prefix)
        and len(tick[len(prefix) :]) <= limit
        and tick.endswith(endings)
    )
