"""Japanese wording checks for promises and shared material."""

import re

from ._case import require

INTERNAL_MARKERS = (
    "社内確認用",
    "社内試作版",
    "共有不可",
    "社内限定",
    "社内試験",
    "当社試験",
)
OWN_TALLY = re.compile(
    r"\d+\s*件(?:すべて|全て|とも|中\s*\d+\s*件)?\s*(?:が|を)?\s*(?:合格|成功|通過|パス)"
)


def check_wording(text):
    found = [m for m in INTERNAL_MARKERS if m in text] + OWN_TALLY.findall(text)
    require(
        not found,
        f"review internal wording: {', '.join(found)} "
        "(a count the client gave is fine: quote it as theirs, or rephrase; "
        "--internal only for a working copy)",
    )


def read_proof_text(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp932")
        except UnicodeDecodeError:
            raise ValueError(f"{path.name}: use UTF-8 or CP932 text") from None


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
