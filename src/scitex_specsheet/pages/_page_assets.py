"""Load viewer assets and localize their text."""

from pathlib import Path

from ._case import require
from .columns import replace_anchor
from .english import translate

TEMPLATE = Path(__file__).resolve().parent / "templates"


# Download names stay in English even when the viewer displays Japanese.
MEMO_FILENAMES = (
    (
        r'const base = mainSource.replace(/\.mp4$/i,"");',
        'const filenameStem = text => text.replace(/[^A-Za-z0-9._-]+/g, "-")'
        '.replace(/^[._-]+|[._-]+$/g, "") || "specsheet";\n  '
        r'const base = filenameStem(mainSource.replace(/\.mp4$/i,""));',
    ),
    ('base+"-会議メモ-"+records.size+".txt"', 'base+"-notes-"+records.size+".txt"'),
    ('base+"-会議メモ-共有用.json"', 'base+"-notes-shared.json"'),
    (
        r'''(document.title+"_確認事項_"+t).replace(/[\\/:*?"<>|\s]+/g,"-")+".md"''',
        'filenameStem(document.title)+"-checks-"+t+".md"',
    ),
)


def page_file(name, lang):
    """Load the template, applying common download names before translating its text."""
    text = (TEMPLATE / name).read_text(encoding="utf-8")
    if name == "memo.js":
        # These fragments share one closure and one translation pass.
        draft = (TEMPLATE / "memo-drafts.js").read_text(encoding="utf-8")
        text = replace_anchor(text, "  const rowPrefix", draft + "  const rowPrefix")
        for part in ("memo-delivery.js", "memo-exchange.js", "memo-checks.js"):
            text += (TEMPLATE / part).read_text(encoding="utf-8")
        for old, new in MEMO_FILENAMES:
            require(
                text.count(old) == 1, f"{name}: download template not found: {old!r}"
            )
            text = text.replace(old, new)
    if lang != "ja":
        text = translate(name, text)
    if name == "memo.js":
        text = "\n".join((page_file("memo-editor.js", lang), page_file("memo-threads.js", lang), text))
    return text


BUTTON_WORDS = (
    (
        "相手のファイルにあるチェックと変更を、この画面に加えます",
        "Add the ticks and changes from the other side's file",
    ),
    (
        "この画面で付けたチェックと変更を、1 つのファイルにします",
        "Put your ticks and changes in one file",
    ),
    ("インポート", "Import"),
    ("エクスポート", "Export"),
)


def buttons(lang, text):
    if lang != "ja":
        for ja, en in BUTTON_WORDS:
            text = text.replace(ja, en)
    return text
