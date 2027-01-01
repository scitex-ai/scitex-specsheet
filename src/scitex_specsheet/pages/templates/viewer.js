"use strict";
const byId = id => document.getElementById(id);
// Measure the localised text before choosing one row or two. In two rows,
// hide the date before shortening the names in the party selector.
function fitHeader() {
  const header = document.querySelector("header");
  const desktop = matchMedia("screen and (width > 1050px)");
  const filtered = byId("filtered");
  const get = selector => header.querySelector(selector);
  const width = el => el?.getBoundingClientRect().width || 0;
  const under = get(".under");
  const project = under.querySelector("small");
  const version = under.querySelector(".version");
  const date = get(".date");
  const total = (widths, gap) => {
    const shown = widths.filter(value => value > 0);
    return shown.reduce((sum, value) => sum + value, 0) + gap * Math.max(0, shown.length - 1);
  };

  function fit() {
    if (!desktop.matches) return;
    header.setAttribute("data-header-fit", "");
    const available = width(header);
    const gap = parseFloat(getComputedStyle(header).columnGap);
    const primary = [width(get("h1")), width(get(".sheetActions"))];
    const partyWidth = width(get(".party"));
    const filterWidth = width(filtered);
    const dateWidth = width(date);
    const nameWidth = width(get(".markName"));
    const twoRows = total([...primary, width(under), dateWidth, partyWidth, nameWidth, filterWidth], gap) > available;
    if (twoRows) {
      const projectMinimum = parseFloat(getComputedStyle(project).minWidth);
      const underMinimum = total([projectMinimum, width(version)], parseFloat(getComputedStyle(under).columnGap));
      const required = keptDate => total([underMinimum, keptDate, partyWidth, nameWidth, filterWidth], gap);
      const hideDate = required(dateWidth) > available;
      const excess = Math.max(0, required(hideDate ? 0 : dateWidth) - available);
      // Preserve enough of the search filter to clear it from the header.
      const filterCut = Math.min(excess, Math.max(0, filterWidth - 64));
      header.style.setProperty("--filter-width", (filterWidth - filterCut) + "px");
      header.style.setProperty("--party-width", Math.max(0, partyWidth - (excess - filterCut)) + "px");
      header.toggleAttribute("data-hide-date", hideDate);
    } else {
      header.removeAttribute("data-hide-date");
    }
    header.toggleAttribute("data-header-rows", twoRows);
    header.removeAttribute("data-header-fit");
  }

  fit();
  document.fonts.ready.then(fit);
  new ResizeObserver(fit).observe(header);
  desktop.addEventListener("change", fit);
  header.addEventListener("change", fit);
  new MutationObserver(fit).observe(filtered, {attributes: true, attributeFilter: ["hidden"], childList: true, subtree: true});
}
window.addEventListener("DOMContentLoaded", fitHeader);
const video = byId("movie");
const mainSource = video.getAttribute("src").slice(4);
// The sheet is the whole table and scrolls; .table holds the text columns, and the
// video is the last column beside them, always in view.
const sheet = document.querySelector(".sheet"), table = sheet.querySelector(".table");
const rows = [...document.querySelectorAll("article")];
const links = [...document.querySelectorAll("article a")].filter(link => link.hasAttribute("data-video"));
// The table has 仕様・提案・実装 and, when the case has them, 履行能力説明 and a
// checklist. The video's fold key comes right after the table columns.
const labels = [...document.querySelectorAll("nav button")].map(b => b.textContent).concat("動画");
const VIDEO = labels.length-1;
const tableColumns = [...Array(VIDEO).keys()];
const folded = new Map();
let source = mainSource;
let resumeTime = 0;
let current;

// Folded table columns stay in place as a narrow strip, so the columns keep
// their order. Only the video folds to a side rail.
const strip = "40px";
// 履行能力説明 and the checklist are there only in some cases.
const able = document.querySelector(".columns>.cap"), checked = !!document.querySelector(".columns>.todo");
const kinds = ["spec", "proposal", ...(able ? ["capability"] : []), "work", ...(checked ? ["checks"] : [])];
const weights = able ? (checked ? [18, 20, 20, 24, 18] : [23, 25, 24, 28]) : (checked ? [22, 24, 31, 23] : [28, 31, 41]);
// Printing shows every column at full width, folded or not.
sheet.style.setProperty("--print-cols", weights.map(w => w+"fr").join(" "));
sheet.style.setProperty("--count", VIDEO);
// One icon per column, in the head and on the folded strip.
// Drawn for this page, so nothing here needs a licence.
const drawings = {
  capability: '<path d="M12 3 4 6v6c0 5 3.5 7.5 8 9 4.5-1.5 8-4 8-9V6ZM8.5 12l2.5 2.5 4.5-5"/>',
  spec: '<path d="M14 3H6v18h12V7ZM14 3v4h4M9 12h6M9 16h6"/>',                       // a document
  proposal: '<path d="M12 4H5v16h14v-7M18.5 3.5l2 2L13 13l-3 1 1-3Z"/>',             // a pen on paper
  work: '<path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>',                          // code
  checks: '<path d="m3 6 2 2 3-4M3 13l2 2 3-4M3 20l2 2 3-4M12 6h9M12 13h9M12 20h9"/>', // a ticked list
  film: '<path d="M3 5h18v14H3Z"/><path d="M10 9v6l5-3Z" fill="currentColor"/>',     // a player
};
function drawing(i) {
  const kind = i === VIDEO ? "film" : kinds[i];
  const holder = document.createElement("template");
  holder.innerHTML = '<svg class="mark" data-mark="'+kind+'" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'+drawings[kind]+"</svg>";
  return holder.content.firstChild;
}
[...document.querySelectorAll(".columns>div"), document.querySelector(".videoHead")].forEach((cell, i) => {
  const text = [...cell.childNodes].find(n => n.nodeType === Node.TEXT_NODE && n.data.trim());
  const label = document.createElement("span");
  label.className = "label";
  text.replaceWith(label);
  const name = document.createElement("span");
  const [, main, rest] = text.data.trim().match(/^(.+?)(（.*）)?$/s);
  name.textContent = main;
  if (rest) {
    const note = document.createElement("span");
    note.className = "rest";
    note.textContent = rest;
    name.append(note);
  }
  label.title = name.textContent;
  label.append(drawing(i), name);
});
// The video heading can shrink when the split pane is narrow.
function fitTitles() {
  for (const label of document.querySelectorAll(".videoHead .label")) {
    const cell = label.parentElement, name = label.lastElementChild;
    label.classList.remove("iconOnly", "short");
    if (!cell.clientWidth) continue;
    // The title stands in the middle; the arrows at the sides may not touch it.
    const arrows = [...cell.querySelectorAll("[data-fold]")].filter(e => e.offsetWidth).map(e => e.offsetWidth);
    const room = cell.clientWidth-2*(arrows.length ? Math.max(...arrows)+10 : 6);
    const full = () => label.firstElementChild.getBoundingClientRect().width+7+name.scrollWidth > room;
    if (full() && name.querySelector(".rest")) label.classList.add("short");
    label.classList.toggle("iconOnly", full());
  }
}
new ResizeObserver(fitTitles).observe(document.querySelector(".videoHead"));
// A folded column is a strip that names itself: icon on top, the title written
// downwards, the whole strip opens it (the collapsed panel of
// the shared panel). Nothing else moves when one is folded, and all may be.
function panel(i) {
  const button = document.createElement("button"), title = document.createElement("span");
  const icon = document.createElement("i"), name = document.createElement("span");
  button.className = "stx-app-panel stx-app-panel--collapsed";
  title.className = "stx-app-panel__title";
  icon.append(drawing(i));
  name.textContent = labels[i];
  title.append(icon, name);
  button.append(title);
  button.title = labels[i]+"を開く";
  button.setAttribute("aria-label", button.title);
  button.onclick = () => glide(i, () => { folded.delete(i); layout(); });
  return button;
}
// A column glides open or shut: one sees which one changes
// and where the room goes. Widths are really animated; rows out of sight are
// frozen meanwhile, and the row at the top stays where it is.
const calm = matchMedia("(prefers-reduced-motion: reduce)"), GLIDE = 320;
let settle = null;
function glide(i, change) {
  settle?.();
  if (calm.matches) { change(); return; }
  const aside = document.querySelector("aside"), rail = byId("right"), head = document.querySelector(".columns");
  const widths = () => ({cols:[...head.children].map(c => c.getBoundingClientRect().width),
    text:table.getBoundingClientRect().width, film:aside.hidden ? 40 : aside.getBoundingClientRect().width});
  const top = sheet.getBoundingClientRect().top, view = sheet.clientHeight;
  const seen = rows.filter(r => !r.hidden).map(r => [r, r.getBoundingClientRect()]);
  const anchor = seen.find(([,b]) => b.bottom > top+head.offsetHeight+1);
  const far = b => b.bottom < top-view || b.top > top+2*view;
  const from = widths();
  change();
  const to = widths(), shut = aside.hidden;
  const hold = () => { if (anchor) sheet.scrollTop += anchor[0].getBoundingClientRect().top-anchor[1].top; };
  hold();
  // Out of sight before and after: a tall row that shrinks brings up others from below.
  const still = seen.filter(([row,b]) => far(b) && far(row.getBoundingClientRect()));
  for (const [row,box] of still) { row.style.height = box.height+"px"; row.style.contentVisibility = "hidden"; }
  // The column that changes is its named strip until it has arrived.
  if (i < VIDEO) for (const row of [head, ...rows]) row.children[i]?.classList.add("folded");
  head.children[i]?.querySelector(".reopen").removeAttribute("hidden");
  aside.hidden = false;
  rail.hidden = true;
  table.classList.remove("collapsed");
  document.body.classList.add("gliding");
  sheet.style.setProperty("--minimum", "0px");
  const draw = k => {
    const mix = (a,b) => a+(b-a)*k;
    sheet.style.setProperty("--cols", from.cols.map((w,n) => mix(w,to.cols[n])+"px").join(" "));
    table.style.flex = "0 0 "+mix(from.text,to.text)+"px";
    aside.style.flex = "0 0 "+mix(from.film,to.film)+"px";
    hold();
  };
  let frame, began;
  settle = () => {
    cancelAnimationFrame(frame);
    settle = null;
    document.body.classList.remove("gliding");
    table.style.flex = aside.style.flex = "";
    rail.hidden = false;
    aside.hidden = shut;
    for (const [row] of still) row.style.height = row.style.contentVisibility = "";
    layout();
    hold();
  };
  const step = now => {
    began ??= now;
    const k = Math.min(1, (now-began)/GLIDE);
    draw(1-(1-k)**3);
    if (k < 1) frame = requestAnimationFrame(step);
    else settle();
  };
  draw(0);
  frame = requestAnimationFrame(step);
}
function layout() {
  const visible = tableColumns.filter(i => !folded.has(i));
  const aside = document.querySelector("aside");
  aside.hidden = byId("split").hidden = folded.has(VIDEO);
  if (aside.hidden) video.pause();
  table.classList.toggle("collapsed", !visible.length);
  table.style.flexGrow = [0, 26, 43, 56, 64, 72][visible.length];
  sheet.style.setProperty("--cols", tableColumns.map(i => folded.has(i) ? strip : weights[i]+"fr").join(" "));
  sheet.style.setProperty("--minimum", visible.length === 1 ? "0px" :
    (visible.length*168 + (VIDEO-visible.length)*40)+"px");
  byId("allFolded").hidden = folded.size <= VIDEO;
  for (const row of [document.querySelector(".columns"), ...rows]) {
    [...row.children].forEach((cell, i) => {
      cell.classList.toggle("folded", folded.has(i));
    });
  }
  [...document.querySelector(".columns").children].forEach((cell, i) => {
    const open = cell.querySelector(".reopen");
    open.hidden = !folded.has(i);
  });
  for (const side of ["left", "right"]) {
    const rail = byId(side);
    rail.replaceChildren();
    labels.forEach((label, i) => {
      if (i < VIDEO || folded.get(i) !== side) return;
      rail.append(panel(i));
    });
  }
}
[...document.querySelector(".columns").children].forEach((cell, i) => {
  const open = panel(i);
  open.classList.add("reopen");
  cell.append(open);
});
for (const button of document.querySelectorAll("[data-fold]")) {
  const i = Number(button.dataset.fold);
  const side = button.dataset.side;
  button.title = labels[i]+"を"+(side === "left" ? "左" : "右")+"に畳む";
  button.setAttribute("aria-label", button.title);
  button.onclick = () => glide(i, () => { folded.set(i, side); layout(); });
}
// 履行能力説明 starts folded, unless it is all a row says.
if (able && !able.dataset.open) { folded.set(kinds.indexOf("capability"), "left"); layout(); }
// The video is a column like the others: its title is as high as theirs, and its
// width can be dragged and is remembered in this browser.
const main = document.querySelector("main"), split = byId("split"), widthKey = "specsheet-video-width";
new ResizeObserver(() => main.style.setProperty("--head", document.querySelector(".columns").offsetHeight+"px"))
  .observe(document.querySelector(".columns"));
new ResizeObserver(() => sheet.style.setProperty("--tall", sheet.clientHeight+"px")).observe(sheet);
function widen(percent) {
  const value = percent === null ? null : Math.round(Math.min(75, Math.max(15, percent)));
  main.classList.toggle("sized", value !== null);
  if (value !== null) main.style.setProperty("--video", value+"%");
  split.setAttribute("aria-valuenow", value ?? 44);
  try { value === null ? localStorage.removeItem(widthKey) : localStorage.setItem(widthKey, value); } catch {}
}
split.setAttribute("aria-valuemin", 15);
split.setAttribute("aria-valuemax", 75);
split.setAttribute("aria-valuenow", 44);
try { if (Number(localStorage.getItem(widthKey))) widen(Number(localStorage.getItem(widthKey))); } catch {}
split.onpointerdown = e => { if (e.button === 0) { e.preventDefault(); split.focus(); split.setPointerCapture(e.pointerId); } };
split.onpointermove = e => {
  if (!split.hasPointerCapture(e.pointerId)) return;
  const box = sheet.getBoundingClientRect();
  widen(100*(box.left+sheet.clientWidth-e.clientX)/sheet.clientWidth);
};
split.ondblclick = () => widen(null);
split.onkeydown = e => {
  const step = {ArrowLeft:2, ArrowRight:-2}[e.key];
  if (!step) return;
  e.preventDefault();
  widen(Number(split.getAttribute("aria-valuenow"))+step);
};
// One search over everything, opened with Ctrl+K. Exact words
// come first; near matches (a typo, other kana, full-width letters) come after.
const finder = byId("finder"), query = byId("query"), hits = byId("hits");
let found = [], chosen = 0, only = null;
const fold = s => s.normalize("NFKC").toLowerCase().replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0)-96));
const pairs = s => { const set = new Set(); for (let i=0; i<s.length-1; i++) set.add(s.slice(i,i+2)); return set; };
const terms = q => fold(q).trim().split(/\s+/).filter(Boolean);
function near(term, body) {
  const want = pairs(term);
  if (term.length < 4) return 0;
  let n = 0;
  for (const p of want) if (body.pairs.has(p)) n++;
  return n/want.size >= .6 ? n/want.size : 0;
}
const field = (label, value) => { const key = fold(value); let set; return {label, value, key, get pairs() { return set ??= pairs(key); }}; };
function entries() {
  const list = [];
  for (const row of rows) {
    if (row.classList.contains("again")) continue;
    const ref = row.querySelector("strong").textContent.trim();
    const cells = [...row.children].map((cell, i) => {
      const copy = cell.cloneNode(true);
      copy.querySelectorAll("small,strong,.links,a:not(.resultLink),textarea").forEach(e => e.remove());
      copy.querySelectorAll("p,li,h4,label").forEach(e => e.append(" "));
      return field(labels[i], copy.textContent.replace(/\s+/g," ").trim());
    });
    list.push({ref, title:cells[0].value, fields:[field("番号",ref), field("分類",row.dataset.group), ...cells], row});
  }
  const seen = new Set();
  for (const link of links) {
    const time = link.querySelector("time")?.textContent || "", title = link.textContent.slice(time.length).trim();
    const id = link.dataset.video+"|"+link.dataset.time+"|"+title;
    if (seen.has(id)) continue;
    seen.add(id);
    list.push({ref:time, title, fields:[field("動画",title)], link});
  }
  return list;
}
function rank(entry, words) {
  let total = 0, where = null;
  for (const word of words) {
    let best = 0;
    entry.fields.forEach((f, i) => {
      const at = f.key.indexOf(word);
      const score = at >= 0 ? (f.key === word ? 20 : 10)-Math.min(i,5)*.5-(at ? .5 : 0) : 3*near(word, f);
      if (score > best) { best = score; if (!where || i > 1) where = {f, at, size:word.length}; }
    });
    if (!best) return null;
    total += best;
  }
  return {entry, score:total, where};
}
// The filter keeps exact matches only, so that "12/29" never lets "12/9" through.
const matches = (row, words) => {
  const body = fold(row.textContent+" "+row.dataset.group);
  return words.every(w => body.includes(w));
};
function choose(n) {
  chosen = Math.max(0, Math.min(found.length-1, n));
  [...hits.children].forEach((li, i) => li.setAttribute("aria-selected", i === chosen));
  hits.children[chosen]?.scrollIntoView({block:"nearest"});
  query.setAttribute("aria-activedescendant", found.length ? "hit-"+chosen : "");
}
let index = [];
function search() {
  const words = terms(query.value);
  found = (words.length ? index.map(e => rank(e, words)).filter(Boolean).sort((a,b) => b.score-a.score)
    : index.filter(e => e.row).map(entry => ({entry}))).slice(0, 60);
  hits.replaceChildren(...found.map(({entry, where}, i) => {
    const li = document.createElement("li"), ref = document.createElement("b"), body = document.createElement("span");
    li.id = "hit-"+i;
    li.setAttribute("role","option");
    ref.textContent = entry.ref;
    const f = where?.f, exact = f && where.at >= 0 && f.key.length === f.value.length && !["番号","分類"].includes(f.label);
    if (exact) {
      const from = Math.max(0, where.at-18), hit = document.createElement("mark");
      hit.textContent = f.value.slice(where.at, where.at+where.size);
      body.append((from ? "…" : "")+f.value.slice(from, where.at), hit, f.value.slice(where.at+where.size, where.at+where.size+70));
    } else body.textContent = (f && !["番号","分類"].includes(f.label) ? f.value : entry.title).slice(0, 90);
    li.append(ref, body);
    if (f && entry.row && f.label !== "番号") { const s = document.createElement("small"); s.textContent = f.label; li.append(s); }
    li.onclick = () => { chosen = i; go(); };
    return li;
  }));
  if (!found.length) hits.innerHTML = '<li class="nothing">見つかりません。</li>';
  const count = words.length ? rows.filter(r => matches(r, words)).length : 0;
  byId("only").hidden = !count;
  byId("only").textContent = count+" 項目だけを表示（Ctrl+Enter）";
  choose(0);
}
function show(row) {
  if (row.hidden) reset();
  sheet.scrollTop += row.getBoundingClientRect().top - document.querySelector(".columns").getBoundingClientRect().bottom;
  row.classList.remove("found");
  void row.offsetWidth;  // starts the short highlight again
  row.classList.add("found");
}
function go() {
  const entry = found[chosen]?.entry;
  if (!entry) return;
  finder.close();
  if (entry.link) openLink(entry.link);
  else { show(entry.row); flash(entry.row, terms(query.value)); }
}
// The searched words glow for a few seconds after the jump.
let flashEnd = 0;
if (window.Highlight && CSS.highlights) document.head.append(Object.assign(document.createElement("style"),
  {textContent: "::highlight(specsheet-found){background:#FFB84D;color:#000}"}));
function flash(row, words) {
  if (!window.Highlight || !CSS.highlights || !words.length) return;
  let text = "";
  const at = [], ranges = [], walk = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(), cell = null; node; node = walk.nextNode()) {
    const own = node.parentElement.closest(".cellBody,.cellHead");
    if (own !== cell) { text += "\n"; at.push(null); cell = own; }
    let i = 0;
    for (const c of node.data) {
      if (/\S/.test(c) || !/\s$/.test(text)) for (const f of fold(c) || c) { text += f; for (let k=0; k<f.length; k++) at.push([node,i,i+c.length]); }
      i += c.length;
    }
  }
  for (const word of words) for (let i = text.indexOf(word); i >= 0; i = text.indexOf(word, i+word.length)) {
    const from = at[i], to = at[i+word.length-1];
    if (!from || !to) continue;
    const range = new Range();
    range.setStart(from[0], from[1]);
    range.setEnd(to[0], to[2]);
    if (range.getBoundingClientRect().height) ranges.push(range);
  }
  const mark = new Highlight(...ranges);
  mark.priority = 9;
  CSS.highlights.set("specsheet-found", mark);
  clearTimeout(flashEnd);
  flashEnd = setTimeout(() => CSS.highlights.delete("specsheet-found"), 5000);
  // A hit far down in a long row is brought onto the screen.
  const top = Math.min(...ranges.map(r => r.getBoundingClientRect().top)), box = sheet.getBoundingClientRect();
  if (ranges.length && top > box.bottom-40) sheet.scrollTop += top-box.top-box.height/3;
}
// One item back or on, without scrolling by hand. A row longer than the
// screen is first shown to its end.
function step(way) {
  const top = document.querySelector(".columns").getBoundingClientRect().bottom, end = sheet.getBoundingClientRect().bottom;
  const open = rows.filter(r => !r.hidden && !r.classList.contains("again"));
  const now = open.filter(r => r.getBoundingClientRect().top <= top+4).pop();
  if (!now) return way > 0 && open.length ? show(open[0]) : undefined;
  const box = now.getBoundingClientRect(), page = (end-top)*.85;
  if (way > 0 && box.bottom > end+4) { sheet.scrollTop += Math.min(page, box.bottom-end+1); return; }
  if (way < 0 && box.top < top-4) { sheet.scrollTop -= Math.min(page, top-box.top); return; }
  const next = open[open.indexOf(now)+way];
  if (next) show(next);
}
byId("nextRow").onclick = () => step(1);
byId("prevRow").onclick = () => step(-1);
// N and P like Emacs; Ctrl+N belongs to the browser and Ctrl+P prints, so Ctrl+M opens the note
//. While somebody types, all three stay with the text.
document.addEventListener("keydown", e => {
  if (e.altKey || e.metaKey || e.shiftKey || e.isComposing || e.defaultPrevented || document.querySelector("dialog[open]") ||
      e.target.closest?.("textarea,select,[contenteditable],input:not([type=checkbox]):not([type=radio])")) return;
  const key = e.key === "Process" ? e.code.replace("Key","").toLowerCase() : e.key.toLowerCase();
  if (e.ctrlKey ? key !== "m" : key !== "n" && key !== "p") return;
  e.preventDefault();
  e.stopImmediatePropagation();
  if (e.ctrlKey) byId("memo").click();
  else step(key === "n" ? 1 : -1);
}, true);
function filter(words, label) {
  only = words?.length ? words : null;
  let count = 0;
  for (const row of rows) { row.hidden = !!only && !matches(row, only); if (!row.hidden) count++; }
  sheet.scrollTop = 0;
  byId("filtered").hidden = !only;
  if (only) byId("filtered").firstElementChild.textContent = `「${label}」 ${count} / ${rows.length} 項目`;
  byId("empty").hidden = count > 0;
}
function reset() { filter(null); }
const agreedOnly = byId("agreedOnly"), searchButton = byId("find");
if (agreedOnly) {
  const updateSearch = () => searchButton.setAttribute("aria-disabled", agreedOnly.checked);
  agreedOnly.addEventListener("change", updateSearch);
  updateSearch();
}
function openFinder() {
  if (agreedOnly?.checked) return;
  if (shortcuts.open) shortcuts.close();
  if (!finder.open) { index = entries(); finder.showModal(); }
  query.focus();
  query.select();
  search();
}
searchButton.onclick = openFinder;
byId("filtered").onclick = reset;
byId("only").onclick = () => { filter(terms(query.value), query.value.trim()); finder.close(); };
finder.onclick = e => { if (e.target === finder) finder.close(); };
query.oninput = search;
query.onkeydown = e => {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); choose(chosen+(e.key === "ArrowDown" ? 1 : -1)); }
  else if (e.key === "Enter") {
    e.preventDefault();
    if ((e.ctrlKey || e.metaKey) && !byId("only").hidden) byId("only").click();
    else go();
  }
};
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
    e.preventDefault();
    e.stopPropagation();
    openFinder();
  }
}, true);
const follow = byId("follow");
const followKey = "specsheet-follow-video";
let started = false, wanted = null;
try {
  if (follow && localStorage.getItem(followKey) === "off") follow.setAttribute("aria-pressed", "false");
} catch {}
if (follow) follow.onclick = () => {
  const on = follow.getAttribute("aria-pressed") !== "true";
  follow.setAttribute("aria-pressed", String(on));
  try { localStorage.setItem(followKey, on ? "on" : "off"); } catch {}
};
for (const name of ["play", "seeking"]) video.addEventListener(name, () => { started = true; });

function followRow(row, smooth) {
  if (!row || row.hidden || table.classList.contains("collapsed") || document.fullscreenElement) return;
  const top = row.getBoundingClientRect().top - document.querySelector(".columns").getBoundingClientRect().bottom;
  const near = Math.abs(top) < sheet.clientHeight;
  const animate = smooth && near && !calm.matches;
  sheet.scrollTo({top: sheet.scrollTop + top, behavior: animate ? "smooth" : "instant"});
}

function mark() {
  let active;
  for (const link of links) {
    const data = link.dataset;
    if (data.video === source && Number(data.time) <= video.currentTime+.002 &&
        (!active || Number(data.time) > Number(active.dataset.time) ||
         (link === wanted && Number(data.time) === Number(active.dataset.time)))) active = link;
  }
  if (current === active) return;
  current = active;
  links.forEach(link => link.classList.toggle("current", link === active));
  rows.forEach(row => row.classList.toggle("active", !!active && row.contains(active)));
  const editing = document.activeElement?.closest("textarea, input:not([type=checkbox]):not([type=radio]), [contenteditable]:not([contenteditable=false])");
  if (started && follow?.getAttribute("aria-pressed") === "true" && !table.contains(editing)) {
    followRow(active?.closest("article"), true);
  }
}
function play(name, seconds) {
  started = true;
  if (folded.delete(VIDEO)) layout();
  video.focus({preventScroll:true});
  if (name !== source) {
    if (source === mainSource) resumeTime = video.currentTime;
    source = name;
    byId("back").hidden = name === mainSource;
    byId("error").hidden = true;
    const rate = video.playbackRate;
    video.src = "src/"+name;
    video.playbackRate = rate;
  }
  video.onloadedmetadata = null;
  const start = () => {
    video.onloadedmetadata = null;
    video.currentTime = seconds;
    mark();
  };
  if (video.readyState >= 1) start();
  else video.onloadedmetadata = start;
  video.play().catch(() => {});
}
function openLink(link) {
  if (!link) return;
  if (folded.delete(kinds.indexOf("work"))) layout();
  wanted = link;
  play(link.dataset.video, Number(link.dataset.time));
  const row = link.closest("article");
  if (row?.hidden) reset();
  followRow(row, false);
  sheet.scrollLeft = sheet.scrollWidth;
  // A section started from the table stops at its end;
  // playing on from the player itself continues through the whole video.
  stopAt = {source, chapter: null, time: Number(link.dataset.time)};
}
let stopAt = null;
function sectionEnd() {
  if (!stopAt || stopAt.source !== source || !chapters.length) return null;
  if (stopAt.chapter === null) stopAt.chapter = chapterIndex(stopAt.time);
  return chapters[stopAt.chapter+1]?.start ?? null;
}
video.addEventListener("timeupdate", () => {
  const end = sectionEnd();
  if (end !== null && !video.paused && video.currentTime >= end-.05) {
    video.pause();
    video.currentTime = end-.05;
    stopAt = null;
  }
});
// Any other way of moving the playhead ends the section mode.
for (const name of ["seeking"]) video.addEventListener(name, () => {
  const end = sectionEnd();
  if (stopAt && end !== null && (video.currentTime < stopAt.time-.5 || video.currentTime > end)) stopAt = null;
});
for (const link of links) link.onclick = e => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  openLink(link);
};
byId("back").onclick = () => play(mainSource, resumeTime);
video.ontimeupdate = video.onseeked = mark;
video.onerror = () => byId("error").hidden = false;
function deepLink() {
  openLink(links.find(link => link.hash === location.hash));
}
layout();
mark();
window.addEventListener("hashchange", deepLink);
if (video.readyState >= 1) deepLink();
else video.addEventListener("loadedmetadata", deepLink, {once:true});
// The printout carries every row and column, the confirmations and the notes
// as text; the stylesheet's print rules leave out the video and controls.
byId("print").onclick = () => window.print();
document.querySelectorAll("nav button").forEach((button, i) => {
  button.onclick = () => {
    if (folded.delete(i)) layout();
    const cell = document.querySelector(".columns").children[i];
    sheet.scrollLeft += cell.getBoundingClientRect().left - sheet.getBoundingClientRect().left;
  };
});

const rates = JSON.parse(video.dataset.rates);
const files = Object.keys(rates);
const shortcuts = byId("keys");
// A picture in 実装 opens large; × , Esc or a click beside it closes it.
const large = byId("picture");
document.addEventListener("click", e => {
  const small = e.target.closest?.(".pic button")?.firstElementChild;
  if (small) {
    const big = large.querySelector("img");
    big.src = small.getAttribute("src");
    big.alt = large.querySelector("strong").textContent = small.alt;
    large.showModal();
  } else if (e.target === large) large.close();
});
// A name typed on the page may not exist here: say so instead of a broken frame.
document.addEventListener("error", e => {
  if (e.target.matches?.(".pic img")) e.target.closest("button").replaceWith("図が見つかりません："+e.target.getAttribute("src"));
}, true);
function seekTo(t) {
  if (Number.isFinite(video.duration)) {
    video.currentTime = Math.min(video.duration, Math.max(0, t));
  }
}
function chapterStep(direction) {
  const times = sections().map(item => item.start);
  const t = video.currentTime;
  if (direction > 0) seekTo(times.find(x => x > t+.05) ?? video.duration);
  else seekTo(times.reverse().find(x => x < t-.05) ?? 0);
}
function switchFile(direction) {
  const next = files[files.indexOf(source)+direction];
  if (next) play(next, 0);
}
const maxRate = 4;
document.addEventListener("keydown", event => {
  if (event.defaultPrevented || event.isComposing || event.metaKey || shortcuts.open || finder.open || large.open ||
      event.target.closest("input, textarea, select, button, [contenteditable], #split") ||
      folded.has(VIDEO)) return;
  const key = event.key.toLowerCase();
  const t = video.currentTime;
  const arrow = key === "arrowleft" ? -1 : key === "arrowright" ? 1 : 0;
  if (event.ctrlKey || event.altKey) {
    const mac = /Mac/.test(navigator.platform);
    if (!arrow || event.shiftKey || (mac ? !event.altKey || event.ctrlKey :
        !event.ctrlKey || event.altKey)) return;
    chapterStep(arrow);
  } else if (arrow) seekTo(t + arrow*5);
  else if (/^[0-9]$/.test(key)) seekTo(video.duration*Number(key)/10);
  else if (key === "k" || key === " " || key === "mediaplaypause") {
    if (!event.repeat) video.paused ? video.play().catch(()=>{}) : video.pause();
  } else if (key === "j" || key === "l") seekTo(t + (key === "j" ? -10 : 10));
  else if (key === "home" || key === "end") seekTo(key === "home" ? 0 : video.duration);
  else if (key === "m") byId("sound").click();
  else if (key === "arrowup" || key === "arrowdown") {
    video.volume = Math.max(0, Math.min(1, video.volume+(key === "arrowup" ? .05 : -.05)));
  } else if (key === "." || key === ",") {
    if (video.paused) seekTo(t + (key === "." ? 1 : -1)/rates[source]);
  } else if (key === ">" || key === "<") {
    video.playbackRate = Math.max(.25, Math.min(maxRate, video.playbackRate+(key === ">" ? .25 : -.25)));
  } else if (key === "f") {
    if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
    else video.parentElement.requestFullscreen?.().catch(()=>{});
  } else if (key === "i" && document.pictureInPictureEnabled) {
    if (document.pictureInPictureElement) document.exitPictureInPicture().catch(()=>{});
    else video.requestPictureInPicture().catch(()=>{});
  } else if (key === "c" && video.textTracks.length) {
    const track = video.textTracks[0];
    track.mode = track.mode === "showing" ? "disabled" : "showing";
  } else if (key === "mediastop") { video.pause(); seekTo(0); }
  else if ((key === "n" && event.shiftKey) || key === "mediatracknext") switchFile(1);
  else if ((key === "p" && event.shiftKey) || key === "mediatrackprevious") switchFile(-1);
  else if (key === "/") openFinder();
  else if (key === "?") shortcuts.showModal();
  else return;
  event.preventDefault();
}, true);

// Native controls remain available until the local media metadata is ready.
const bar = byId("seek");
const parts = byId("segments");
const jump = byId("jump");
const hint = byId("hint");
const chapterData = JSON.parse(video.dataset.chapters);
let chapters = [];
function sections() {
  if (source === mainSource && chapterData.length) return chapterData;
  const items = new Map([[0, "導入"]]);
  for (const link of links) {
    if (link.dataset.video === source) {
      items.set(Number(link.dataset.time), link.lastChild.textContent);
    }
  }
  return [...items].sort((a,b) => a[0]-b[0]).map(([start,title]) => ({start,title}));
}
function stamp(t) {
  const whole = Math.floor(t);
  const two = n => String(n).padStart(2, "0");
  return (whole >= 3600 ? Math.floor(whole/3600)+":" : "")+
    two(Math.floor(whole/60)%60)+":"+two(whole%60);
}
function chapterIndex(t) {
  const next = chapters.findIndex(x => x.start > t+.002);
  return next < 0 ? chapters.length-1 : Math.max(0,next-1);
}
function progress() {
  if (!chapters.length || !Number.isFinite(video.duration)) return;
  const t = video.currentTime;
  const index = chapterIndex(t);
  bar.style.setProperty("--position", 100*t/video.duration+"%");
  bar.setAttribute("aria-valuenow", t.toFixed(3));
  bar.setAttribute("aria-valuetext", stamp(t)+" "+chapters[index].title);
  byId("clock").textContent = stamp(t)+" / "+stamp(video.duration);
  if (jump.selectedIndex !== index) jump.selectedIndex = index;
}
function initBar() {
  if (!Number.isFinite(video.duration)) return;
  chapters = sections();
  parts.replaceChildren();
  jump.replaceChildren();
  chapters.forEach(({start,title},i) => {
    const tick = document.createElement("span");
    tick.style.flexGrow = (chapters[i+1]?.start ?? video.duration)-start;
    parts.append(tick);
    jump.add(new Option(stamp(start)+"　"+title, String(i)));
  });
  bar.setAttribute("aria-valuemax", video.duration.toFixed(3));
  progress();
  byId("player").hidden = false;
  video.controls = false;
}
function showHint(e) {
  const rect = bar.getBoundingClientRect();
  const x = Math.min(rect.width, Math.max(0, e.clientX-rect.left));
  const t = video.duration*x/rect.width;
  hint.textContent = stamp(t)+"　"+chapters[chapterIndex(t)].title;
  hint.hidden = false;
  hint.style.left = Math.max(0,Math.min(rect.width-hint.offsetWidth,x-hint.offsetWidth/2))+"px";
  return t;
}
let pointer;
bar.onpointerdown = e => {
  if (e.button !== 0 || !e.isPrimary) return;
  bar.setPointerCapture(e.pointerId);
  pointer = {id:e.pointerId, x:e.clientX, dragged:false};
  showHint(e);
};
bar.onpointermove = e => {
  const t = showHint(e);
  if (pointer?.id !== e.pointerId) return;
  if (Math.abs(e.clientX-pointer.x)>3) pointer.dragged = true;
  if (pointer.dragged) seekTo(t);
};
bar.onpointerup = e => {
  if (pointer?.id !== e.pointerId) return;
  const t = showHint(e);
  if (pointer.dragged) seekTo(t);
  else play(source, t);
  pointer = null;
  hint.hidden = true;
};
bar.onpointercancel = bar.onlostpointercapture = () => { pointer = null; hint.hidden = true; };
bar.onpointerleave = () => { if (!pointer) hint.hidden = true; };
jump.onchange = () => play(source, chapters[jump.selectedIndex].start);
function toggle() {
  video.focus({preventScroll:true});
  if (video.paused) video.play().catch(()=>{});
  else video.pause();
}
video.onclick = byId("toggle").onclick = toggle;
function toggleFull() {
  if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
  else video.parentElement.requestFullscreen?.().catch(()=>{});
}
video.ondblclick = byId("full").onclick = toggleFull;
byId("sound").onclick = () => {
  if (!video.volume) {
    video.volume = 0.25;
    video.muted = false;
  } else video.muted = !video.muted;
};
byId("volume").oninput = e => { video.volume = Number(e.target.value); video.muted = false; };
const rate = byId("rate");
for (let n=1; n<=maxRate*4; n++) rate.add(new Option(n/4+"×",n/4));
rate.onchange = () => video.playbackRate = Number(rate.value);
// A case may start the video faster.
video.defaultPlaybackRate = video.playbackRate = Number(video.dataset.defaultRate) || 1;
function controls() {
  const button = byId("toggle");
  button.textContent = video.paused ? "▶" : "Ⅱ";
  button.title = (video.paused ? "再生" : "一時停止")+" (K)";
  button.setAttribute("aria-label",button.title);
  byId("volume").value = video.muted ? 0 : video.volume;
  const level = Math.round(100 * Number(byId("volume").value)) + "%";
  byId("volume").setAttribute("aria-valuetext", level);
  byId("volume").title = "音量 " + level;
  const silent = video.muted || !video.volume;
  const sound = byId("sound");
  sound.classList.toggle("muted", silent);
  const action = silent ? "消音を解除" : "消音";
  sound.setAttribute("aria-label",action);
  sound.title = action+" (M)";
  rate.value = video.playbackRate;
}
for (const name of ["play","pause","volumechange","ratechange"]) video.addEventListener(name, controls);
for (const name of ["timeupdate","seeked","seeking"]) video.addEventListener(name, progress);
video.addEventListener("loadedmetadata", initBar);
if (video.readyState>=1) initBar();
controls();
