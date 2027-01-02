"""English wording of the page files, which are written in Japanese.

A page with ``"lang": "ja"`` gets the files as they are. Any other page gets
these replacements, in order; each must still be found in its file.

Left in Japanese on purpose: the words kept in records (ITEM_WORDS gives what is
shown for them) and the text of the confirmation file that the other side imports.
"""

# What is shown for the two items that records hold under their Japanese words.
ITEM_WORDS = {
    "仕様を満たすと確認した": "Confirmed: meets the requirement",
    "一緒に確認した": "Checked together",
}

INDEX = [
    ('<html lang="ja">', '<html lang="en">'),
    ('aria-label="あなたは"', 'aria-label="You are"'),
    ("<span>あなたは</span>", "<span>You are</span>"),
    (
        'title="検索：仕様・提案・実装・確認事項・動画の章を検索 (Ctrl+K)" aria-label="検索"',
        'title="Search: requirements, proposal, implementation, checks and video chapters (Ctrl+K)" aria-label="Search"',
    ),
    ('title="すべての項目に戻す"', 'title="Show all items again"'),
    (
        'title="メモ：再生位置にメモを残す (Ctrl ＋ M)" aria-label="メモ"',
        'title="Note: at the playback position (Ctrl + M)" aria-label="Note"',
    ),
    (
        'title="印刷用：表・確認・メモをすべて印刷します（PDF 保存にも使えます）" aria-label="印刷用"',
        'title="Print: the table, checks and notes (also to save a PDF)" aria-label="Print"',
    ),
    ('aria-label="表の列へ移動"', 'aria-label="Go to a column"'),
    (
        'aria-label="$spec_label・$proposal_label・${work_label}の対応表"',
        'aria-label="$spec_label, $proposal_label and implementation"',
    ),
    ('aria-label="項目を移る"', 'aria-label="Move between items"'),
    (
        'title="前の項目へ（P）" aria-label="前の項目へ"',
        'title="Previous item (P)" aria-label="Previous item"',
    ),
    (
        'title="次の項目へ（N）" aria-label="次の項目へ"',
        'title="Next item (N)" aria-label="Next item"',
    ),
    ("該当する項目がありません。", "No matching items."),
    ("列の名前を押すと、その列が開きます。", "Press a column's name to open it."),
    (
        'aria-label="動画の幅" title="ドラッグで動画の幅を変える（ダブルクリックで元に戻す）"',
        'aria-label="Video width" title="Drag to change the video width (double-click to reset)"',
    ),
    ('<div class="videoHead">動画', '<div class="videoHead">Video'),
    ("動画に追従", "Follow video"),
    ('aria-label="動作確認"', 'aria-label="Demonstration"'),
    ('aria-label="再生位置"', 'aria-label="Playback position"'),
    ('aria-label="再生" title="再生 (K)"', 'aria-label="Play" title="Play (K)"'),
    ('aria-label="消音" title="消音 (M)"', 'aria-label="Mute" title="Mute (M)"'),
    ('aria-label="音量"', 'aria-label="Volume"'),
    ('aria-label="章へ移動"', 'aria-label="Go to chapter"'),
    ('aria-label="再生速度"', 'aria-label="Playback speed"'),
    (
        'aria-label="全画面" title="全画面 (F)"',
        'aria-label="Full screen" title="Full screen (F)"',
    ),
    ("↩ 本編に戻る", "↩ Back to the main video"),
    (
        "動画を読み込めません。src の内容を確認してください。",
        "The video cannot be loaded. Check the files in src.",
    ),
    ('aria-label="会議メモ"', 'aria-label="Meeting note"'),
    (
        'placeholder="この時刻へのメモ（Ctrl ＋ M で開始、Ctrl / ⌘ ＋ Enter で保存）"',
        'placeholder="Note at this time (Ctrl + M to start, Ctrl / ⌘ + Enter to save)"',
    ),
    (">メモを保存</button>", ">Save note</button>"),
    (">別のメモとして記録</button>", ">Save as a new note</button>"),
    (">改訂を取消</button>", ">Cancel the change</button>"),
    (">メモをメールで送る</a>", ">Send notes by mail</a>"),
    (">履歴を保存 (.txt)</button>", ">Save history (.txt)</button>"),
    (">共有用に保存 (.json)</button>", ">Save to share (.json)</button>"),
    (">相手の記録を読み込む<input", ">Load the other side's records<input"),
    (">会議メモ</h2>", ">Meeting notes</h2>"),
    ('aria-label="時刻順のメモ"', 'aria-label="Notes by time"'),
    (
        '<dialog id="checkShare" aria-label="エクスポート">',
        '<dialog id="checkShare" aria-label="Export">',
    ),
    ('aria-label="閉じる"', 'aria-label="Close"'),
    ("<strong>エクスポート</strong>", "<strong>Export</strong>"),
    (
        "この版になってからのチェックと変更です。ファイルにして、相手に渡せます。",
        "Ticks and changes since this version. Save them as a file for the other side.",
    ),
    ('aria-label="ファイルの中身"', 'aria-label="File contents"'),
    (">ファイルにする</button>", ">Save as a file</button>"),
    ("<summary>これまでの記録を見る</summary>", "<summary>Show all records</summary>"),
    (
        "チェックや変更は、付けた時点でこのブラウザに残っています。保存の操作は要りません。",
        "Ticks and changes are kept in this browser as you make them. There is nothing to save.",
    ),
    (
        '<dialog id="checkPaste" aria-label="インポート">',
        '<dialog id="checkPaste" aria-label="Import">',
    ),
    ("<strong>インポート</strong>", "<strong>Import</strong>"),
    (
        "相手から届いたファイルを選んでください。ここに置いても、届いた文を貼り付けても読めます。",
        "Choose the file the other side sent. You can also drop it here or paste its text.",
    ),
    (">ファイルを選ぶ<input", ">Choose a file<input"),
    ('aria-label="届いた文"', 'aria-label="Received text"'),
    (">加える</button>", ">Add</button>"),
    (
        "今ある記録は、消えたり書き変わったりしません。",
        "Existing records are never removed or rewritten.",
    ),
    (
        '<dialog id="finder" aria-label="検索">',
        '<dialog id="finder" aria-label="Search">',
    ),
    (
        'placeholder="番号・ことば・動画の章（あいまいでも探します）"',
        'placeholder="Number, words or video chapter (near matches too)"',
    ),
    ('aria-label="検索の結果"', 'aria-label="Search results"'),
    ("↑↓ 選ぶ　Enter 開く　Esc 閉じる", "↑↓ choose　Enter open　Esc close"),
    (
        '<dialog id="picture" aria-label="図">',
        '<dialog id="picture" aria-label="Picture">',
    ),
    ("<strong>キー操作</strong>", "<strong>Keys</strong>"),
    ("次・前の仕様項目", "Next / previous item"),
    ("<dd>検索</dd>\n<dt>Ctrl ＋ M</dt>", "<dd>Search</dd>\n<dt>Ctrl ＋ M</dt>"),
    (
        "時刻付きメモ。全画面で入力中はもう一度押すと閉じます。",
        "Note at a time. Press again while typing in fullscreen to close the memo box.",
    ),
    (
        "対応するブラウザーでは全画面のメモ欄を先に閉じます。",
        "Close the fullscreen memo box first in browsers that support it.",
    ),
    ("K / 空白", "K / Space"),
    ("再生・一時停止", "Play / pause"),
    ("10秒戻る・進む", "Back / forward 10 s"),
    ("<dd>5秒戻る・進む", "<dd>Back / forward 5 s"),
    ("Ctrl または ⌥ ＋ ← / →", "Ctrl or ⌥ + ← / →"),
    ("前後の章へ", "Previous / next chapter"),
    ("0 ～ 9", "0 – 9"),
    ("先頭から10%刻みで移動", "Jump in steps of 10%"),
    ("先頭・末尾", "Start / end"),
    ("↑ / ↓ ・ M", "↑ / ↓ · M"),
    ("音量調整・消音", "Volume / mute"),
    ("速度を下げる・上げる（0.25〜4倍）", "Slower / faster (0.25x to 4x)"),
    ("停止中に1コマ戻る・進む", "One frame back / forward while paused"),
    ("全画面・小窓（対応時）", "Full screen / small window (if supported)"),
    ("次・前の動画", "Next / previous video"),
    ("Ctrl / ⌘ ＋ K ・ /", "Ctrl / ⌘ + K · /"),
    ("<dd>検索</dd>", "<dd>Search</dd>"),
    ("この一覧", "This list"),
]

VIEWER_JS = [
    ('.concat("動画")', '.concat("Video")'),
    ('button.title = labels[i]+"を開く";', 'button.title = "Open "+labels[i];'),
    (
        'button.title = labels[i]+"を"+(side === "left" ? "左" : "右")+"に畳む";',
        'button.title = "Fold "+labels[i]+" to the "+side;',
    ),
    (
        'field("番号",ref), field("分類",row.dataset.group)',
        'field("Number",ref), field("Group",row.dataset.group)',
    ),
    ('field("動画",title)', 'field("Video",title)'),
    ('["番号","分類"].includes(f.label);', '["Number","Group"].includes(f.label);'),
    (
        '(f && !["番号","分類"].includes(f.label)',
        '(f && !["Number","Group"].includes(f.label)',
    ),
    ('f.label !== "番号"', 'f.label !== "Number"'),
    ("見つかりません。", "Nothing found."),
    (
        'count+" 項目だけを表示（Ctrl+Enter）"',
        '"Show only these "+count+" (Ctrl+Enter)"',
    ),
    (
        "`「${label}」 ${count} / ${rows.length} 項目`",
        "`“${label}” ${count} / ${rows.length} items`",
    ),
    ('"図が見つかりません："', '"Picture not found: "'),
    ('[[0, "導入"]]', '[[0, "Introduction"]]'),
    ('(video.paused ? "再生" : "一時停止")', '(video.paused ? "Play" : "Pause")'),
    ('"音量 " + level', '"Volume " + level'),
    ('silent ? "消音を解除" : "消音"', 'silent ? "Unmute" : "Mute"'),
]

MARKS_JS = [
    ('"お名前を入力"', '"Your name"'),
    ('"お名前"', '"Name"'),
    (
        'name ? (company ? name + "（" + company + "）" : name) : company || "名前なし"',
        'name ? (company ? name + " (" + company + ")" : name) : company || "No name"',
    ),
    ('"ハイライト"', '"Highlight"'),
    (
        'old ? "コメントの続きを書く" : "コメントを追加"',
        'old ? "Continue the comment" : "Add a comment"',
    ),
    ('"記録");', '"Save");'),
    ('"コメント（欄の外を押すと保存します）"', '"Comment (click outside to save)"'),
    ('"この印を消す"', '"Remove this mark"'),
    ('content:"編集する"', 'content:"Edit"'),
]

MEMO_JS = [
    ('"保存された下書きをコピー"', '"Copy a saved draft"'),
    ('"行 "+refOf(item.row)', '"Row "+refOf(item.row)'),
    ("メモの記録を読めません。", "The memo record could not be read."),
    (
        'const sendFailed = "共有先に保存できませんでした。";',
        'const sendFailed = "Could not save to the shared place.";',
    ),
    (
        'const ROW_MEMOS = "行のメモ", ROW_MEMOS_END = "行のメモ / END";',
        'const ROW_MEMOS = "Row memos", ROW_MEMOS_END = "Row memos / END";',
    ),
    (
        '"上の「あなたは」を選ぶと使えます"',
        '"Choose \\"You are\\" at the top to use this"',
    ),
    (
        '"共有先に接続できません。このブラウザだけに記録しています。"',
        '"Cannot reach the shared place. Keeping records in this browser only."',
    ),
    (
        '(n.gone ? "（動画が変わりました）" : "")',
        '(n.gone ? " (the video has changed)" : "")',
    ),
    (
        '"メモ "+numberLabel(n)+"　第"+n.rev+"版"',
        '"Note "+numberLabel(n)+"　revision "+n.rev',
    ),
    ('"削除の記録"', '"Deletion record"'),
    ('"（元のメモを特定できません）"', '" (original memo uncertain)"'),
    ('"新規"', '"New"'),
    ('"この時刻から再生"', '"Play from this time"'),
    ('"　削除しました　"', '"　Deleted　"'),
    ('"元に戻す", "削除したメモを戻す"', '"Undo", "Bring the deleted note back"'),
    (
        '"ここで、どちらの会社かを選ぶと、編集できます。"',
        '"Choose your company here to edit."',
    ),
    ('"メモを編集"', '"Edit note"'),
    ('"エクスポートに入れる"', '"Include in export"'),
    (
        'button("編集", "このメモを編集", edit), button("削除", "このメモを消す"',
        'button("Edit", "Edit this note", edit), button("Delete", "Delete this note"',
    ),
    (
        '"ここで、どちらの会社かを選ぶと、削除できます。"',
        '"Choose your company here to delete."',
    ),
    (
        '"一時保存のみです。画面を離れる前に履歴を保存してください。"',
        '"Kept only for now. Save the history before you leave the page."',
    ),
    (
        '"メモとチェックは共有先にも保存されます。"',
        '"Notes and ticks are also saved to the shared place."',
    ),
    (
        '"メモとチェックは、このブラウザだけに記録します。相手と見せ合うときは、共有用に保存したファイルを渡してください。"',
        '"Notes and ticks are kept in this browser only. To show them to the other side, send the file saved for sharing."',
    ),
    (
        '"別のタブで改訂されました。入力内容は未保存です。最新版を確認してください。"',
        '"Changed in another tab. Your text is not saved. Check the latest version."',
    ),
    (
        '"ここで、どちらの会社かを選ぶと、メモが保存されます。"',
        '"Choose your company here to save notes."',
    ),
    (
        'version(item)+"を保存しました。"+info.textContent',
        'version(item)+" saved. "+info.textContent',
    ),
    (
        '"会議メモ　記録順（日時はUTC）"',
        '"Meeting notes, in order of recording (times in UTC)"',
    ),
    ('"　("+n.time.toFixed(3)+"秒)"', '"　("+n.time.toFixed(3)+" s)"'),
    (
        '"確認事項　記録順（日時はUTC）"',
        '"Checks, in order of recording (times in UTC)"',
    ),
    ('lines.push("確認事項", ...done', 'lines.push("Checks", ...done'),
    ('(project+" 読み合わせメモ")', '(project+" review notes")'),
    (
        '"この版になってから、新しいチェックや変更はありません。"',
        '"No new ticks or changes since this version."',
    ),
    (
        '"動画のメモ "+left+" 件は、チェックを外してあるので、入れていません。"',
        '"Video notes left out because they are unticked: "+left',
    ),
    ('name+" をダウンロードに置きました。"', 'name+" is in your downloads."'),
    (
        'throw "「"+title+"」で始まる文が見つかりません。届いた文を、はじめから貼り付けてください。";',
        'throw "No text starting with “"+title+"” found. Paste the received text from its beginning.";',
    ),
    (
        'throw "別の案件の文です。この資料には加えられません。";',
        'throw "This text belongs to another project and cannot be added here.";',
    ),
    (
        'throw "実装の文が、途中で切れています。";',
        'throw "An implementation text is cut off.";',
    ),
    (
        'throw "この資料にない番号です："+name;',
        'throw "This number is not in the sheet: "+name;',
    ),
    (
        'throw "実装の文を読めません："+name;',
        'throw "Cannot read the implementation text: "+name;',
    ),
    ('throw "読めない行です："+entry;', 'throw "Cannot read this line: "+entry;'),
    (
        '"新しい記録が "+out.fresh.length+" 件あります。"+(out.known ? "ほかの "+out.known+" 件は、もう入っています。" : "")',
        '"New records: "+out.fresh.length+"."+(out.known ? " Already here: "+out.known+"." : "")',
    ),
    (
        '"すべて、もう入っています。" : "記録が見つかりません。"',
        '"All of them are already here." : "No records found."',
    ),
    ('"動画 "+label(c)', '"Video "+label(c)'),
    ('"記録ではない文（加えません）："', '"Not records (not added): "'),
    ('"このファイルは読めません："', '"Cannot read this file: "'),
    ('count+" 件を加えました。"', '"Records added: "+count+"."'),
    (
        'added+"件の記録を読み込みました。"+info.textContent',
        '"Records loaded: "+added+". "+info.textContent',
    ),
    (
        '"このファイルは読み込めません。同じ動画の共有用ファイルを選んでください。"',
        '"Cannot load this file. Choose a shared file for the same video."',
    ),
    (
        'refOf(c.row)+"　実装の文　"+who(c.party)+"　変更"+(c.version ? "　（"+c.version+"）" : "")',
        'refOf(c.row)+"　Implementation text　"+who(c.party)+"　changed"+(c.version ? "　("+c.version+")" : "")',
    ),
    ('c.item || "確認"', '(c.item && shown(c.item)) || "Check"'),
    (
        '(c.on ? "✓" : "取り消し")+(c.section ? "（節でまとめて）" : "") : {add:"追加",edit:"変更",remove:"削除",order:"並べ替え"}[c.op])',
        '(c.on ? "✓" : "withdrawn")+(c.section ? " (whole section)" : "") : {add:"added",edit:"changed",remove:"removed",order:"reordered"}[c.op])',
    ),
    (
        '(c.version ? "　（"+c.version+"）" : "");',
        '(c.version ? "　("+c.version+")" : "");',
    ),
    ("src/図の名前.png", "src/name.png"),
    ('title="大きく表示"', 'title="Enlarge"'),
    ('"実装の文（Markdown）"', '"Implementation text (Markdown)"'),
    (
        '"- 項目　　(字下げして) - その下の項目　　## 見出し　　**太字**　　![説明](src/name.png)"',
        '"- point　　(indented) - sub-point　　## heading　　**bold**　　![caption](src/name.png)"',
    ),
    ('control("dropText","編集をやめる"', 'control("dropText","Discard changes"'),
    ('control("doneText","編集を終える"', 'control("doneText","Finish editing"'),
    (
        '"ここで「" + vendor + "」を選ぶと、編集できます。"',
        '"Choose " + vendor + " here to edit."',
    ),
    (
        '"ここで、どちらの会社かを選ぶと、チェックや追加ができます。"',
        '"Choose your company here to tick or add items."',
    ),
    ('"進み具合"', '"Progress"'),
    (
        '["着手",s.includes("実装") ? "実装" : "対応","ご確認","納品"]',
        '["Started","Built","Confirmed","Delivered"]',
    ),
    ('"この行の実装を編集"', '"Edit this row\'s implementation"'),
    ('"編集済み "+who(last.party)', '"Edited by "+who(last.party)'),
    (
        '"上は編集した文です。新しい版では、次の文に変わっています。"',
        '"Above is your edited text. The new version says the following."',
    ),
    (
        'control("keepText","編集した文を使う"',
        'control("keepText","Use the edited text"',
    ),
    (
        'control("takeText","新しい版の文を使う"',
        'control("takeText","Use the new version\'s text"',
    ),
    (
        'control("resetText","この版の元の文に戻す"',
        'control("resetText","Restore this version\'s text"',
    ),
    (
        '"○○を確認した（Enter で改行。欄の外を押すと保存します。相手にも見えます）"',
        '"What you checked (Enter for a new line; click outside to save; the other side sees it)"',
    ),
    ('"確認事項やメモを追加"', '"Add a check or a note"'),
    ('"確認事項（Markdown）"', '"Checks (Markdown)"'),
    ('"[ ] ○○を確認した"', '"[ ] What you checked"'),
    ('control("doneText", "編集を終える"', 'control("doneText", "Finish editing"'),
    ('control("dropText", "編集をやめる"', 'control("dropText", "Discard changes"'),
    ('"この行の確認事項を編集"', '"Edit this row\'s checks"'),
    (
        '"終わった行には、印が付きました" : "この節の終わった行に印を付ける"+(n ? "（"+n+" 行）" : "")',
        '"Finished rows are ticked" : "Tick the finished rows of this section"+(n ? " ("+n+")" : "")',
    ),
    (
        '"「"+name+"」の、終わった行に印を付ける。対応中の行と、まだの行には付きません"',
        '"Tick the finished rows of “"+name+"”. Rows in progress or not started are not ticked."',
    ),
    ('"（その後、項目が変わりました）"', '" (the item has changed since)"'),
    ('"この時の実装の文に戻す"', '"Go back to the implementation text of that time"'),
    ('"この文に戻す"', '"Use this text"'),
    ('"削除した項目を戻す"', '"Bring the removed item back"'),
    ('back.textContent = "戻す";', 'back.textContent = "Restore";'),
]

VIEWER_CSS = [
    ('content:"編集する"', 'content:"Edit"'),
    ('content:"元の文に戻す"', 'content:"Restore the text"'),
    ('content:"編集した文を使う"', 'content:"Use the edited text"'),
    ('content:"新しい版の文を使う"', 'content:"Use the new text"'),
    ('content:"できた"', 'content:"Done"'),
    ('content:"やめる"', 'content:"Cancel"'),
    ('content:"＋ 追加"', 'content:"＋ Add"'),
    ('content:"（" attr(title) "）"', 'content:" (" attr(title) ")"'),
]

FILES = {
    "index.html": INDEX,
    "viewer.js": VIEWER_JS,
    "chapter-tooltip.js": (),
    "task-signs.js": (),
    "marks.js": MARKS_JS,
    "memo.js": MEMO_JS,
    "memo-editor.js": (
        (
            '"全画面を閉じて会社を選ぶと保存できます。入力した文は残ります。"',
            '"Exit full screen and choose your company to save. Your draft stays here."',
        ),
    ),
    "viewer.css": VIEWER_CSS,
    "agreed.css": (),
    "column-print.css": (),
    "spec-table.css": (),
    "spec-table.js": (),
    "column-print.js": (),
    "excerpts.css": (),
    "paper.css": (),
    "paper.js": (
        (
            "`元の PDF（${p.name}）の ${p.page} ページ`",
            "`${p.name}, PDF page ${p.page}`",
        ),
        ('"（押すとページを開く）"', '" (press to open the page)"'),
        ('"閉じる"', '"Close"'),
        ("`（全 ${p.pages} ページ）`", "` (${p.pages} pages)`"),
    ),
    "excerpts.js": (),
    "matching-lists.css": (),
    "matching-lists.js": (),
    "row-memos.js": (
        ('"行のメモ"', '"Row memo"'),
        (
            '"メモを共有先に保存できませんでした。"',
            '"The memo could not be saved to the server."',
        ),
        (
            '"会社を選ぶまで、メモはこの欄に残ります。"',
            '"Your text stays here until you choose a company."',
        ),
        ('"＋ メモ"', '"+ Memo"'),
        ('"保存"', '"Save"'),
    ),
    "memo-threads.js": (
        (
            '"（同じ番号の" + note.occurrence + "件目）"',
            '" (entry " + note.occurrence + ")"',
        ),
    ),
}


def translate(name, text):
    """The English version of the page file *name*."""
    for old, new in FILES[name]:
        if old not in text:
            raise ValueError(f"english.py: no longer in {name}: {old!r}")
        text = text.replace(old, new)
    return text
