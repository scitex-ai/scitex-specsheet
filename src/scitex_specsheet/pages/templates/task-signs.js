"use strict";
(() => {
  const cells = document.querySelectorAll("article .own");
  if (!cells.length) return;
  const labels =
    document.documentElement.lang === "ja"
      ? { "☑": "完了", "☐": "まだ完了していない" }
      : { "☑": "Done", "☐": "Not yet done" };

  // The editor redraws implementation with plain task glyphs. Upgrade only
  // its markerless points. Ordinary bullets and literal glyphs are left alone.
  function update(cell) {
    for (const item of cell.querySelectorAll("ul.points li[style]")) {
      const text = item.firstChild;
      if (item.style.listStyle !== "none" || text?.nodeType !== Node.TEXT_NODE)
        continue;
      const glyph = text.data[0];
      if (!Object.hasOwn(labels, glyph) || text.data[1] !== " ") continue;

      item.style.removeProperty("list-style");
      item.style.removeProperty("margin-left");
      text.data = text.data.slice(2);
      const sign = document.createElement("span");
      sign.className = glyph === "☑" ? "taskSign taskDone" : "taskSign";
      sign.setAttribute("role", "img");
      sign.setAttribute("aria-label", labels[glyph]);
      item.classList.add("taskPoint");
      item.prepend(sign);
    }
  }

  for (const cell of cells) {
    update(cell);
    new MutationObserver(() => update(cell)).observe(cell, {
      childList: true,
      subtree: true,
    });
  }
})();
