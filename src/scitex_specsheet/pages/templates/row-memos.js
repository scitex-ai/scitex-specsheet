  const rowMemos = new Map();
  const pendingRowSaves = new Map();
  const japanese = document.documentElement.lang === "ja";
  const rowMemoLabel = japanese ? "行のメモ" : "Row memo";
  const saveFailed = japanese ? "メモを共有先に保存できませんでした。" : "The memo could not be saved to the server.";
  const memoHistory = item => rowMemos.get(item.row)?.history || list;
  function reportRowSave(item, ok, sent) {
    if (pendingRowSaves.get(item.row) !== sent) return;
    const status = rowMemos.get(item.row)?.status;
    if (!status) return;
    status.textContent = ok ? "" : saveFailed;
    status.hidden = ok;
  }
  for (const row of document.querySelectorAll("article[data-row]:not(.again)")) {
    const key = row.dataset.row;
    const owner = document.createElement("section");
    const form = document.createElement("form"), box = document.createElement("textarea");
    const save = document.createElement("button"), status = document.createElement("small");
    const history = document.createElement("div");
    owner.className = "rowMemo";
    history.className = "rowMemoHistory";
    status.className = "saveFault";
    status.setAttribute("role", "status");
    status.hidden = true;
    box.rows = 2;
    box.setAttribute("aria-label", rowMemoLabel);
    save.textContent = japanese ? "保存" : "Save";
    const keep = () => {
      const text = box.value.trim();
      if (!text) return;
      if (!party()) {
        askWho(japanese ? "先に、どちらの会社かを選んでください。" : "Choose which company you represent first.");
        return;
      }
      read();
      const id = Math.max(0, ...timeline().map(n => n.id)) + 1;
      const chapter = row.querySelector(".cellHead strong")?.textContent.trim() || row.dataset.group;
      box.value = "";
      store({time:0, file:"", row:key, version:pageVersion, chapter, id, rev:1, text, date:new Date().toISOString(), party:party()});
      render();
    };
    form.onsubmit = event => { event.preventDefault(); keep(); };
    box.onblur = keep;
    box.onkeydown = event => {
      if (event.isComposing || event.key !== "Enter" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      keep();
    };
    form.append(box, save, status);
    owner.append(form, history);
    row.append(owner);
    rowMemos.set(key, {history, status});
  }
