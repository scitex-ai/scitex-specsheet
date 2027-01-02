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
  // Enter adds a line; leaving the field or Ctrl+Enter saves the point.
  function write(place, draft, value, keep, focus = true) {
    const box = document.createElement("textarea");
    box.className = "itemDraft";
    let open = true;
    const grow = () => { box.rows = Math.max(3, box.value.split("\n").length + 1); };
    const close = save => {
      if (!open) return;
      open = false;
      const text = box.value.replace(/\r\n/g, "\n").trim();
      box.blur();
      box.remove();
      place.hidden = false;
      if (save && text) keep(text);
      else render();
      writeDraft(draft, null);
    };
    box.value = value;
    grow();
    box.oninput = () => {
      grow();
      writeDraft(draft, box.value ? {text:box.value} : null);
    };
    box.placeholder = "○○を確認した（Enter で改行。欄の外を押すと保存します。相手にも見えます）";
    box.setAttribute("aria-label", box.placeholder);
    box.onkeydown = e => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); close(true); }
      else if (e.key === "Escape") { e.preventDefault(); if (!box.value) close(false); }
    };
    saveOnEditorExit(box, () => close(true));
    place.hidden = true;
    place.after(box);
    if (focus) box.focus();
  }
  const add = new Map(lists.map(list => {
    const row = list.dataset.row;
    const draft = draftKey(rowScope, ["item", row]);
    const keep = text => {
      if (text !== LAST && !itemsOf(list).some(i => i.text === text)) change({row,op:"add",text});
      else render();
    };
    const button = control("addItem", "確認事項やメモを追加",
      () => write(button, draft, readDraft(draft)?.text ?? "", keep));
    list.after(button);
    const restored = readDraft(draft);
    if (restored?.text) write(button, draft, restored.text, keep, false);
    const recovery = draftRecovery(draft, saved => {
      if (button.disabled || button.hidden || readDraft(draft)?.text) return false;
      if (!writeDraft(draft, {text:saved.text})) return false;
      write(button, draft, saved.text, keep);
      return true;
    });
    if (recovery) button.after(recovery);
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
  const unfinished = readDraft(filmDraft);
  if (unfinished?.text && unfinished.point) {
    entry.value = unfinished.text;
    start(unfinished.point);
  }
  const filmRecovery = draftRecovery(filmDraft, saved => {
    if (entry.value || !saved.point) return false;
    entry.value = saved.text;
    start(saved.point);
    entry.focus();
    return true;
  });
  if (filmRecovery) entry.after(filmRecovery);
  render();
  applyParty();
  let polling = false;
  async function sync() {
    if (document.hidden || polling) return;
    polling = true;
    try {
      if (await pull()) render();
    } finally {
      polling = false;
    }
  }
  if (remote) {
    sync();
    window.addEventListener("online", sync);
    document.addEventListener("visibilitychange", sync);
    window.setInterval(sync, 5000);
  }
})();
