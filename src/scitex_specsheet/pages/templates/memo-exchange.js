  // The text of the other side, read line by line:
  // quoted, wrapped or between other words. Every record is understood before one
  // is added, a record is never added twice, and nothing here is overwritten.
  const bare = t => t.replace(/\s/g,"");
  const joined = parts => parts.reduce((o,l) => o+(/[\x21-\x7e]$/.test(o) && /^[\x21-\x7e]/.test(l) ? " " : "")+l, "");
  const FILM = "動画へのメモ", FILM_END = "動画へのメモおわり";
  const ROW_MEMOS = "行のメモ", ROW_MEMOS_END = "行のメモ / END";
  const signs = {"✓":"tick","取消":"untick","追加":"add","変更":"edit","削除":"remove","実装":"text"};
  function parsed(entry) {
    const gap = entry.indexOf(" "), rest = entry.slice(gap+1), at = rest.lastIndexOf("（");
    const m = gap > 0 && at >= 0 && /^（([^（）]*?)(\d{4})\/(\d\d)\/(\d\d)(\d\d):(\d\d)）$/.exec(bare(rest.slice(at)));
    return m ? {kind:signs[entry.slice(0,gap)],text:rest.slice(0,at).trim(),who:m[1],time:new Date(m[2],m[3]-1,m[4],m[5],m[6]).getTime()} : null;
  }
  function readMemoDetails(line) {
    try {
      const [thread, rev, date, time, uncertain = false] = JSON.parse(decodeURIComponent(line));
      if (typeof thread === "string" && thread && Number.isInteger(rev) && rev > 0 &&
          typeof date === "string" && Number.isFinite(Date.parse(date)) && Number.isFinite(time) && time >= 0 && typeof uncertain === "boolean") {
        return {thread, rev, date, time, uncertain};
      }
    } catch {}
    throw "メモの記録を読めません。";
  }
  function reading(words) {
    const title = "確認事項のお知らせ", rest = [], groups = [];
    const lines = words.split(/\r?\n/).map(line => {
      const content = line.replace(/^[>＞\s]+/,"");
      return content.startsWith("｜") ? content : content.trimEnd();
    });
    const from = lines.indexOf(title);
    if (from < 0) throw "「"+title+"」で始まる文が見つかりません。届いた文を、はじめから貼り付けてください。";
    if (!bare(words).includes(bare(project.split("　 /　 ")[0]))) throw "別の案件の文です。この資料には加えられません。";
    rest.push(...lines.slice(0,from).filter(Boolean));
    let group = null, head = 2, body = null, top = "", film = null;  // the title is followed by the project and the version
    const noted = [];
    for (const l of lines.slice(from+1)) {
      if (film) {
        const m = /^▶ ((?:\d+:)?\d+:\d\d)　(.*)（([^（）]*?) ?(\d{4})\/(\d\d)\/(\d\d) (\d\d):(\d\d)）$/.exec(l);
        const details = /^\[memo:([^\]]+)\]$/.exec(l);
        if ([FILM_END, ROW_MEMOS_END, "Row memos / END"].includes(l)) film = null;
        else if (m) noted.push({time:m[1].split(":").reduce((a,b) => a*60+Number(b),0),chapter:m[2],who:m[3],
          date:new Date(m[4],m[5]-1,m[6],m[7],m[8]).toISOString(),lines:[]});
        else if (details && noted.length) noted.at(-1).details = readMemoDetails(details[1]);
        else if (l.startsWith("｜") && noted.length) noted.at(-1).lines.push(l.slice(1));
        else if (l) rest.push(l);
        continue;
      }
      if ([FILM, ROW_MEMOS, "Row memos"].includes(l)) { film = true; continue; }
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
    const existing = timeline();
    const legacyMatches = new Set();
    const memos = [];
    let known = 0, order = 0;
    for (const n of noted) {
      const lines = n.details?.uncertain ? n.lines.slice(1) : n.lines;
      const text = n.details ? lines.join("\n") : lines.join("\n").trim();
      if (!text && !n.details?.uncertain) continue;
      const row = / \[row:([^\]]+)\]$/.exec(n.chapter);
      const memo = {time:n.time,file:row ? "" : mainSource,row:row ? decodeURIComponent(row[1]) : undefined,
        chapter:row ? n.chapter.slice(0,row.index) : n.chapter,rev:1,text,date:n.date,
        party:bare(n.who) === bare(client) ? "client" : "vendor",...n.details};
      if (!memo.thread) {
        // One old entry can account for only one existing record.
        const key = oldMemoKey(memo, currentRow);
        const match = existing.find(o => !legacyMatches.has(o) && oldMemoKey(o, n => n.row) === key);
        if (match) { legacyMatches.add(match); known++; continue; }
        memo.thread = randomMemoId();
      }
      memos.push(memo);
    }
    const addedMemos = importedMemos(memos, existing, currentRow);
    known += memos.length - addedMemos.length;
    fresh.push(...addedMemos);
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
      if (data.format !== "specsheet-notes/v2" || !Array.isArray(data.notes)) throw 0;
      const sameFilm = data.video === mainSource;
      if (!sameFilm && !data.notes.some(n => n && isRowNote(n))) throw 0;
      const existing = timeline();
      const incoming = data.notes.filter(n => valid(n) && (sameFilm || isRowNote(n)));
      for (const n of importedMemos(incoming, existing, currentRow)) {
        const party = n.party === "client" ? "client" : "vendor";
        store({time:n.time,file:n.file,row:n.row,version:n.version,chapter:String(n.chapter ?? ""),start:n.start,
          rev:n.rev,id:n.id,thread:n.thread,predecessor:n.predecessor,uncertain:n.uncertain,
          text:n.text,date:n.date,party});
        added++;
      }
      if (sameFilm) added += addTicks(data);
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
  const resultFiles = new Set(JSON.parse(document.getElementById("resultLinkFiles")?.textContent || "[]")
    .map(name => "src/" + name));
  const bold = (text) => text.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
  function formattedResultLinks(line) {
    const anchors = [];
    let marker = "\uE000";
    while (line.includes(marker)) marker += "\uE000";
    const linked = line.replace(/(?<!!)\[([^\[\]\n]+)\]\(([^()\s]+)\)/g, (full, words, safe) => {
      const target = safe.replace(/&quot;|&#x27;|&lt;|&gt;|&amp;/g,
        entity => ({"&quot;":'"',"&#x27;":"'","&lt;":"<","&gt;":">","&amp;":"&"})[entity]);
      const https = /^https:\/\/([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)(?::([0-9]{1,5}))?(?:[/?#][^\s<>"'\\*]*)?$/.exec(target);
      const local = /^([^#]+)(?:#[^\s<>"'\\]*)?$/.exec(target);
      const valid = (local && resultFiles.has(local[1])) || (https && (!https[2] || (+https[2] > 0 && +https[2] <= 65535)));
      if (!valid) return full;
      anchors.push('<a class="resultLink" href="'+safe+'" target="_blank" rel="noopener">'+bold(words)+'</a>');
      return marker + (anchors.length - 1) + marker;
    });
    return bold(linked).replace(new RegExp(marker + "([0-9]+)" + marker, "g"), (_, index) => anchors[index]);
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
    const lines = safe.split("\n").map(l => picture(l) || state(l) ? l : formattedResultLinks(l)), text = lines.join("\n");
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
    if (awaitingParty && entry.value.trim()) editor.save(false);
  });
