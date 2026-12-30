({paper}) => {
  const rows = [...document.querySelectorAll("article")];
  const cells = document.querySelectorAll("article .cellHead, article .cellBody, .agreementBody");
  const findings = [], fragments = [];
  const box = rect => [rect.left, rect.top, rect.right, rect.bottom];
  const range = document.createRange();
  const geometry = node => {
    range.selectNodeContents(node);
    return [...range.getClientRects()].filter(rect => rect.width && rect.height);
  };
  const tolerance = 1.5;
  const clips = (style, axis) => /^(hidden|clip)$/.test(style[axis]);
  const rowOf = cell => rows.indexOf(cell.closest("article")) + 1;
  const add = (kind, row, text) => findings.push({kind, row, text: text.trim().slice(0, 70)});
  let id = 0;
  for (const cell of cells) {
    const row = rowOf(cell);
    const lines = new Map();
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode());) {
      const parent = node.parentElement;
      const text = node.textContent;
      if (!text.trim() || parent.closest(".folded,.iconOnly,[hidden],[aria-hidden='true']")) continue;
      const rects = geometry(node);
      if (!rects.length || getComputedStyle(parent).visibility !== "visible") continue;
      id++;
      const clipping = [];
      for (let ancestor = parent; ancestor; ancestor = ancestor.parentElement) {
        // The documented sheet and page scroll containers may obscure offscreen rows.
        if (ancestor.matches(".sheet,.table,main,body,html")) continue;
        const style = getComputedStyle(ancestor);
        if (clips(style, "overflowX") || clips(style, "overflowY")) {
          clipping.push([ancestor.getBoundingClientRect(), style]);
        }
      }
      if (rects.some(rect => (paper && (
        rect.left < -tolerance || rect.right > document.documentElement.clientWidth + tolerance
      )) || clipping.some(([bounds, style]) =>
        (clips(style, "overflowX") && (rect.left < bounds.left - tolerance || rect.right > bounds.right + tolerance)) ||
        (clips(style, "overflowY") && (rect.top < bounds.top - tolerance || rect.bottom > bounds.bottom + tolerance))
      ))) add("text cut off at a cell edge", row, text);
      if (!paper) {
        for (const rect of rects) fragments.push({id, row, text, coords: box(rect)});
      }
      if (!paper || !cell.classList.contains("cellBody")) continue;
      let offset = 0;
      for (const character of text) {
        range.setStart(node, offset);
        offset += character.length;
        range.setEnd(node, offset);
        if (!character.trim()) continue;
        const rect = range.getBoundingClientRect();
        if (!rect.width || !rect.height) continue;
        const line = Math.round(rect.bottom / 3);
        lines.set(line, 1 + (lines.get(line) || 0));
      }
    }
    const tinyLines = [...lines.values()].filter(count => count <= 2).length;
    if (tinyLines >= 3 && tinyLines >= lines.size / 2) {
      add("column too narrow", row, cell.textContent);
    }
  }
  return {
    findings, fragments,
    rows: rows.map(row => ({height: row.getBoundingClientRect().height, text: row.textContent.trim().slice(0, 70)})),
  };
}
