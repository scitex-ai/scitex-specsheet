"use strict";
// Right-click menu on selected text: highlight and comment, each with who did it.
// The text itself is never changed (CSS Custom Highlight API). Records are kept in this browser and,
// when the page is served over http, on the meeting server under a scope of their own, so that the
// meeting notes of memo.js never see them. Removing adds a record; nothing is overwritten.
// Writing Markdown in the 実装 and 確認事項 boxes like in an editor:
// Enter goes on with the list or [ ] line, Tab indents, Ctrl+B makes bold.
// insertText keeps the browser's own Ctrl+Z inside the box.
(() => {
  const LINE = /^([ \t\u3000]*)((?:[-*・] +)?(?:\[[ xX]?\] +)|[-*・] +)(.*)$/;
  const put = (box, from, to, text) => {
    box.setSelectionRange(from, to);
    if (!document.execCommand(text ? "insertText" : "delete", false, text)) {
      box.setRangeText(text, from, to, "end");
      box.dispatchEvent(new Event("input", {bubbles: true}));
    }
  };
  document.addEventListener("keydown", e => {
    const box = e.target;
    if (e.isComposing || e.keyCode === 229 || !box.matches?.(".own textarea, .todo textarea")) return;
    const v = box.value, from = box.selectionStart, to = box.selectionEnd;
    const start = v.lastIndexOf("\n", from - 1) + 1;
    if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      const m = LINE.exec(v.slice(start, from));
      if (!m) return;
      e.preventDefault();
      // Enter on an empty item ends the list.
      if (!m[3].trim()) return put(box, start, to, "");
      put(box, from, to, "\n" + m[1] + m[2].replace(/\[[xX]\]/, "[ ]"));
    } else if (e.key === "Tab" && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      const end = (v.indexOf("\n", to > from ? to - 1 : to) + 1 || v.length + 1) - 1;
      const lines = v.slice(start, end).split("\n");
      const next = lines.map(l => e.shiftKey ? l.replace(/^(  |\t|\u3000| )/, "") : "  " + l);
      put(box, start, end, next.join("\n"));
      if (from === to) {
        const at = Math.max(start, from + next[0].length - lines[0].length);
        box.setSelectionRange(at, at);
      } else box.setSelectionRange(start, start + next.join("\n").length);
    } else if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "b") {
      e.preventDefault();
      const inner = v.slice(from, to);
      put(box, from, to, "**" + inner + "**");
      box.setSelectionRange(from + 2, from + 2 + inner.length);
    }
  });
})();

(() => {
  if (!window.Highlight || !CSS.highlights) return;
  // The styles travel with this file, so that viewer.css stays what every page already has.
  document.head.append(Object.assign(document.createElement("style"), {textContent: `
::highlight(specsheet-mark){background:#fff3a3}
::highlight(specsheet-note){background:#ffd9a8;text-decoration:underline}
.markMenu,.markTip{position:fixed;z-index:1000;background:#fff;border:1px solid #9aa7b4;border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.18);max-width:320px;white-space:pre-wrap;font-size:13px}
.markMenu{display:flex;flex-direction:column;padding:4px}
.markMenu[hidden],.markTip[hidden]{display:none}
.markMenu button{border:0;background:none;text-align:left;padding:7px 14px;font:inherit;cursor:pointer}
.markMenu button:hover{background:#eef3f8}
.markMenu p{margin:4px 0 0;padding:6px 14px 0;border-top:1px solid #dde3ea;color:#44556a}
.markTip{padding:7px 10px;pointer-events:none}
ul.checks .words p{margin:0;white-space:pre-line}ul.checks .words ul{margin:2px 0;padding-left:18px}ul.checks .words li{padding:0;border:0;font-weight:inherit}
.editBoxes::before{content:"編集する"}.cellHead .editBoxes{float:right;font-size:12px;line-height:1;padding:5px 9px;border:1px solid #D3DCE4;border-radius:6px;background:white;color:#142F49}.cellHead .editBoxes:hover{background:#142F49;color:white}
@media print{.editBoxes{display:none}}
.markMenu textarea{width:260px;height:70px;margin:4px;font:inherit}
.markMenu button.markSave{align-self:flex-end;background:#142F49;color:#fff;border-radius:4px;margin:0 4px 4px}
header input.markName{flex:0 1 8em;min-width:3.5em;width:8em;margin:0;padding:6px 8px;border:1px solid #D3DCE4;border-radius:6px;background:#fff;color:#142F49;font:inherit;font-size:14px}
header input.markName.empty{border-color:#B8956A;box-shadow:0 0 0 2px #B8956A55}
@media print{.markName{display:none}}
`}));
  const project = document.querySelector("header small")?.textContent.trim() || "";
  const title = document.querySelector("header h1")?.textContent.trim() || document.title;
  const scope = JSON.stringify(["marks", title, project]);
  const prefix = "specsheet-marks/v1/" + scope + "/", nameKey = "specsheet-marks/name";
  const remote = location.protocol === "http:" || location.protocol === "https:";
  const records = new Map();
  const valid = r => r && r.kind === "mark" && ["add", "remove"].includes(r.op) &&
    [r.id, r.by, r.date].every(v => typeof v === "string") && (r.op === "remove" || typeof r.quote === "string" && !!r.quote);
  const keep = r => { if (valid(r)) records.set(r.op + "|" + r.id, r); };
  function load() {
    try {
      for (const k of Object.keys(localStorage)) if (k.startsWith(prefix)) keep(JSON.parse(localStorage.getItem(k)));
    } catch {}
  }
  const done = [];  // what was done in this window, for Ctrl+Z
  const stamp = () => { const now = new Date(); return new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 19); };
  const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  function undo() {
    const last = done.pop();
    if (!last) return false;
    // Nothing is deleted: a mark is taken back by a removal, a removal by the same mark again.
    if (last.op === "add") store({kind: "mark", op: "remove", id: last.id, by: who(), date: stamp()}, true);
    else {
      const was = records.get("add|" + last.id);
      if (was) store({...was, id: newId()}, true);
      if (last.replaced) undo();  // a comment that was gone on with: back to the old one in one step
    }
    return true;
  }
  function store(r, undoing) {
    keep(r);
    if (!undoing) done.push(r);
    try { localStorage.setItem(prefix + r.op + "-" + r.id, JSON.stringify(r)); } catch {}
    if (remote) fetch("api/notes", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({scope, item: r})}).catch(() => {});
    paint();
  }
  async function pull() {
    if (!remote) return;
    try {
      const r = await fetch("api/notes?scope=" + encodeURIComponent(scope), {cache: "no-store"});
      if (r.ok) (await r.json()).forEach(keep);
      paint();
    } catch {}
  }
  const live = () => [...records.values()].filter(r => r.op === "add" && !records.has("remove|" + r.id));

  // Who: the company chosen at the top of the page and a name typed beside it, once
  // (the page asks at the start and remembers; nothing is asked again when a mark is made).
  const nameBox = Object.assign(document.createElement("input"), {type: "text", className: "markName",
    placeholder: "お名前を入力", autocomplete: "name"});
  nameBox.setAttribute("aria-label", "お名前");
  try { nameBox.value = localStorage.getItem(nameKey) || ""; } catch {}
  const asked = () => nameBox.classList.toggle("empty", !nameBox.value.trim());
  nameBox.oninput = () => { try { localStorage.setItem(nameKey, nameBox.value.trim()); } catch {} asked(); };
  nameBox.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") nameBox.blur(); };
  document.querySelector("header .party")?.after(nameBox);
  asked();
  // On the served screen the name is the account's own; a file opened by itself asks for it.
  if (location.protocol.startsWith("http")) fetch("api/me", {cache: "no-store"})
    .then(r => r.ok ? r.json() : null)
    .then(me => { if (me?.name && !nameBox.value.trim()) { nameBox.value = me.name; asked(); } })
    .catch(() => {});
  function who() {
    const chosen = document.querySelector("input[name=party]:checked");
    const company = chosen ? chosen.parentElement.textContent.trim() : "";
    const name = nameBox.value.trim();
    return name ? (company ? name + "（" + company + "）" : name) : company || "名前なし";
  }

  // All text of the page as one string, with the node each character came from.
  function textIndex() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {acceptNode: n =>
      n.parentElement.closest("script,style,textarea,.markMenu,.markTip") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
    const nodes = [];
    let text = "";
    for (let n; (n = walker.nextNode());) { nodes.push([text.length, n]); text += n.data; }
    return {text, nodes};
  }
  const offsetOf = (index, node, offset) => {
    const found = index.nodes.find(([, n]) => n === node);
    return found ? found[0] + offset : -1;
  };
  function rangeAt(index, start, end) {
    const at = p => {
      let i = index.nodes.length - 1;
      while (i > 0 && index.nodes[i][0] > p) i--;
      return [index.nodes[i][1], p - index.nodes[i][0]];
    };
    const range = new Range();
    range.setStart(...at(start));
    const [node, offset] = at(end - 1);
    range.setEnd(node, offset + 1);
    return range;
  }
  let shown = [];  // [range, record]
  function paint() {
    const index = textIndex(), plain = new Highlight(), noted = new Highlight();
    shown = [];
    for (const r of live()) {
      let at = index.text.indexOf((r.before || "") + r.quote);
      at = at >= 0 ? at + (r.before || "").length : index.text.indexOf(r.quote);
      if (at < 0) continue;  // the text was rewritten since: the record stays, nothing is painted
      const range = rangeAt(index, at, at + r.quote.length);
      (r.comment ? noted : plain).add(range);
      shown.push([range, r]);
    }
    CSS.highlights.set("specsheet-mark", plain);
    CSS.highlights.set("specsheet-note", noted);
  }

  const under = e => shown.filter(([range]) => [...range.getClientRects()].some(b =>
    e.clientX >= b.left && e.clientX <= b.right && e.clientY >= b.top && e.clientY <= b.bottom)).map(s => s[1]);
  const said = r => r.by + "　" + r.date.slice(0, 16).replace("T", " ") + (r.comment ? "\n" + r.comment : "");
  const element = (tag, cls, text) => Object.assign(document.createElement(tag), {className: cls, textContent: text || ""});
  const menu = element("div", "markMenu"), tip = element("div", "markTip");
  menu.hidden = tip.hidden = true;
  document.body.append(menu, tip);
  function place(box, e) {
    box.hidden = false;
    box.style.left = Math.min(e.clientX, innerWidth - box.offsetWidth - 8) + "px";
    box.style.top = Math.min(e.clientY + 4, innerHeight - box.offsetHeight - 8) + "px";
  }
  function record(range, comment) {
    const index = textIndex(), quote = range.toString();
    let start = offsetOf(index, range.startContainer, range.startOffset);
    if (start < 0) start = index.text.indexOf(quote);
    const by = who();
    if (start < 0 || !quote) return;
    store({kind: "mark", op: "add", id: newId(), by, quote,
      before: index.text.slice(Math.max(0, start - 30), start), comment, date: stamp()});
  }
  document.addEventListener("contextmenu", e => {
    const selection = getSelection();
    const range = selection.rangeCount && !selection.isCollapsed ? selection.getRangeAt(0).cloneRange() : null;
    const here = under(e);
    if (!range && !here.length || e.target.closest("textarea,input")) return;  // the browser's own menu
    e.preventDefault();
    tip.hidden = true;
    menu.replaceChildren();
    const item = (label, run) => {
      const b = element("button", "", label);
      b.type = "button";
      b.onclick = () => { menu.hidden = true; run(); };
      menu.append(b);
    };
    if (range) item("ハイライト", () => record(range, ""));
    // A comment already here is gone on with, not started anew.
    const old = here.find(r => r.comment) || range && shown.find(([own, r]) => r.comment &&
      own.compareBoundaryPoints(Range.END_TO_START, range) < 0 && own.compareBoundaryPoints(Range.START_TO_END, range) > 0)?.[1];
    if (range || old) {
      const add = element("button", "", old ? "コメントの続きを書く" : "コメントを追加");
      add.type = "button";
      add.onclick = () => {
        const field = element("textarea"), save = element("button", "markSave", "記録");
        field.placeholder = "コメント（欄の外を押すと保存します）";
        save.type = "button";
        if (old) field.value = old.comment;
        const done = () => {
          const text = field.value.trim();
          if (!text) return;
          pending = null;
          menu.hidden = true;
          if (!old) return record(range, text);
          if (text === old.comment) return;
          // The new text first, then the old one is taken back: nothing is lost in between.
          store({kind: "mark", op: "add", id: newId(), by: who(), quote: old.quote, before: old.before, comment: text, date: stamp()});
          store({kind: "mark", op: "remove", id: old.id, by: who(), date: stamp(), replaced: true});
        };
        save.onclick = done;
        field.onkeydown = k => { k.stopPropagation(); if (k.key === "Enter" && (k.ctrlKey || k.metaKey)) done(); if (k.key.toLowerCase() === "s" && (k.ctrlKey || k.metaKey)) { k.preventDefault(); done(); } if (k.key === "Escape") { pending = null; menu.hidden = true; } };
        pending = done;
        menu.replaceChildren(field, save);
        place(menu, e);
        field.focus();
        field.setSelectionRange(field.value.length, field.value.length);
      };
      menu.append(add);
    }
    for (const r of here) {
      menu.append(element("p", "", said(r)));
      item("この印を消す", () => {
        store({kind: "mark", op: "remove", id: r.id, by: who(), date: stamp()});
      });
    }
    place(menu, e);
  });
  // Leaving the comment box keeps the comment; Escape does not.
  let pending = null;
  const leave = () => { const keep = pending; pending = null; keep?.(); menu.hidden = true; };
  document.addEventListener("pointerdown", e => { if (!menu.contains(e.target)) leave(); });
  window.addEventListener("pagehide", leave);
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") menu.hidden = true;
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" &&
        !e.target.closest?.("textarea,input[type=text],[contenteditable]") && undo()) e.preventDefault();
  });
  document.addEventListener("scroll", e => { if (!menu.contains(e.target)) { tip.hidden = true; if (!pending) menu.hidden = true; } }, true);
  document.addEventListener("mousemove", e => {
    const here = menu.hidden ? under(e) : [];
    if (!here.length) { tip.hidden = true; return; }
    tip.textContent = here.map(said).join("\n\n");
    place(tip, e);
  });
  let waiting;
  new MutationObserver(changes => {
    if (changes.every(c => c.target === menu || c.target === tip || menu.contains(c.target) || tip.contains(c.target))) return;
    clearTimeout(waiting);
    waiting = setTimeout(paint, 300);
  }).observe(document.body, {childList: true, subtree: true, characterData: true});
  load();
  paint();
  pull();
})();
