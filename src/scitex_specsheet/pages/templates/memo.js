"use strict";
// Meeting notes under the video. Each note is pinned to the
// playback time and chapter, and records who wrote it: the client or the vendor.
// Notes stay in this browser; "共有用に保存" and "相手のメモを読み込む" let both
// parties exchange them as a file, so each side can see the other's notes.
(() => {
  const entry = byId("entry");
  const list = byId("historyList"), info = byId("storageInfo");
  const project = document.querySelector("header small").textContent.trim();
  // Older keys omit the client. Keep them for the original viewer only.
  const parties = document.querySelector("header h1").textContent.trim();
  const client = document.querySelector('input[name=party][value=client]').parentElement.textContent.trim();
  const vendor = document.querySelector('input[name=party][value=vendor]').parentElement.textContent.trim();
  // Notes follow the project, not the file path, so a newer build in another
  // folder keeps them. v2 keys also held the path.
  // A case may start a fresh note space (case.json "notes_scope"), so earlier
  // notes in this browser are not shown.
  const extra = byId("notebook").dataset.scope;
  const filmParts = JSON.parse(byId("filmParts")?.textContent || "{}"); // file: title of its chapter
  const memoScope = film => JSON.stringify(extra ? [parties,project,film,extra] : [parties,project,film]);
  const scope = memoScope(mainSource), rowScope = memoScope("");
  const namespace = "specsheet-notes/v3/";
  const prefix = namespace + scope + "/";
  const rowPrefix = namespace + rowScope + "/";
  byId("notebook").dataset.prefix = prefix;
  const legacy = key => key.startsWith("specsheet-notes/v2/") && key.includes(scope.slice(1)+"/");
  const kinds = ["confirm","item","text"];
  const isRowState = item => typeof item?.row === "string" && kinds.includes(item.kind);
  function sameRowSpace(key) {
    if (!key.startsWith(namespace + "[")) return false;
    const end = key.lastIndexOf("]/");
    if (end < 0) return false;
    try {
      const parts = JSON.parse(key.slice(namespace.length, end + 1));
      return Array.isArray(parts) && typeof parts[2] === "string" &&
        JSON.stringify([parts[0], parts[1], "", ...parts.slice(3)]) === rowScope;
    } catch { return false; }
  }
  // Served over http by the meeting server, notes are also kept there so the
  // team sees them without copying (api/notes). Opened as a file, they stay local.
  const remote = location.protocol === "http:" || location.protocol === "https:";
  const records = new Map();
  const checkKey = n => JSON.stringify([n.kind, n.date, n.id ?? null, n.rev ?? null, n.row || "", n.item || "", n.party || "",
    ...(n.kind === "item" ? [n.op, n.text, n.from || ""] : n.kind === "text" ? [n.text, n.from] : [n.on ?? null])]);
  const identity = n => n.kind ? checkKey(n) : memoRecordKey(n);
  const brief = n => checkKey({...n,date:n.date.slice(0,16)});
  let point, temporary = false, awaitingParty = false;
  const who = p => p === "client" ? client : vendor;
  // Who is writing is chosen once at the top and remembered in this browser
  //. Until chosen, notes and checks are disabled.
  const partyKey = "specsheet-notes/party/" + JSON.stringify([parties,project]);
  const lists = [...document.querySelectorAll("ul.checks")];
  const party = () => document.querySelector("input[name=party]:checked")?.value || "";
  function applyParty() {
    const p = party();
    for (const el of document.querySelectorAll("ul.checks input,.itemTools button,.addItem,.sectionMark")) {
      el.disabled = !p || "none" in el.dataset;
      el.title = p ? el.getAttribute("aria-label") || "" : "上の「あなたは」を選ぶと使えます";
    }
    document.body.classList.toggle("noParty", !p);
    if (p) try { localStorage.setItem(partyKey, p); } catch {}
  }
  try {
    const saved = localStorage.getItem(partyKey);
    const input = saved && document.querySelector(`input[name=party][value="${saved}"]`);
    if (input) input.checked = true;
  } catch {}
  // Names of the rows in earlier versions (row_was.json). Every record, from this
  // browser, a file or the shared folder, keeps its original row for threading.
  const was = JSON.parse(byId("rowWas")?.textContent || "{}");
  const currentRow = item => {
    const now = Object.hasOwn(was, item.row) && was[item.row];
    return typeof now === "string" ? now : now?.[item.version] || item.row;
  };
  function valid(item) {
    if (item?.kind) item.row = currentRow(item);
    if (item?.kind === "confirm") return typeof item.row === "string" && typeof item.date === "string" &&
      (item.item === undefined || typeof item.item === "string") &&
      (item.section === undefined || typeof item.section === "string") &&
      typeof item.on === "boolean" && ["client","vendor"].includes(item.party);
    if (item?.kind === "item") return ["add","edit","remove","order"].includes(item.op) &&
      [item.row,item.text,item.date].every(v => typeof v === "string") && !!item.text.trim() &&
      (item.op !== "edit" || typeof item.from === "string") && ["client","vendor"].includes(item.party);
    if (item?.kind === "text") return [item.row,item.text,item.from,item.date].every(v => typeof v === "string") &&
      !!item.text.trim() && item.party === "vendor";
    return item && typeof item.text === "string" && Number.isFinite(item.time) &&
      Number.isInteger(item.id) && Number.isInteger(item.rev) && typeof item.date === "string" &&
      (typeof item.row === "string" || item.file === mainSource || filmParts[item.file] || links.some(a => a.dataset.video === item.file));
  }
  // What was saved to a file and built into the page (version control).
  const saved = JSON.parse(byId("savedRecords").textContent);
  function read() {
    try {
      const old = [];
      for (const key of Object.keys(localStorage)) {
        const samePage = key.startsWith(prefix) || legacy(key);
        if (!samePage && !sameRowSpace(key)) continue;
        const item = JSON.parse(localStorage.getItem(key));
        if (!samePage && !isRowState(item) && !(key.startsWith(rowPrefix) && isRowNote(item))) continue;
        if (!valid(item)) continue;
        if (item.kind === "confirm" && /^row-\d+$/.test(item.row)) old.push([key,item]);
        else records.set(identity(item),item);
      }
      carry(old);
    } catch { temporary = true; }
    const checksHere = new Set([...records.values()].filter(n => n.kind).map(brief));
    for (const item of saved) {
      if (!valid(item) || records.has(identity(item)) || (item.kind && checksHere.has(brief(item)))) continue;
      records.set(identity(item),item);
    }
  }
  // In earlier pages a row without a clip was known by its position. Such
  // ticks move to the row's new key once, and only when the row has that very
  // item, so that a tick never lands on another requirement.
  function carry(old) {
    const place = item => lists[Number(item.row.slice(4))];
    const fits = item => {
      const list = place(item);
      return !!list && "alone" in list.dataset && own.get(list).includes(item.item);
    };
    // Decided for all before any of them moves: the last box follows its row's items.
    const moving = new Set(old.map(o => o[1]).filter((item, i, all) =>
      fits(item) || (item.item === LAST && all.some(o => o.row === item.row && fits(o)))));
    for (const [key,item] of old) {
      if (moving.has(item)) {
        item.row = place(item).dataset.row;
        localStorage.setItem(key,JSON.stringify(item));
      }
      records.set(identity(item),item);
    }
  }
  const isRowNote = item => !!item?.row && !item.kind;
  function store(item) {
    const key = (isRowNote(item) ? rowPrefix : prefix)+item.date+"-"+Math.random();
    records.set(identity(item),item);
    try { localStorage.setItem(key,JSON.stringify(item)); } catch { temporary = true; }
    if (remote) queue(isRowNote(item) ? rowScope : scope, item);
  }
  const notes = () => [...records.values()].filter(n => !kinds.includes(n.kind));
  // Ticks and changed items, oldest first. Nothing is ever overwritten.
  const history = () => [...records.values()].filter(n => kinds.includes(n.kind)).sort((a,b) => a.date.localeCompare(b.date));
  const ticks = () => history().filter(n => n.kind === "confirm");
  const fields = {confirm:["kind","row","item","party","on","list","section","date","version"],
    item:["kind","row","op","text","from","party","date","version"],
    text:["kind","row","text","from","party","date","version"]};
  const plain = c => Object.fromEntries(fields[c.kind].filter(k => c[k] !== undefined).map(k => [k, c[k]]));
  // A note belongs to a scene, not to a second of the file: when the film is replaced, it moves with
  // its chapter. start: where the chapter began when the note was written; notes
  // without it are looked up in the chapter tables of this film and of the earlier ones (#filmWas).
  const filmTables = [...JSON.parse(byId("filmWas")?.textContent || "[]"), chapterData]; // oldest first
  const chapterAt = (table, time) => table.filter(c => c.start <= time+.002).pop();
  function placed(n) {
    if (isRowNote(n)) return {...n, row:currentRow(n)};
    if (filmParts[n.file]) { // a separate film that is a chapter of the main one now
      const c = chapterData.find(c => c.title === filmParts[n.file]);
      return c ? {...n, file:mainSource, chapter:c.title, start:c.start, time:c.start+n.time} : n;
    }
    if (n.file !== mainSource) return n;
    const known = filmTables.map(t => chapterAt(t, n.time)).find(c => c?.title === n.chapter);
    const was = Number.isFinite(n.start) ? n.start : known?.start;
    const i = chapterData.findIndex(c => c.title === n.chapter);
    if (i < 0) return was === undefined ? n : {...n, gone:true};
    const {start} = chapterData[i], end = (chapterData[i+1]?.start ?? Infinity)-.05;
    const inside = was === undefined ? 0 : Math.max(0, n.time-was);
    return {...n, start, time:Math.min(end, was === start ? n.time : start+inside)};
  }
  function timeline() {
    return groupMemos(notes(), placed).map(placed);
  }
  function readChoices(key) {
    try { return new Set(JSON.parse(localStorage.getItem(key) || "[]")); }
    catch { return new Set(); }
  }
  const choices = new Map([...new Set([scope, rowScope])].map(key => {
    const out = "specsheet-notes-left-out:"+key, inKey = "specsheet-notes-included:"+key;
    return [key, {out, inKey, leftOut:readChoices(out), included:readChoices(inKey)}];
  }));
  const choiceOf = n => choices.get(isRowNote(n) ? rowScope : scope);
  // Persist the original location so a rename, or its reversal, cannot
  // reinstate an older decision tied to the displayed row name.
  const stableChoiceKeys = n => n.legacyChoices.filter(id => id.startsWith("choice:"));
  const chosen = n => {
    const {leftOut,included} = choiceOf(n);
    const stable = stableChoiceKeys(n);
    if (stable.some(id => leftOut.has(id))) return false;
    if (stable.some(id => included.has(id))) return true;
    const key = memoKey(n);
    if (leftOut.has(key) || included.has(key)) return included.has(key);
    const placedChoices = n.legacyChoices.filter(id => id.startsWith("legacy-place:"));
    if (placedChoices.some(id => leftOut.has(id))) return false;
    if (placedChoices.some(id => included.has(id))) return true;
    if (leftOut.has(n.id) || n.legacyChoices.some(id => leftOut.has(id))) return false;
    if (!n.occurrence && (included.has(n.id) || n.legacyChoices.some(id => included.has(id)))) return true;
    return document.body.dataset.exportDefault !== "off";
  };
  function choose(item, on) {
    const {out,inKey,leftOut,included} = choiceOf(item);
    const add = on ? included : leftOut;
    const remove = on ? leftOut : included;
    const keys = stableChoiceKeys(item);
    for (const id of keys.length ? keys : [memoKey(item)]) {
      add.add(id);
      remove.delete(id);
    }
    try {
      localStorage.setItem(out, JSON.stringify([...leftOut]));
      localStorage.setItem(inKey, JSON.stringify([...included]));
    } catch { /* kept until the page closes */ }
  }
  const label = n => stamp(n.time)+"　"+(isRowNote(n) ? refOf(n.row) : n.chapter)+(n.gone ? "（動画が変わりました）" : "");
  const memoWords = n => n.text || (n.uncertain ? "削除の記録" : "");
  const uncertain = "（元のメモを特定できません）";
  const version = n => "メモ "+numberLabel(n)+"　第"+n.rev+"版"+(n.uncertain ? uncertain : "");
  function here() {
    const time = video.currentTime;
    const chapter = chapters[chapterIndex(time)];
    return {time,file:source,chapter:chapter?.title || source,start:chapter?.start,rev:1};
  }
  function start(n) {
    point = n;
    byId("saveSeparate").hidden = true;
    byId("cancelEdit").hidden = !n.id;
    byId("point").textContent = (n.id ? version(n) : "新規")+"　"+label(n);
  }
  // A new note follows the playhead until the writer starts typing.
  function follow() { if (!entry.value && !point?.id) start(here()); }
  for (const name of ["timeupdate","seeked","loadedmetadata"]) video.addEventListener(name, follow);
  const dropped = new Map();
  // A change or a removal (empty text) is a new version of the note; the old ones stay in the history.
  function keepNote(item, text) {
    read();
    const current = timeline().filter(n => item.oldKey ? n.oldKey === item.oldKey : memoKey(n) === memoKey(item)).pop();
    const thread = item.oldKey || memoKey(item);
    const last = Math.max(item.rev, ...timeline().filter(n => memoKey(n) === (current?.thread || thread)).map(n => n.rev));
    if (dropped.has(memoKey(item))) {
      dropped.set(thread, dropped.get(memoKey(item)));
      if (thread !== memoKey(item)) dropped.delete(memoKey(item));
    }
    store({time:item.time,file:item.file,row:item.row,version:item.version,chapter:item.chapter,start:item.start,id:item.id,thread,
      predecessor:item.oldKey || item.predecessor,text,date:new Date().toISOString(),party:party(),rev:last+1});
    render();
  }
  function renderStatus(failed) {
    const message = failed ? sendFailed :
      temporary ? "一時保存のみです。画面を離れる前に履歴を保存してください。" :
      remote ? (shared || "メモとチェックは共有先にも保存されます。") :
      (document.body.dataset.storageNote ?? "メモとチェックは、このブラウザだけに記録します。相手と見せ合うときは、共有用に保存したファイルを渡してください。");
    const warning = info.classList.contains("saveFault");
    if (warning === failed && info.dataset.message === message) return;
    info.classList.toggle("saveFault", failed);
    info.dataset.message = message;
    info.textContent = message;
  }

  function render() {
    renderStatus(deliveryWarnings.size > 0);
    if (list.querySelector("textarea")) return confirms();
    list.replaceChildren();
    const latest = new Map();
    for (const item of timeline()) latest.set(memoKey(item), item);

    const shown = [...latest.values()].filter(n => n.text || n.uncertain || dropped.has(memoKey(n))).sort((a,b) =>
      (a.file === mainSource ? 0 : 1) - (b.file === mainSource ? 0 : 1) || a.time-b.time || a.id-b.id);
    for (const item of shown) {
      const section = document.createElement("section");
      section.dataset.party = item.party || "vendor";
      const button = (words, label, run) => Object.assign(document.createElement("button"), {textContent:words,title:label,onclick:run});
      const key = memoKey(item);
      const jumpTo = isRowNote(item)
        ? document.createTextNode("行 "+refOf(item.row)+"　")
        : button("▶ "+label(item), "この時刻から再生", () => play(item.file,item.time));
      if (!item.text && !item.uncertain) {
        // Taken away just now, in this window: one press brings it back.
        section.append(jumpTo, "　削除しました　", button("元に戻す", "削除したメモを戻す", () => {
          const old = dropped.get(key);
          dropped.delete(key);
          keepNote(item, old);
        }));
        list.append(section);
        continue;
      }
      const meta = document.createElement("small");
      meta.textContent = who(item.party)+"　"+version(item)+"　"+new Date(item.date).toLocaleString("ja-JP");
      const body = document.createElement("p");
      body.textContent = memoWords(item);
      const edit = () => {
        if (String(getSelection()).trim() || section.querySelector("textarea")) return;
        if (!party()) return askWho("ここで、どちらの会社かを選ぶと、編集できます。");
        const box = document.createElement("textarea");
        const editDraft = draftKey(isRowNote(item) ? rowScope : scope, ["edit", item.id, item.rev, item.row]);
        const editor = document.createElement("div");
        box.value = readDraft(editDraft)?.text ?? item.text;
        box.oninput = () => writeDraft(editDraft, {text:box.value});
        box.rows = item.text.split("\n").length+1;
        box.setAttribute("aria-label", "メモを編集");
        function finish() {
          if (!box.isConnected) return;
          const text = box.value.trim();
          writeDraft(editDraft, null);
          editor.remove();
          if (text && text !== item.text) keepNote(item, text); else render();
        }
        box.onkeydown = e => {
          if (e.isComposing) return;
          if (e.key === "Escape" || (e.key === "Enter" && (e.ctrlKey || e.metaKey))) {
            e.preventDefault();
            finish();
          }
        };
        const recovery = draftRecovery(editDraft, saved => {
          if (box.value !== item.text) return false;
          box.value = saved.text;
          box.focus();
          return true;
        });
        editor.append(box);
        if (recovery) editor.append(recovery);
        saveOnEditorExit(editor, finish);
        body.replaceWith(editor);
        box.focus();
      };
      body.onclick = edit;
      const pick = document.createElement("label"), box = document.createElement("input");
      pick.className = "inExport";
      box.type = "checkbox";
      box.checked = chosen(item);
      box.onchange = () => choose(item, box.checked);
      pick.append(box, "エクスポートに入れる");
      section.append(pick, jumpTo, button("編集", "このメモを編集", edit), button("削除", "このメモを消す", () => {
        if (!party()) return askWho("ここで、どちらの会社かを選ぶと、削除できます。");
        dropped.set(key, item.text);
        keepNote(item, "");
      }), meta, body);
      list.append(section);
    }
    byId("exportNotes").disabled = byId("shareNotes").disabled = !records.size;
    confirms();
  }
  const editor = setupMemoEditor({
    refresh() {
      read();
      if (!entry.value) {
        const draft = readDraft(filmDraft);
        if (draft?.text) entry.value = draft.text;
        start(draft?.point || here());
      }
      render();
    },
    clear() {
      entry.value = "";
      awaitingParty = false;
      writeDraft(filmDraft, null);
      start(here());
      render();
    },
    saveDraft() {
      writeDraft(filmDraft, entry.value ? {text:entry.value, point} : null);
    },
    record,
    askWho: () => askWho("ここで、どちらの会社かを選ぶと、メモが保存されます。"),
  });
  function record(separate) {
    const text = entry.value.trim();
    if (!text) return;
    read();
    if (!separate && point.id && timeline().some(n => !isRowNote(n) && memoKey(n) === memoKey(point) && n.rev >= point.rev)) {
      render();
      byId("saveSeparate").hidden = false;
      info.textContent = "別のタブで改訂されました。入力内容は未保存です。最新版を確認してください。";
      return;
    }
    if (!party()) {
      awaitingParty = true;
      return editor.requestParty();
    }
    awaitingParty = false;
    const date = new Date().toISOString();
    const id = point.id && !separate ? point.id : Math.max(0,...timeline().map(n => n.id))+1;
    const {oldKey, legacyChoices, ...basePoint} = point;
    const thread = point.id && !separate ? oldKey || memoKey(point) : newMemoThread();
    const predecessor = separate ? undefined : oldKey || point.predecessor;
    const item = {...basePoint,id,thread,predecessor,text,date,party:party(),rev:separate ? 1 : point.rev};
    store(item);
    entry.value = "";
    writeDraft(filmDraft, null);
    start(here());
    render();
    info.textContent = version(item)+"を保存しました。"+info.textContent;
    return true;
  }
  function download(name, text, type) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([text],{type}));
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
  }
  const base = mainSource.replace(/\.mp4$/i,"");
  byId("exportNotes").onclick = () => {
    read();
    const lines = [parties, project, "会議メモ　記録順（日時はUTC）"];
    for (const n of timeline().filter(chosen)) lines.push("",version(n)+"　"+n.date+"　"+who(n.party),
      n.file+"　"+label(n)+"　("+n.time.toFixed(3)+"秒)",memoWords(n));
    if (history().length) lines.push("","確認事項　記録順（日時はUTC）",...history().map(c => c.date+"　"+historyLine(c)));
    download(base+"-会議メモ-"+records.size+".txt", lines.join("\n")+"\n", "text/plain;charset=utf-8");
  };
  // A case may name an address for notes (case.json "notes_mail"): the button
  // opens the reader's own mail program with every note and confirmation filled
  // in, so nothing has to be copied by hand.
  const mail = byId("notebook").dataset.mail;
  if (mail) {
    byId("mailNotes").hidden = false;
    byId("mailNotes").onclick = event => {
      read();
      const lines = [parties, project, ""];
      for (const n of timeline().filter(chosen).sort((a,b) => a.time-b.time))
        lines.push("▶ "+label(n)+"　"+who(n.party)+"　"+version(n), memoWords(n), "");
      const done = lists.flatMap(l => itemsOf(l)).flatMap(i => i.done);
      if (done.length) lines.push("確認事項", ...done.map(c => when(c.date)+"　"+historyLine(c)));
      const subject = byId("notebook").dataset.subject || (project+" 読み合わせメモ");
      event.currentTarget.href = "mailto:"+encodeURIComponent(mail)+"?subject="+encodeURIComponent(subject)+
        "&body="+encodeURIComponent(lines.join("\n"));
    };
  }
  byId("shareNotes").onclick = () => {
    read();
    const data = {format:"specsheet-notes/v2", parties, project, video:mainSource, notes:timeline().filter(chosen).map(({occurrence, oldKey, legacyChoices, ...note}) => note), checks:history().map(plain)};
    download(base+"-会議メモ-共有用.json", JSON.stringify(data,null,1)+"\n", "application/json");
  };
  function addTicks(data) {
    let added = 0;
    for (const c of Array.isArray(data.checks) ? data.checks : []) {
      if (!kinds.includes(c?.kind) || !valid(c) || records.has(identity(c))) continue;
      store({...plain(c),version:String(c.version ?? "")});
      added++;
    }
    return added;
  }
  // The other side is told by an ordinary mail:
  // one button, plain words, and the whole text in view before it is copied. The
  // page sends nothing. What comes back is pasted in below, or taken
  // into the next version from a saved file. Notes on the video go with it unless their box is emptied.
  const shareChecks = byId("shareChecks"), checkInfo = byId("checkInfo");
  const minute = d => { const t = new Date(d), two = n => String(n).padStart(2,"0");
    return t.getFullYear()+"/"+two(t.getMonth()+1)+"/"+two(t.getDate())+" "+two(t.getHours())+":"+two(t.getMinutes()); };
  // Several rows can share a number; the second one is written 3.1（2）.
  const heading = list => {
    const ref = refOf(list.dataset.row), alike = lists.filter(l => refOf(l.dataset.row) === ref);
    return ref+(alike.length > 1 && alike.indexOf(list) ? "（"+(alike.indexOf(list)+1)+"）" : "");
  };
  function letter() {
    const known = new Set(saved.filter(n => n.kind).map(brief)), blocks = [];
    for (const list of lists) {
      const all = history().filter(c => c.row === list.dataset.row && !known.has(brief(c)));
      const events = all.filter(c => c.kind !== "text");
      // A tick on an item that is gone stays in the history; there is nothing to tell about it.
      const there = new Set(itemsOf(list).map(i => i.text));
      const last = new Map();  // ticked, taken back and ticked again is one line
      for (const c of events) if (c.kind === "confirm") last.set(JSON.stringify([c.item,c.party]), c);
      const before = c => saved.filter(s => s.kind === "confirm" && s.row === c.row && s.item === c.item && s.party === c.party).pop()?.on;
      const lines = events.filter(c => c.kind === "item" || (there.has(c.item) && last.get(JSON.stringify([c.item,c.party])) === c && (c.on || before(c))))
        .map(c => (c.kind === "confirm" ? (c.on ? "✓ " : "取消 ")+c.item :
          {add:"追加 ",remove:"削除 ",edit:"変更 ",order:"並べ替え "}[c.op]+(c.op === "edit" ? c.from+" → " : "")+c.text)+
          "（"+who(c.party)+" "+minute(c.date)+"）");
      // An edited 実装 goes along whole: every line behind a bar, so that a mail
      // program cannot take the indentation away.
      const edit = all.filter(c => c.kind === "text").pop(), cell = cellOf(list.dataset.row);
      if (edit && cell && (edit.text !== cell.dataset.text || saved.some(c => c.kind === "text" && c.row === edit.row)))
        lines.push("実装 （"+who(edit.party)+" "+minute(edit.date)+"）", ...edit.text.split("\n").map(l => "｜"+l), "実装おわり");
      if (lines.length) blocks.push("■ "+heading(list)+"\n"+lines.join("\n"));
    }
    // The notes on the film travel in the same file.
    const latest = new Map();
    for (const n of timeline()) latest.set(memoKey(n), n);
    const film = [...latest.values()].filter(n => (n.text || n.uncertain) && chosen(n)).sort((a,b) => a.time-b.time).flatMap(n =>
      ["▶ "+label(n)+(n.row ? " [row:"+encodeURIComponent(n.row)+"]" : "")+"（"+who(n.party)+" "+minute(n.date)+"）",
       "[memo:"+encodeURIComponent(JSON.stringify([n.thread,n.rev,n.date,n.time,!!n.uncertain]))+"]",
       ...(n.uncertain ? ["｜"+uncertain] : []), ...n.text.split("\n").map(l => "｜"+l)]);
    if (film.length) blocks.unshift([mainSource ? FILM : ROW_MEMOS, ...film, mainSource ? FILM_END : ROW_MEMOS_END].join("\n"));
    return blocks.length ? "確認事項のお知らせ\n"+project+"\n"+pageVersion+"\n\n"+blocks.join("\n\n")+"\n" : "";
  }
  function showLetter() {
    const words = letter();
    byId("mailText").value = words || "この版になってから、新しいチェックや変更はありません。";
    byId("fileChecks").disabled = !words;
    const latest = new Map();
    for (const n of timeline()) latest.set(memoKey(n), n);
    const left = [...latest.values()].filter(n => (n.text || n.uncertain) && !chosen(n)).length;
    checkInfo.textContent = left ? "動画のメモ "+left+" 件は、チェックを外してあるので、入れていません。" : "";
  }
  if (shareChecks) shareChecks.onclick = () => {
    read();
    showLetter();
    byId("checkShare").showModal();
  };
  byId("fileChecks").onclick = () => {
    const t = minute(new Date()).replace(/\//g,"-").replace(" ","_").replace(":","");
    const name = (document.title+"_確認事項_"+t).replace(/[\\/:*?"<>|\s]+/g,"-")+".md";
    download(name, byId("mailText").value, "text/markdown;charset=utf-8");
    checkInfo.textContent = name+" をダウンロードに置きました。";
  };
