"use strict";
// The original PDF of a quoted text. Only the small mark in the head reacts, never the words: the mouse on it shows the place,
// a press opens the whole page with the words in yellow. Both come from ONE picture of the page; data-paper names it and the marks.
// "only": true = the picture is itself the cut, for a PDF that may not be shown as a whole page.
(() => {
const make = (tag, text) => { const e = document.createElement(tag); if (text) e.textContent = text; return e; };
const peek = make("div"), paper = make("dialog");
peek.id = "peek";
peek.hidden = true;
peek.setAttribute("role", "tooltip");
paper.id = "paper";
document.body.append(peek, paper);
let wait = 0, over = null, byMouse = false;
const of = mark => JSON.parse(mark.dataset.paper)[0];
const name = p => `元の PDF（${p.name}）の ${p.page} ページ`;
function leaf(p) {
  const sheet = make("div"), img = make("img");
  sheet.className = "leaf";
  img.src = p.src;
  img.alt = name(p);
  sheet.append(img, ...(p.marks || []).map(([x, y, w, h]) => {
    const place = make("mark");
    place.style.cssText = `left:${100*x}%;top:${100*y}%;width:${100*w}%;height:${100*h}%`;
    return place;
  }));
  return [sheet, img];
}
function hidePeek() { clearTimeout(wait); over = null; peek.hidden = true; }
async function showPeek(mark) {
  hidePeek();
  over = mark;
  const p = of(mark), [sheet, img] = leaf(p), view = make("div"), marks = p.only || !p.marks?.length ? [[0, 0, 1, 1]] : p.marks;
  await img.decode().catch(() => {});
  if (over !== mark) return;
  const line = Math.min(...marks.map(m => m[3]))*1.6;  // about one line more above and below: one sees where the words stand
  const left = Math.max(0, Math.min(...marks.map(m => m[0]))-.012), top = Math.max(0, Math.min(...marks.map(m => m[1]))-line);
  const wide = Math.min(1, Math.max(...marks.map(m => m[0]+m[2]))+.012)-left, high = Math.min(1, Math.max(...marks.map(m => m[1]+m[3]))+line)-top;
  const shape = img.naturalHeight/img.naturalWidth || 1.414, a4 = p.only ? img.naturalWidth || 460 : shape < 1 ? 1123 : 794;  // never larger than on paper
  const width = Math.min(a4, Math.min(460, innerWidth-34)/wide, (innerHeight-70)/(high*shape));
  view.className = "view";
  view.style.cssText = `width:${width*wide}px;height:${width*shape*high}px`;
  sheet.style.cssText = `width:${width}px;left:${-width*left}px;top:${-width*shape*top}px`;
  view.append(sheet);
  peek.replaceChildren(make("small", name(p)+(p.only ? "" : "（押すとページを開く）")), view);
  peek.hidden = false;
  const at = mark.getBoundingClientRect(), size = peek.getBoundingClientRect();
  peek.style.top = Math.max(6, at.bottom+6+size.height <= innerHeight ? at.bottom+6 : at.top-6-size.height)+"px";
  peek.style.left = Math.max(6, Math.min(at.left, innerWidth-size.width-6))+"px";
}
async function openPaper(mark) {
  hidePeek();
  const p = of(mark), [sheet, img] = leaf(p), shut = make("button", "×"), roll = make("div");
  roll.className = "roll";  // only the page moves, the name and × stay
  roll.append(sheet);
  shut.setAttribute("aria-label", "閉じる");
  shut.onclick = () => paper.close();
  paper.setAttribute("aria-label", name(p));
  paper.replaceChildren(shut, make("strong", name(p)+(p.pages ? `（全 ${p.pages} ページ）` : "")), roll);
  paper.showModal();
  await img.decode().catch(() => {});
  sheet.classList.toggle("lies", img.naturalWidth > img.naturalHeight);
  sheet.querySelector("mark")?.scrollIntoView({block:"center", inline:"center"});
}
for (const mark of document.querySelectorAll("button.paperOpen")) {
  mark.addEventListener("pointerenter", e => { if (e.pointerType === "mouse" && !e.buttons) { clearTimeout(wait); wait = setTimeout(() => showPeek(mark), 300); } });
  mark.addEventListener("pointerleave", hidePeek);
  mark.addEventListener("click", e => { byMouse = e.detail > 0; openPaper(mark); });
}
paper.addEventListener("click", e => { if (e.target === paper) paper.close(); });  // a press beside the page
// Closed again, the mark has the focus. After a click the next space belongs to the film, not to the mark; who came by key stays there.
paper.addEventListener("close", () => { if (byMouse) document.activeElement?.blur(); });
paper.addEventListener("keydown", e => e.stopPropagation());  // its keys are not the keys of the film
document.addEventListener("scroll", hidePeek, {capture:true, passive:true});
addEventListener("blur", hidePeek);
})();
