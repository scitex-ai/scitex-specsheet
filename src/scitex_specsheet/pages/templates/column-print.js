/* Build a print table from the live cells, including changes made on the page. */
(() => {
  function add(parent, tag, text) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    parent.append(element);
    return element;
  }

  function printTable() {
    const original = document.querySelector(".sheet > .table");
    document.querySelector(".columnPrint")?.remove();
    const print = document.createElement("section");
    print.className = "columnPrint";
    original.before(print);
    const headings = [...document.querySelectorAll(".columns > [data-column], .videoHead[data-column]")];
    const japanese = document.documentElement.lang === "ja";
    const notices = add(print, "ul");
    const selected = headings.filter(heading => {
      const {column, label, print: paper} = heading.dataset;
      const excluded = paper === "no";
      const closed = column === "video" ? heading.closest("aside").hidden : heading.classList.contains("folded");
      if (!excluded && !closed) return true;
      const reason = excluded ? (japanese ? "印刷対象外" : "left out") : (japanese ? "折りたたみ中" : "folded");
      add(notices, "li", japanese ? label + "（" + reason + "）" : label + " (" + reason + ")");
      return false;
    });
    const table = add(print, "table");
    const headers = add(add(table, "thead"), "tr");
    for (const heading of selected) add(headers, "th", heading.dataset.label).scope = "col";
    const includesVideo = selected.some(heading => heading.dataset.column === "video");
    let body;
    for (const block of original.children) {
      if (block.matches("article")) {
        if (!includesVideo && block.classList.contains("again")) continue;
        body = add(table, "tbody");
        const row = add(body, "tr");
        let repeatedRef;
        for (const {dataset: {column}} of selected) {
          let cell = add(row, "td");
          if (column === "video") {
            cell.append(block.querySelector(".videoPrint").content.cloneNode(true));
            continue;
          }
          const content = block.querySelector(':scope > [data-column="' + column + '"]').cloneNode(true);
          content.querySelectorAll(".excerptCutout, .excerptToggle, .paperOpen").forEach(el => el.remove());
          if (column === "implementation") {
            content.querySelectorAll("img.thumb, a[data-time]").forEach(el => el.remove());
          }
          if (column === "spec" && content.querySelector(".specTable")) {
            const wideRow = document.createElement("tr");
            body.insertBefore(wideRow, row);
            cell = add(wideRow, "td");
            cell.colSpan = selected.length;
            repeatedRef = block.querySelector(".specTablePrintRef").cloneNode(true);
          }
          cell.append(content);
        }
        if (repeatedRef) row.cells[0].prepend(repeatedRef);
      } else if (block.matches(".agreementGroup, footer:not(:empty)")) {
        body = add(table, "tbody");
        const cell = add(add(body, "tr"), "td");
        cell.colSpan = Math.max(1, selected.length);
        cell.append(block.cloneNode(true));
      }
    }
    document.body.classList.add("columnPrintReady");
  }
  window.addEventListener("beforeprint", printTable);
  window.addEventListener("afterprint", () => {
    document.body.classList.remove("columnPrintReady");
    document.querySelector(".columnPrint")?.remove();
  });
})();
