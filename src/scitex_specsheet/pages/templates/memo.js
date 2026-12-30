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
  const scope = JSON.stringify(extra ? [parties,project,mainSource,extra] : [parties,project,mainSource]);
  const prefix = "specsheet-notes/v3/" + scope + "/";
  byId("notebook").dataset.prefix = prefix;
  const legacy = key => key.startsWith("specsheet-notes/v2/") && key.includes(scope.slice(1)+"/");
  // Served over http by the meeting server, notes are also kept there so the
  // team sees them without copying (api/notes). Opened as a file, they stay local.
  const remote = location.protocol === "http:" || location.protocol === "https:";
  const records = new Map();
  const identity = n => [n.kind || "note", n.date, n.id, n.rev, n.row || "", n.item || "", n.party || "",
    ...(n.kind === "item" ? [n.op, n.text, n.from || ""] : n.kind === "text" ? [n.text, n.from] : [])].join("|");
  const brief = n => identity({...n,date:n.date.slice(0,16)})+"|"+(n.on ?? "");
  let point, temporary = false;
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
  // browser, a file or the shared folder, passes through valid() before it is used, so it
  // is read under the row's name of today; what is stored stays as it is.
  const was = JSON.parse(byId("rowWas")?.textContent || "{}");
  function valid(item) {
    const now = item && Object.hasOwn(was, item.row) && was[item.row];
    if (now) item.row = typeof now === "string" ? now : now[item.version] || item.row;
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
      (item.file === mainSource || filmParts[item.file] || links.some(a => a.dataset.video === item.file));
  }
  // What was saved to a file and built into the page (version control).
  const saved = JSON.parse(byId("savedRecords").textContent);
  function read() {
    try {
      const old = [];
      for (const key of Object.keys(localStorage)) {
        if (!key.startsWith(prefix) && !legacy(key)) continue;
        const item = JSON.parse(localStorage.getItem(key));
        if (!valid(item)) continue;
        if (item.kind === "confirm" && /^row-\d+$/.test(item.row)) old.push([key,item]);
        else records.set(identity(item),item);
      }
      carry(old);
    } catch { temporary = true; }
    // A mail keeps minutes only: what this browser still has exactly is not added again.
    const here = new Set([...records.values()].map(brief));
    for (const item of saved) if (valid(item) && !here.has(brief(item))) records.set(identity(item),item);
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
  let shared = "";
  function store(item) {
    const key = prefix+item.date+"-"+Math.random();
    records.set(identity(item),item);
    try { localStorage.setItem(key,JSON.stringify(item)); } catch { temporary = true; }
    if (remote) fetch("api/notes",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({scope,item})})
      .then(r => { shared = r.ok ? "共有先に保存しました。" : "共有先に保存できませんでした。"; render(); })
      .catch(() => { shared = "共有先に保存できませんでした。"; render(); });
  }
  async function pull() {
    if (!remote) return;
    try {
      const r = await fetch("api/notes?scope="+encodeURIComponent(scope),{cache:"no-store"});
      if (!r.ok) throw 0;
      for (const item of await r.json()) if (valid(item)) records.set(identity(item),item);
      shared = "";
    } catch { shared = "共有先に接続できません。このブラウザだけに記録しています。"; }
  }
  const kinds = ["confirm","item","text"];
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
    return notes().map(placed).sort((a,b) => a.date.localeCompare(b.date));
  }
  // Notes that stay on this page only: their box "エクスポートに入れる" is empty.
  const OUT = "specsheet-notes-left-out:"+scope, leftOut = new Set();
  try { JSON.parse(localStorage.getItem(OUT) || "[]").forEach(id => leftOut.add(id)); } catch { /* no storage: all go in */ }
  const chosen = n => !leftOut.has(n.id);
  function choose(id, on) {
    if (on) leftOut.delete(id); else leftOut.add(id);
    try { localStorage.setItem(OUT, JSON.stringify([...leftOut])); } catch { /* kept until the page closes */ }
  }
  const label = n => stamp(n.time)+"　"+n.chapter+(n.gone ? "（動画が変わりました）" : "");
  const version = n => "メモ "+n.id+"　第"+n.rev+"版";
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
  // What is written is kept as soon as the box is left, also when the page closes
  //. Changing to another window leaves the box open as it is.
  const leaving = (box, keep) => {
    let open = true;
    box.onblur = () => { if (document.activeElement !== box && open) { open = false; keep(); } };
  };
  window.addEventListener("pagehide", () => { if (document.activeElement?.matches("textarea")) document.activeElement.blur(); });
  const dropped = new Map();
  // A change or a removal (empty text) is a new version of the note; the old ones stay in the history.
  function keepNote(item, text) {
    read();
    const last = Math.max(...timeline().filter(n => n.id === item.id).map(n => n.rev));
    store({time:item.time,file:item.file,chapter:item.chapter,start:item.start,id:item.id,text,date:new Date().toISOString(),party:party(),rev:last+1});
    render();
  }
  function render() {
    if (list.querySelector("textarea")) return confirms();
    list.replaceChildren();
    const latest = new Map();
    for (const item of timeline()) latest.set(item.id, item);

    const shown = [...latest.values()].filter(n => n.text || dropped.has(n.id)).sort((a,b) =>
      (a.file === mainSource ? 0 : 1) - (b.file === mainSource ? 0 : 1) || a.time-b.time || a.id-b.id);
    for (const item of shown) {
      const section = document.createElement("section");
      section.dataset.party = item.party || "vendor";
      const button = (words, label, run) => Object.assign(document.createElement("button"), {textContent:words,title:label,onclick:run});
      const jumpTo = button("▶ "+label(item), "この時刻から再生", () => play(item.file,item.time));
      if (!item.text) {
        // Taken away just now, in this window: one press brings it back.
        section.append(jumpTo, "　削除しました　", button("元に戻す", "削除したメモを戻す", () => {
          const old = dropped.get(item.id);
          dropped.delete(item.id);
          keepNote(item, old);
        }));
        list.append(section);
        continue;
      }
      const meta = document.createElement("small");
      meta.textContent = who(item.party)+"　"+version(item)+"　"+new Date(item.date).toLocaleString("ja-JP");
      const body = document.createElement("p");
      body.textContent = item.text;
      const edit = () => {
        if (String(getSelection()).trim() || section.querySelector("textarea")) return;
        if (!party()) return askWho("ここで、どちらの会社かを選ぶと、編集できます。");
        const box = document.createElement("textarea");
        box.value = item.text;
        box.rows = item.text.split("\n").length+1;
        box.setAttribute("aria-label", "メモを編集");
        box.onkeydown = e => {
          if (!e.isComposing && (e.key === "Escape" || (e.key === "Enter" && (e.ctrlKey || e.metaKey)))) { e.preventDefault(); box.blur(); }
        };
        leaving(box, () => {
          const text = box.value.trim();
          box.remove();
          if (text && text !== item.text) keepNote(item, text); else render();
        });
        body.replaceWith(box);
        box.focus();
      };
      body.onclick = edit;
      const pick = document.createElement("label"), box = document.createElement("input");
      pick.className = "inExport";
      box.type = "checkbox";
      box.checked = chosen(item);
      box.onchange = () => choose(item.id, box.checked);
      pick.append(box, "エクスポートに入れる");
      section.append(pick, jumpTo, button("編集", "このメモを編集", edit), button("削除", "このメモを消す", () => {
        if (!party()) return askWho("ここで、どちらの会社かを選ぶと、削除できます。");
        dropped.set(item.id, item.text);
        keepNote(item, "");
      }), meta, body);
      list.append(section);
    }
    info.textContent = temporary ? "一時保存のみです。画面を離れる前に履歴を保存してください。" :
      remote ? (shared || "メモとチェックは共有先にも保存されます。") :
      "メモとチェックは、このブラウザだけに記録します。相手と見せ合うときは、共有用に保存したファイルを渡してください。";
    byId("exportNotes").disabled = byId("shareNotes").disabled = !records.size;
    confirms();
  }
  const memoButton = byId("memo"), notebook = byId("notebook");
  notebook.addEventListener("focusin", () => memoButton.setAttribute("aria-pressed", "true"));
  notebook.addEventListener("focusout", e => {
    if (!notebook.contains(e.relatedTarget)) memoButton.setAttribute("aria-pressed", "false");
  });
  memoButton.onclick = () => {
    video.pause();
    if (folded.delete(VIDEO)) layout();
    read();
    if (!entry.value) start(here());
    render();
    memoButton.setAttribute("aria-pressed", "true");
    notebook.scrollIntoView({block:"nearest"});
    entry.focus();
  };
  byId("cancelEdit").onclick = () => { entry.value = ""; start(here()); render(); };
  entry.oninput = () => {
    for (const b of list.querySelectorAll("section button:nth-child(2)")) b.disabled = !!entry.value;
  };
  function record(separate) {
    const text = entry.value.trim();
    if (!text) return;
    read();
    if (!separate && point.id && timeline().some(n => n.id === point.id && n.rev >= point.rev)) {
      render();
      byId("saveSeparate").hidden = false;
      info.textContent = "別のタブで改訂されました。入力内容は未保存です。最新版を確認してください。";
      return;
    }
    if (!party()) return askWho("ここで、どちらの会社かを選ぶと、メモが保存されます。");
    const date = new Date().toISOString();
    const id = point.id && !separate ? point.id : Math.max(0,...timeline().map(n => n.id))+1;
    const item = {...point,id,text,date,party:party(),rev:separate ? 1 : point.rev};
    store(item);
    entry.value = "";
    start(here());
    render();
    info.textContent = version(item)+"を保存しました。"+info.textContent;
    // Saved: the keys belong to the video again, so that Space goes on.
    document.activeElement?.blur();
  }
  // Leaving the box has saved the note already when the button is pressed: the button must
  // not keep the keys, or Space does not start the film again.
  byId("record").onclick = () => { record(false); if (!entry.value) byId("record").blur(); };
  entry.onblur = () => { if (document.activeElement !== entry) record(false); };
  byId("saveSeparate").onclick = () => record(true);
  entry.onkeydown = e => {
    if (!e.isComposing && (e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      byId("record").click();
    }
  };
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
      n.file+"　"+label(n)+"　("+n.time.toFixed(3)+"秒)",n.text);
    if (history().length) lines.push("","確認事項　記録順（日時はUTC）",...history().map(c => c.date+"　"+historyLine(c)));
    download(base+"-会議メモ-"+records.size+".txt", lines.join("\n")+"\n", "text/plain;charset=utf-8");
  };
  // A case may name an address for notes (case.json "notes_mail"): the button
  // opens the reader's own mail program with every note and confirmation filled
  // in, so nothing has to be copied by hand.
  const mail = byId("notebook").dataset.mail;
  if (mail) {
    byId("mailNotes").hidden = false;
    byId("mailNotes").onclick = () => {
      read();
      const lines = [parties, project, ""];
      for (const n of notes().filter(chosen).sort((a,b) => a.time-b.time))
        lines.push("▶ "+label(n)+"　"+who(n.party)+"　"+version(n), n.text, "");
      const done = lists.flatMap(l => itemsOf(l)).flatMap(i => i.done);
      if (done.length) lines.push("確認事項", ...done.map(c => when(c.date)+"　"+historyLine(c)));
      const subject = byId("notebook").dataset.subject || (project+" 読み合わせメモ");
      location.href = "mailto:"+encodeURIComponent(mail)+"?subject="+encodeURIComponent(subject)+
        "&body="+encodeURIComponent(lines.join("\n"));
    };
  }
  byId("shareNotes").onclick = () => {
    read();
    const data = {format:"specsheet-notes/v2", parties, project, video:mainSource, notes:timeline().filter(chosen), checks:history().map(plain)};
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
    const known = new Set(saved.map(brief)), blocks = [];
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
    for (const n of timeline()) latest.set(n.id, n);
    const film = [...latest.values()].filter(n => n.text && chosen(n)).sort((a,b) => a.time-b.time).flatMap(n =>
      ["▶ "+label(n)+"（"+who(n.party)+" "+minute(n.date)+"）", ...n.text.split("\n").map(l => "｜"+l)]);
    if (film.length) blocks.unshift([FILM, ...film, FILM_END].join("\n"));
    return blocks.length ? "確認事項のお知らせ\n"+project+"\n"+pageVersion+"\n\n"+blocks.join("\n\n")+"\n" : "";
  }
  function showLetter() {
    const words = letter();
    byId("mailText").value = words || "この版になってから、新しいチェックや変更はありません。";
    byId("fileChecks").disabled = !words;
    const left = new Set(timeline().filter(n => !chosen(n)).map(n => n.id));
    for (const id of left) if (!timeline().filter(n => n.id === id).pop().text) left.delete(id);
    checkInfo.textContent = left.size ? "動画のメモ "+left.size+" 件は、チェックを外してあるので、入れていません。" : "";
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
  // The text of the other side, read line by line:
  // quoted, wrapped or between other words. Every record is understood before one
  // is added, a record is never added twice, and nothing here is overwritten.
  const bare = t => t.replace(/\s/g,"");
  const joined = parts => parts.reduce((o,l) => o+(/[\x21-\x7e]$/.test(o) && /^[\x21-\x7e]/.test(l) ? " " : "")+l, "");
  const FILM = "動画へのメモ", FILM_END = "動画へのメモおわり";
  const signs = {"✓":"tick","取消":"untick","追加":"add","変更":"edit","削除":"remove","実装":"text"};
  function parsed(entry) {
    const gap = entry.indexOf(" "), rest = entry.slice(gap+1), at = rest.lastIndexOf("（");
    const m = gap > 0 && at >= 0 && /^（([^（）]*?)(\d{4})\/(\d\d)\/(\d\d)(\d\d):(\d\d)）$/.exec(bare(rest.slice(at)));
    return m ? {kind:signs[entry.slice(0,gap)],text:rest.slice(0,at).trim(),who:m[1],time:new Date(m[2],m[3]-1,m[4],m[5],m[6]).getTime()} : null;
  }
  function reading(words) {
    const title = "確認事項のお知らせ", rest = [], groups = [];
    const lines = words.split(/\r?\n/).map(l => l.replace(/^[>＞\s]+/,"").trim());
    const from = lines.indexOf(title);
    if (from < 0) throw "「"+title+"」で始まる文が見つかりません。届いた文を、はじめから貼り付けてください。";
    if (!bare(words).includes(bare(project.split("　 /　 ")[0]))) throw "別の案件の文です。この資料には加えられません。";
    rest.push(...lines.slice(0,from).filter(Boolean));
    let group = null, head = 2, body = null, top = "", film = null;  // the title is followed by the project and the version
    const noted = [];
    for (const l of lines.slice(from+1)) {
      if (film) {
        const m = /^▶ ((?:\d+:)?\d+:\d\d)　(.*)（([^（）]*?) ?(\d{4})\/(\d\d)\/(\d\d) (\d\d):(\d\d)）$/.exec(l);
        if (l === FILM_END) film = null;
        else if (m) noted.push({time:m[1].split(":").reduce((a,b) => a*60+Number(b),0),chapter:m[2],who:m[3],
          date:new Date(m[4],m[5]-1,m[6],m[7],m[8]).toISOString(),lines:[]});
        else if (l.startsWith("｜") && noted.length) noted.at(-1).lines.push(l.slice(1));
        else if (l) rest.push(l);
        continue;
      }
      if (l === FILM) { film = true; continue; }
      if (body) {  // an edited 実装, up to its end; a line without the bar was wrapped by a mail program
        if (l === "実装おわり") body = null;
        else if (l.startsWith("｜")) body.push(l.slice(1));
        else if (l && body.length) body.push(joined([body.pop(),l]));
        continue;
      }
      if (l === title) break;  // an older mail quoted below
      if (l.startsWith("■ ")) groups.push(group = {heading:l.slice(2).trim(),entries:[]});
      else if (!l) continue;
      else if (!group) { top += l; if (head) head--; else rest.push(l); }
      else if (group.entries.length && !parsed(joined(group.entries.at(-1)))) group.entries.at(-1).push(l);
      else if (signs[l.split(" ")[0]]) group.entries.push([l]);
      else rest.push(l);
      const entry = group?.entries.at(-1);
      if (entry && !entry.body && parsed(joined(entry))?.kind === "text") body = entry.body = [];
    }
    if (body) throw "実装の文が、途中で切れています。";
    const have = new Set(history().map(brief)), fresh = [];
    let known = 0, order = 0, id = Math.max(0,...timeline().map(n => n.id));
    for (const n of noted) {
      const text = n.lines.join("\n").trim();
      if (!text) continue;
      if (timeline().some(o => o.date.slice(0,16) === n.date.slice(0,16) && bare(o.text) === bare(text))) { known++; continue; }
      fresh.push({time:n.time,file:mainSource,chapter:n.chapter,rev:1,id:++id,text,date:n.date,party:bare(n.who) === bare(client) ? "client" : "vendor"});
    }
    for (const {heading:name,entries} of groups) {
      const list = lists.find(l => bare(heading(l)) === bare(name));
      if (!list) throw "この資料にない番号です："+name;
      const row = list.dataset.row;
      let items = itemsOf(list).filter(i => !i.last && !i.together).map(i => i.text);
      const find = text => [...items,LAST,...("every" in list.dataset ? [TOGETHER] : [])].find(i => bare(i) === bare(text));
      for (const parts of entries) {
        const entry = joined(parts), p = parsed(entry), side = p && {[bare(client)]:"client",[bare(vendor)]:"vendor"}[p.who];
        if (!side) throw "読めない行です："+entry;
        // Lines are in order; the text itself keeps minutes only.
        const stamp = {row,party:side,date:new Date(p.time+Math.min(++order,59999)).toISOString(),version:"届いた文"};
        const near = history().filter(c => c.row === row && c.party === side && c.date.slice(0,16) === stamp.date.slice(0,16));
        let c;
        if (p.kind === "text") {
          const cell = cellOf(row), text = parts.body.join("\n");
          if (side !== "vendor" || !cell || !text.trim()) throw "実装の文を読めません："+name;
          if (near.some(n => n.kind === "text" && bare(n.text) === bare(text))) { known++; continue; }
          // Written on another version of the page: what it was based on is not known here.
          c = {kind:"text",text,from:bare(top).includes(bare(pageVersion)) ? cell.dataset.text : "",...stamp};
        } else if (p.kind === "tick" || p.kind === "untick") {
          const on = p.kind === "tick";
          if (near.some(n => n.kind === "confirm" && n.on === on && bare(n.item || "") === bare(p.text))) { known++; continue; }
          let item = find(p.text);
          if (!item) {
            // An older version of the page had other items: keep the line together with its mark.
            if (!on) continue;
            const line = {kind:"item",op:"add",text:p.text,...stamp};
            if (!have.has(brief(line))) { have.add(brief(line)); fresh.push(line); }
            items = [...items,p.text];
            item = p.text;
            stamp.date = new Date(p.time+Math.min(++order,59999)).toISOString();
          }
          c = {kind:"confirm",item,on,...(item === LAST ? {list:items} : {}),...stamp};
        } else {
          c = {kind:"item",op:p.kind,text:p.text,...stamp};
          if (p.kind === "edit") {
            if (near.some(n => n.op === "edit" && bare(n.from+"→"+n.text) === bare(p.text))) { known++; continue; }
            // An item may hold an arrow itself: prefer the split whose left side is an item.
            const cuts = [...p.text].flatMap((x,i,all) => x === "→" ? [[all.slice(0,i).join("").trim(),all.slice(i+1).join("").trim()]] : []).filter(x => x[0] && x[1]);
            if (!cuts.length) throw "読めない行です："+entry;
            const [was,now] = cuts.find(x => find(x[0])) || cuts[0];
            Object.assign(c,{from:find(was) || was,text:now});
          } else if (near.some(n => n.op === p.kind && bare(n.text) === bare(p.text))) { known++; continue; }
          else if (p.kind === "remove") c.text = find(p.text) || p.text;
          const old = c.op === "edit" ? c.from : c.text;
          if (c.op === "add") { if (!items.includes(c.text)) items = [...items,c.text]; }
          else { const put = c.op === "edit" && !items.includes(c.text) ? [c.text] : []; items = items.flatMap(i => i === old ? put : [i]); }
        }
        if (have.has(brief(c))) { known++; continue; }
        have.add(brief(c));
        fresh.push(c);
      }
    }
    return {fresh,known,rest};
  }
  let ready = [];
  function preview() {
    const words = byId("pasteText").value, say = byId("pasteInfo"), left = byId("pasteRest");
    let out = {fresh:[],known:0,rest:[]};
    say.textContent = "";
    if (words.trim()) try {
      read();
      out = reading(words);
      say.textContent = out.fresh.length ? "新しい記録が "+out.fresh.length+" 件あります。"+(out.known ? "ほかの "+out.known+" 件は、もう入っています。" : "") :
        out.known ? "すべて、もう入っています。" : "記録が見つかりません。";
    } catch (e) {
      if (typeof e !== "string") throw e;
      say.textContent = e;
    }
    ready = out.fresh;
    byId("pasteList").replaceChildren(...ready.map(c => {
      const li = document.createElement("li");
      li.textContent = when(c.date)+"　"+(c.kind ? historyLine({...c,version:""}) : "動画 "+label(c)+"　"+who(c.party)+"　"+c.text);
      return li;
    }));
    left.hidden = !out.rest.length;
    left.textContent = "記録ではない文（加えません）："+out.rest.join(" / ");
    byId("pasteAdd").disabled = !ready.length;
  }
  byId("pasteText").oninput = preview;
  async function take(file) {
    if (!file) return;
    byId("pasteText").value = file.size < 5e6 ? await file.text() : "";
    preview();
    if (!byId("pasteText").value.trim()) byId("pasteInfo").textContent = "このファイルは読めません："+file.name;
  }
  byId("pasteFile").onchange = e => { const file = e.target.files[0]; take(file); e.target.value = ""; };
  byId("checkPaste").ondragover = e => e.preventDefault();
  byId("checkPaste").ondrop = e => { if (e.dataTransfer.files.length) { e.preventDefault(); take(e.dataTransfer.files[0]); } };
  if (byId("pasteChecks")) byId("pasteChecks").onclick = () => {
    byId("pasteText").value = "";
    preview();
    byId("checkPaste").showModal();
    byId("pasteFile").focus();
  };
  byId("pasteAdd").onclick = () => {
    preview();  // again, in case another tab has added some meanwhile
    const count = ready.length;
    ready.forEach(store);
    render();
    byId("pasteText").value = "";
    preview();
    byId("pasteInfo").textContent = count+" 件を加えました。";
  };
  byId("importNotes").onchange = async e => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    read();
    let added = 0;
    try {
      const data = JSON.parse(await file.text());
      if (data.format !== "specsheet-notes/v2" || data.video !== mainSource || !Array.isArray(data.notes)) throw 0;
      const have = new Set(timeline().map(n => n.date+"\n"+n.text));
      // Imported notes are renumbered after ours; their own versions stay together.
      const offset = Math.max(0,...timeline().map(n => n.id));
      const ids = new Map();
      for (const n of data.notes) {
        if (!valid(n) || have.has(n.date+"\n"+n.text)) continue;
        if (!ids.has(n.id)) ids.set(n.id, offset+ids.size+1);
        const party = n.party === "client" ? "client" : "vendor";
        store({time:n.time,file:n.file,chapter:String(n.chapter ?? ""),start:n.start,rev:n.rev,id:ids.get(n.id),
               text:n.text,date:n.date,party});
        added++;
      }
      added += addTicks(data);
      render();
      info.textContent = added+"件の記録を読み込みました。"+info.textContent;
    } catch {
      info.textContent = "このファイルは読み込めません。同じ動画の共有用ファイルを選んでください。";
    }
  };
  // The checklist of each requirement. Both sides tick from
  // top to bottom; a tick can be taken back. Nothing is overwritten: every tick
  // and untick stays in the history with who, when and the page version.
  const pageVersion = document.querySelector("header .version")?.textContent.trim() || "";
  const when = d => new Date(d).toLocaleString("ja-JP",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"});
  const refOf = key => document.querySelector(`article[data-row="${CSS.escape(key)}"] strong`)?.textContent || key;
  const historyLine = c => c.kind === "text" ? refOf(c.row)+"　実装の文　"+who(c.party)+"　変更"+(c.version ? "　（"+c.version+"）" : "") :
    refOf(c.row)+"　"+(c.kind === "confirm" ? c.item || "確認" :
      c.op === "edit" ? c.from+" → "+c.text : c.text)+"　"+who(c.party)+"　"+
    (c.kind === "confirm" ? (c.on ? "✓" : "取り消し")+(c.section ? "（節でまとめて）" : "") : {add:"追加",edit:"変更",remove:"削除",order:"並べ替え"}[c.op])+
    (c.version ? "　（"+c.version+"）" : "");
  const own = new Map(lists.map(l => [l, [...l.querySelectorAll("input")].slice(0,-1).map(i => i.dataset.item)]));
  const LAST = "仕様を満たすと確認した", TOGETHER = "一緒に確認した";
  const same = (a,b) => a.length === b.length && a.every(x => b.includes(x));
  // The items of a row now: the document's own list, then every change in order.
  // A tick belongs to the wording it was made on: a new, reworded or restored
  // item is open. The last box speaks for the whole list, so it is open again
  // once the list differs from the one that was confirmed.
  function itemsOf(list) {
    const row = list.dataset.row, events = history().filter(c => c.row === row);
    const items = [...own.get(list)], since = new Map(), state = new Map();
    for (const c of events) {
      if (c.kind === "text") continue;
      if (c.kind === "confirm") { state.set(JSON.stringify([c.item,c.party]), c); continue; }
      if (c.op === "order") {
        let keys = [];
        try { keys = JSON.parse(c.text); } catch {}
        const rank = t => (keys.indexOf(t) + 1) || keys.length + 1;
        items.sort((a, b) => rank(a) - rank(b));
        continue;
      }
      since.set(c.text, c.date);
      const at = items.indexOf(c.op === "edit" ? c.from : c.text);
      if (c.op === "add") { if (at < 0) items.push(c.text); }
      else if (at >= 0) items.splice(at, 1, ...(c.op === "edit" && !items.includes(c.text) ? [c.text] : []));
      // a reworded line whose default is gone stays, at the end
      else if (c.op === "edit" && !items.includes(c.text)) items.push(c.text);
    }
    const marks = text => ["client","vendor"].map(p => state.get(JSON.stringify([text,p]))).filter(c => c?.on);
    // A row without items of its own has one box, always first.
    // It is no part of the list that the last box speaks for.
    const first = "every" in list.dataset ? [{row,text:TOGETHER,together:true,done:marks(TOGETHER)}] : [];
    if (!items.length) return first;
    const last = marks(LAST), fits = c => !c.list || same(c.list, items);
    return [...first, ...items.map(text => ({row,text,done:marks(text).filter(c => c.date > (since.get(text) || ""))})),
      {row,text:LAST,last:true,items,done:last.filter(fits),stale:last.filter(c => !fits(c))}];
  }
  // 実装 is Markdown. The same marks as render_marks() in
  // build.py; everything is escaped first, so HTML in a text stays text.
  function marks(raw) {
    const safe = raw.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#x27;");
    const picture = l => /^[ \t\u3000]*!\[([^\]\n]+)\]\(src\/([A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:png|jpe?g|svg))\)[ \t]*$/.exec(l);
    const state = l => /^\*\*状態：([^*\n]+)\*\*$/.exec(l), day = t => /^(.*\S)[ \u3000]*（(\d{4}-\d\d-\d\d)）[ \t]*$/.exec(t);
    // How far a row is belongs to the whole row, not to this cell: only a hidden mark stays here,
    // drawSteps shows it in the grey band beside the row number.
    const steps = s => '<i hidden data-state="'+s+'"></i>';
    // 「[x] …」 and 「[ ] …」 show as done and not done.
    // 「[x] …」 and 「[ ] …」 show as done and not done; sub lines step in at any depth
    const item = (t, under) => {
      const d = day(t), text = d ? d[1] : t, box = /^(?:[-*・] +)?\[([ xX]?)\] *(.*)$/.exec(text);
      return "<li"+(d ? ' title="'+d[2]+'"' : "")+(box ? ' style="list-style:none'+(under ? "" : ";margin-left:-1.2em")+'">'+(box[1].trim() ? "☑ " : "☐ ")+box[2] : ">"+text);
    };
    const lines = safe.split("\n").map(l => picture(l) || state(l) ? l : l.replace(/\*\*([^*\n]+)\*\*/g,"<b>$1</b>")), text = lines.join("\n");
    const point = l => /^([ \t\u3000]*)(?:・\s*|[-*] +|(?=\[[ xX]?\] ))(.*)$/.exec(l);
    if (!lines.some(l => point(l) || l.startsWith("## ") || picture(l) || state(l))) return "<p>"+text+"</p>";
    const blocks = [];
    let plain = [], points = [];
    const close = () => {
      if (plain.join("").trim()) blocks.push("<p>"+plain.join("\n").trim()+"</p>");
      const days = points.map(([t]) => day(t)?.[2]).filter(Boolean).sort();
      if (days.length && blocks.at(-1)?.startsWith("<h4>")) blocks.push(blocks.pop().replace("<h4>",'<h4 title="'+days.at(-1)+'">'));
      // Every deeper line stands one step further in, to any depth.
      let html = "", open = [];
      for (const [t, wide] of points) {
        while (open.length > 1 && wide < open.at(-1)) { html += "</li></ul>"; open.pop(); }
        if (!open.length) { html += '<ul class="points">'; open.push(wide); }
        else if (wide > open.at(-1)) { html += "<ul>"; open.push(wide); }
        else html += "</li>";
        html += item(t, open.length > 1 || wide > 0);
      }
      if (open.length) blocks.push(html+"</li></ul>".repeat(open.length));
      plain = []; points = [];
    };
    for (const l of lines) {
      const p = point(l), pic = picture(l);
      if (p) { if (plain.length) close(); points.push([p[2], p[1].replace(/[\t\u3000]/g, "  ").length]); }
      else if (l.startsWith("## ")) { close(); blocks.push("<h4>"+l.slice(3).trim()+"</h4>"); }
      else if (state(l)) { close(); const s = state(l)[1]; blocks.push(steps(s)); }
      else if (pic) {
        close();
        blocks.push('<figure class="pic"><button type="button" title="大きく表示"><img src="src/'+pic[2]+'" alt="'+pic[1]+'"></button><figcaption>'+pic[1]+"</figcaption></figure>");
      }
      else { if (points.length) close(); plain.push(l); }
    }
    close();
    return blocks.join("");
  }
  const cells = [...document.querySelectorAll(".own")];
  const cellOf = row => cells.find(c => c.dataset.row === row);
  // What a cell says now: the version's own text, or the last edit made on it.
  // When the version's text changed after the edit, both are kept until we choose.
  function textOf(cell) {
    const built = cell.dataset.text;
    const last = history().filter(c => c.kind === "text" && c.row === cell.dataset.row).pop();
    if (!last || last.text === built) return {text:built};
    return last.from === built ? {text:last.text,last} : {text:last.text,last,clash:true};
  }
  function setText(cell, text) {
    read();
    store({kind:"text",row:cell.dataset.row,text,from:cell.dataset.text,party:party(),date:new Date().toISOString(),version:pageVersion});
    render();
  }
  function editText(cell) {
    const now = textOf(cell).text, box = document.createElement("textarea"), tools = document.createElement("div");
    let open = true;
    const close = keep => {
      if (!open) return;
      open = false;
      const text = box.value.replace(/\r\n/g,"\n").replace(/\s+$/,"");
      cell.dataset.shown = "";
      cell.replaceChildren();
      if (keep && text.trim() && text !== now) setText(cell, text);
      else render();
    };
    box.value = now;
    box.rows = Math.max(5, now.split("\n").length+1);
    box.setAttribute("aria-label","実装の文（Markdown）");
    box.title = "- 項目　　(字下げして) - その下の項目　　## 見出し　　**太字**　　![説明](src/図の名前.png)";
    box.onkeydown = e => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); close(true); }
      else if (e.key === "Escape") { e.preventDefault(); if (box.value === now) close(false); }  // never drops what was written
    };
    box.onblur = () => { if (document.activeElement !== box) close(true); };
    tools.className = "ownTools open";
    const drop = control("dropText","編集をやめる",() => close(false));
    drop.onpointerdown = e => e.preventDefault();  // before the field loses the focus and keeps the text
    tools.append(control("doneText","編集を終える",() => close(true)), drop);
    cell.replaceChildren(box, tools);
    drawTexts();
    // The whole editor fits the window, so a long text scrolls inside it and できた stays in sight.
    box.setSelectionRange(0,0);
    box.focus({preventScroll:true});
    box.scrollTop = 0;
    const view = sheet.getBoundingClientRect(), top = view.top+document.querySelector(".columns").offsetHeight+12;
    const at = cell.getBoundingClientRect();
    if (at.top < top || at.bottom > view.top+sheet.clientHeight-8) sheet.scrollTop += at.top-top;
  }
  // Nobody chosen yet: say where to choose, and go on by itself once that is done.
  const hint = byId("whoHint"), side = document.querySelector("header .party");
  let waiting = null, hintEnds;
  // In a client's copy nothing about editing shows until the vendor is chosen.
  const mayEdit = () => party() ? party() === "vendor" : document.body.dataset.own !== undefined;
  function askWho(words) {
    const box = side.getBoundingClientRect();
    hint.textContent = words;
    hint.style.left = Math.max(8, box.left)+"px";
    hint.style.top = box.bottom+8+"px";
    hint.hidden = false;
    clearTimeout(hintEnds);
    hintEnds = setTimeout(() => { hint.hidden = true; waiting = null; }, 15000);
  }
  function wantEdit(cell) {
    if (!mayEdit() || cell.querySelector("textarea")) return;
    if (party()) return editText(cell);
    waiting = cell;
    askWho("ここで「" + vendor + "」を選ぶと、編集できます。");
  }
  for (const cell of cells) cell.ondblclick = () => wantEdit(cell);
  document.addEventListener("pointerdown", e => {
    if (!party() && e.target.closest?.(".todo .cellBody")) askWho("ここで、どちらの会社かを選ぶと、チェックや追加ができます。");
  });
  side.addEventListener("change", () => {
    const cell = waiting;
    hint.hidden = true;
    waiting = null;
    if (cell && party() === "vendor") editText(cell);
    if (entry.value.trim() && document.activeElement !== entry) record(false);
  });
  // The steps are under 8 pt in print: the validator then reads them as our label, not as words
  // of the 仕様書.
  document.head.append(Object.assign(document.createElement("style"), {textContent: `
.cellHead ol.steps{display:flex;list-style:none;margin:4px 0 1px;padding:0;max-width:230px;font-size:11px;line-height:1.3;color:#7a8794}
.cellHead ol.steps li{flex:1;position:relative;padding:15px 0 0;margin:0;text-align:center;white-space:nowrap}
.cellHead ol.steps li::before{content:"";position:absolute;top:1px;left:50%;width:9px;height:9px;margin-left:-6.5px;border:2px solid #C3CDD6;border-radius:50%;background:#fff}
.cellHead ol.steps li+li::after{content:"";position:absolute;top:6px;right:calc(50% + 6.5px);width:calc(100% - 13px);height:3px;background:#DDE4EA}
.cellHead ol.steps li.on{color:#142F49;font-weight:600}
.cellHead ol.steps li.on::before{background:#142F49;border-color:#142F49}
.cellHead ol.steps li.on+li.on::after,.cellHead ol.steps li.on+li.now::after{background:#142F49}
.cellHead ol.steps li.now{color:#8A5A1C;font-weight:600}
.cellHead ol.steps li.now::before{border-color:#B07A35;background:#FFF3D6}
@media print{.cellHead ol.steps{font-size:10px}.cellHead ol.steps li::before,.cellHead ol.steps li+li::after{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
`}));
  // The steps fill up from left to right; the client's own mark on the last check line fills the third.
  function drawSteps(row, seen) {
    const cell = cellOf(row), head = cell?.closest("article")?.querySelector(".cellHead");
    const s = cell?.querySelector("[data-state]")?.dataset.state;
    if (!head) return;
    head.querySelector("ol.steps")?.remove();
    if (!s) return;
    const built = ["実装した","対応した"].includes(s), far = built ? (seen ? 3 : 2) : ["まだ実装していない","まだ対応していない"].includes(s) ? 0 : 1;
    const list = Object.assign(document.createElement("ol"), {className: "steps"});
    list.setAttribute("aria-label", "進み具合");
    ["着手",s.includes("実装") ? "実装" : "対応","ご確認","納品"].forEach((name, n) =>
      list.append(Object.assign(document.createElement("li"), {textContent: name, className: n < far ? "on" : n === far ? "now" : ""})));
    head.append(list);
  }
  function drawTexts() {
    const ours = party() === "vendor";
    for (const cell of cells) {
      const writing = !!cell.querySelector("textarea");
      // Always in sight at the top of the cell, also before anyone is chosen: a button
      // that waits for the pointer at the end of a long text is never found.
      const head = cell.closest("article>div").querySelector(".cellHead"), shown = head.querySelector(".editText");
      if (!mayEdit() || writing) shown?.remove();
      else if (!shown) head.append(control("editText","この行の実装を編集",() => wantEdit(cell)));
      if (writing) continue;
      const {text,last,clash} = textOf(cell), both = clash && ours;
      const by = last && !(clash && !ours) ? "編集済み "+who(last.party)+" "+when(last.date) : "";
      const shape = JSON.stringify([text,by,both,ours]);
      if (cell.dataset.shown === shape) continue;
      cell.dataset.shown = shape;
      cell.innerHTML = Object.entries(words).reduce((html, [a, b]) => html.replaceAll("「"+a+"」", "「"+b+"」"),
        marks(clash && !ours ? cell.dataset.text : text));
      if (both) {
        const box = document.createElement("div"), title = document.createElement("strong"), pick = document.createElement("div");
        box.className = "clash";
        title.textContent = "上は編集した文です。新しい版では、次の文に変わっています。";
        box.innerHTML = marks(cell.dataset.text);
        pick.className = "ownTools";
        pick.append(control("keepText","編集した文を使う",() => setText(cell, text)), control("takeText","新しい版の文を使う",() => setText(cell, cell.dataset.text)));
        box.prepend(title);
        box.append(pick);
        cell.append(box);
      }
      if (!ours && !by) continue;
      const tools = document.createElement("div"), note = document.createElement("small");
      tools.className = "ownTools";
      note.dataset.by = by;
      tools.append(note);
      if (ours && last && !clash) tools.append(control("resetText","この版の元の文に戻す",() => setText(cell, cell.dataset.text)));
      cell.append(tools);
    }
  }
  const change = data => {
    read();
    store({kind:"item",...data,party:party(),date:new Date().toISOString(),version:pageVersion});
    render();
  };
  function control(name, label, action) {
    const b = document.createElement("button");
    b.className = name;
    b.setAttribute("aria-label", label);
    b.onclick = action;
    return b;
  }
  // One text field in place: Enter or leaving it keeps the text, Esc drops it.
  function write(place, value, keep) {
    const box = document.createElement("textarea");
    let open = true;
    const grow = () => { box.rows = Math.max(3, box.value.split("\n").length + 1); };
    const close = save => {
      if (!open) return;
      open = false;
      const text = box.value.replace(/\r\n/g, "\n").trim();
      box.remove();
      place.hidden = false;
      if (save && text && text !== value) keep(text);
      else render();
    };
    box.value = value;
    grow();
    box.oninput = grow;
    box.placeholder = "○○を確認した（Enter で改行。欄の外を押すと保存します。相手にも見えます）";
    box.setAttribute("aria-label", box.placeholder);
    box.onkeydown = e => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); close(true); }
      else if (e.key === "Escape") { e.preventDefault(); if (box.value === value) close(false); }
    };
    box.onblur = () => { if (document.activeElement !== box) close(true); };
    place.hidden = true;
    place.after(box);
    box.focus();
  }
  const add = new Map(lists.map(list => {
    const button = control("addItem", "確認事項やメモを追加", () => write(button, "", text => {
      if (text !== LAST && !itemsOf(list).some(i => i.text === text)) change({row:list.dataset.row,op:"add",text});
      else render();
    }));
    list.after(button);
    return [list, button];
  }));
  // The whole cell as one Markdown text, like 実装: a line that
  // starts with [ ] or [x] is one box, the lines under it belong to it. Saving writes
  // the same records as before (add, change, remove, tick), so nothing is overwritten.
  const BOX = /^ ?(?:[-*・]\s*)?[\[［]\s*([xXｘ✓]?)\s*[\]］]\s?(.*)$/;
  function boxes(text) {
    const found = [];
    for (const l of text.replace(/\r\n/g, "\n").split("\n")) {
      const m = BOX.exec(l);
      if (m) found.push({text: m[2], on: !!m[1]});
      else if (found.length) found.at(-1).text += "\n" + l;
      else if (l.trim()) found.push({text: l, on: false});
    }
    const seen = new Set();
    return found.map(f => ({...f, text: f.text.trim()}))
      .filter(f => f.text && f.text !== LAST && f.text !== shown(LAST) && !seen.has(f.text) && seen.add(f.text));
  }
  const plainItems = list => itemsOf(list).filter(i => !i.last && !i.together);
  const ticked = item => item.done.some(c => c.party === party());
  function saveBoxes(list, text) {
    read();
    const row = list.dataset.row, old = plainItems(list), next = boxes(text), used = new Set();
    for (const n of next) {
      n.was = old.find(o => !used.has(o) && shown(o.text) === n.text);
      if (n.was) used.add(n.was);
    }
    const left = old.filter(o => !used.has(o));
    const now = Date.now(), put = (data, later) => store({...data, row, party: party(), date: new Date(now + later).toISOString(), version: pageVersion});
    for (const n of next) {
      if (n.was) { n.key = n.was.text; continue; }
      n.key = n.text;
      const from = left.shift();
      put(from ? {kind: "item", op: "edit", from: from.text, text: n.text} : {kind: "item", op: "add", text: n.text}, 0);
    }
    for (const o of left) put({kind: "item", op: "remove", text: o.text}, 0);
    const keys = next.map(n => n.key);
    if (keys.length > 1 && plainItems(list).map(i => i.text).join("\n\n") !== keys.join("\n\n"))
      put({kind: "item", op: "order", text: JSON.stringify(keys)}, 1);
    for (const n of next) {
      if (n.on !== (n.was ? ticked(n.was) : false)) put({kind: "confirm", item: n.key, on: n.on}, 2);
    }
    render();
  }
  function editBoxes(list) {
    if (list.parentElement.querySelector("textarea")) return;
    if (!party()) return askWho("ここで、どちらの会社かを選ぶと、編集できます。");
    const start = plainItems(list).map(i => (ticked(i) ? "[x] " : "[ ] ") + shown(i.text)).join("\n") || "[ ] ";
    const box = document.createElement("textarea"), tools = document.createElement("div");
    let open = true;
    const close = keep => {
      if (!open) return;
      open = false;
      box.remove();
      tools.remove();
      list.hidden = false;
      if (add.get(list)) add.get(list).hidden = false;
      if (keep && box.value !== start) saveBoxes(list, box.value);
      else render();
    };
    const grow = () => { box.rows = 6; box.style.height = "auto"; if (box.scrollHeight) box.style.height = box.scrollHeight + 4 + "px"; };
    box.value = start;
    grow();
    box.oninput = grow;
    box.setAttribute("aria-label", "確認事項（Markdown）");
    box.placeholder = "[ ] ○○を確認した";
    box.onkeydown = e => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); close(true); }
      else if (e.key === "Escape") { e.preventDefault(); if (box.value === start) close(false); }
    };
    box.onblur = () => { if (document.activeElement !== box) close(true); };
    tools.className = "ownTools open";
    const done = control("doneText", "編集を終える", () => close(true));
    const drop = control("dropText", "編集をやめる", () => close(false));
    done.onpointerdown = drop.onpointerdown = e => e.preventDefault();
    tools.append(done, drop);
    list.hidden = true;
    if (add.get(list)) add.get(list).hidden = true;
    list.after(box, tools);
    grow();
    box.focus({preventScroll: true});
    box.setSelectionRange(box.value.length, box.value.length);
  }
  // A plain click on the text opens the whole cell for writing, with the cursor where
  // the click was. Boxes, buttons, links, pictures and selecting stay as they are.
  // read before the box opens: afterwards the text is no longer under the pointer
  function clickedPlace(at, source, from) {
    const node = at?.startContainer;
    if (!node || node.nodeType !== 3) return source.length;
    const words = node.data.replace(/^[\s☑☐]+/, ""), cut = node.data.length - words.length;
    let found = source.indexOf(words.trimEnd(), from);
    if (found < 0) found = source.indexOf(words.trimEnd());
    return found < 0 ? source.length : found + Math.max(0, at.startOffset - cut);
  }
  function putCursor(box, place) {
    box.setSelectionRange(place, place);
    const mirror = box.cloneNode();
    mirror.style.cssText += ";position:absolute;visibility:hidden;height:0;min-height:0";
    mirror.value = box.value.slice(0, place);
    box.after(mirror);
    const down = mirror.scrollHeight;
    mirror.remove();
    if (down > box.clientHeight) box.scrollTop = down - box.clientHeight / 2;
  }
  document.addEventListener("click", e => {
    const t = e.target;
    if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || !t.closest || !party()) return;
    if (t.closest("input, button, a, img, figure, textarea, video, summary, .markMenu") || String(getSelection()).trim()) return;
    const at = document.caretRangeFromPoint?.(e.clientX, e.clientY);
    const spot = at && {startContainer: at.startContainer, startOffset: at.startOffset};
    const own = t.closest(".own"), list = t.closest(".words")?.closest("ul.checks");
    if (list) {
      e.preventDefault();  // the text no longer ticks the box; the box itself does
      const words = t.closest("li").querySelector("input").dataset.item;
      editBoxes(list);
      const box = list.parentElement.querySelector("textarea");
      if (box) putCursor(box, clickedPlace(spot, box.value, Math.max(0, box.value.indexOf(shown(words)))));
    } else if (own && mayEdit() && !own.querySelector("textarea") && !t.closest(".ownTools, .clash")) {
      const source = textOf(own).text, place = clickedPlace(spot, source, 0);
      wantEdit(own);
      const box = own.querySelector("textarea");
      if (box) putCursor(box, place);
    }
  });
  for (const list of lists) {
    const head = list.closest("article>div")?.querySelector(".cellHead");
    if (head) head.append(control("editBoxes", "この行の確認事項を編集", () => editBoxes(list)));
    list.parentElement.addEventListener("dblclick", e => { if (!e.target.closest("input, textarea, button")) editBoxes(list); });
  }
  // One button for each section, on its first row: marks only the rows whose 状態 is finished
  // and that carry no mark yet, one record for each row. Everything else is left alone.
  const FINISHED = /^\*\*状態：(実装した|対応した)\*\*$/m;
  const sections = new Map();
  for (const l of lists) if ("every" in l.dataset) {
    const name = l.closest("article").dataset.group;
    if (!sections.has(name)) sections.set(name, []);
    sections.get(name).push(l);
  }
  const finished = name => sections.get(name).filter(l => {
    const cell = cellOf(l.dataset.row), {text,clash} = textOf(cell);
    return FINISHED.test(clash && party() !== "vendor" ? cell.dataset.text : text);
  });
  const open = name => finished(name).filter(l => !itemsOf(l)[0].done.some(c => c.party === party()));
  const sectionMarks = [...sections].map(([name,rows]) => {
    const button = control("sectionMark", "", () => {
      read();
      const date = new Date().toISOString();
      for (const l of open(name))
        store({kind:"confirm",row:l.dataset.row,item:TOGETHER,party:party(),on:true,section:name,date,version:pageVersion});
      render();
    });
    rows[0].closest(".todo").querySelector(".cellHead").append(button);
    return [name,button];
  });
  function drawSections() {
    for (const [name,button] of sectionMarks) {
      const n = party() ? open(name).length : 0;
      button.hidden = !finished(name).length;
      if (party() && !n) button.dataset.none = ""; else delete button.dataset.none;
      button.dataset.words = party() && !n ? "終わった行には、印が付きました" : "この節の終わった行に印を付ける"+(n ? "（"+n+" 行）" : "");
      button.setAttribute("aria-label", "「"+name+"」の、終わった行に印を付ける。対応中の行と、まだの行には付きません");
    }
  }
  const words = JSON.parse(byId("itemWords")?.textContent || "{}");
  const shown = text => Object.hasOwn(words, text) ? words[text] : text;
  // Ctrl+S keeps what is being written; the browser's own "save page" never opens.
  document.addEventListener("keydown", e => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "s") return;
    e.preventDefault();
    const at = document.activeElement;
    if (!e.isComposing && at?.matches("textarea")) at.blur();
  });
  function line(list, item) {
    const li = document.createElement("li"), label = document.createElement("label");
    const input = document.createElement("input"), span = document.createElement("span"), by = document.createElement("small");
    input.type = "checkbox";
    input.dataset.row = item.row;
    input.dataset.item = item.text;
    span.className = "words";
    span.innerHTML = marks(shown(item.text));
    input.onchange = () => {
      read();
      const now = itemsOf(list).find(i => i.last);
      store({kind:"confirm",row:item.row,item:item.text,party:party(),on:input.checked,...(item.last ? {list:now.items} : {}),
             date:new Date().toISOString(),version:pageVersion});
      render();
    };
    by.className = "by";
    label.append(input, span);
    li.append(label, by);
    return li;
  }
  function confirms() {
    drawTexts();
    drawSections();
    const log = history(), box = byId("confirmLog"), present = new Set();
    for (const list of lists) {
      const items = itemsOf(list);
      for (const i of items) present.add(JSON.stringify([i.row,i.text]));
      // A list someone is writing in is left alone until they finish.
      if (list.querySelector("textarea")) continue;
      const shape = JSON.stringify(items.map(i => i.text));
      if (list.dataset.shape !== shape) {
        list.replaceChildren(...items.map(i => line(list, i)));
        list.dataset.shape = shape;
        const none = list.parentElement.querySelector(".none");
        if (none) none.hidden = items.length > 0;
        else if (!items.length) {
          const p = document.createElement("p");
          p.className = "none";
          p.textContent = "—";
          list.before(p);
        }
      }
      drawSteps(list.dataset.row, items.at(-1)?.last && items.at(-1).done.some(c => c.party === "client"));
      items.forEach((i, n) => {
        const li = list.children[n];
        li.querySelector("input").checked = i.done.some(c => c.party === party());
        li.classList.toggle("both", i.done.length === 2);
        // An attribute, so that the table search looks only at the document's text.
        li.querySelector(".by").dataset.by = [...i.done.map(c => "✓ "+who(c.party)+" "+when(c.date)),
          ...(i.stale || []).map(c => who(c.party)+" "+when(c.date)+"（その後、項目が変わりました）")].join("　");
      });
    }
    box.hidden = !log.length;
    box.querySelector("ol").replaceChildren(...log.reverse().map(c => {
      const li = document.createElement("li");
      li.textContent = when(c.date)+"　"+historyLine(c);
      if (c.kind === "text" && cellOf(c.row) && textOf(cellOf(c.row)).text !== c.text) {
        const back = control("", "この時の実装の文に戻す", () => setText(cellOf(c.row), c.text));
        back.textContent = "この文に戻す";
        back.title = c.text;
        back.disabled = party() !== "vendor";
        li.append(back);
      }
      if (c.op === "remove" && !present.has(JSON.stringify([c.row,c.text]))) {
        const back = control("", "削除した項目を戻す", () => change({row:c.row,op:"add",text:c.text}));
        back.textContent = "戻す";
        back.disabled = !party();
        li.append(back);
      }
      return li;
    }));
    if (byId("checkShare").open) showLetter();  // an item was brought back from the list
    applyParty();
  }
  for (const radio of document.querySelectorAll("input[name=party]"))
    radio.addEventListener("change", () => { applyParty(); confirms(); });
  read();
  start(here());
  render();
  applyParty();
  pull().then(render);
})();
