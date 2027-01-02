  const rowMemos = new Map();
  const japanese = document.documentElement.lang === "ja";
  const rowMemoLabel = japanese ? "行のメモ" : "Row memo";
  const saveFailed = japanese ? "メモを共有先に保存できませんでした。" : "The memo could not be saved to the server.";
  const chooseCompany = japanese ? "会社を選ぶまで、メモはこの欄に残ります。" : "Your text stays here until you choose a company.";
  const memoHistory = item => rowMemos.get(item.row)?.history || list;
  function reportRowSaves() {
    for (const [key, {status}] of rowMemos) {
      const hidden = !deliveryWarnings.has(key);
      if (status.hidden === hidden) continue;
      status.hidden = hidden;
      status.textContent = hidden ? "" : saveFailed;
    }
  }
  for (const row of document.querySelectorAll("article[data-row]:not(.again)")) {
    const key = row.dataset.row;
    const rowDraft = draftKey(rowScope, ["row", key]);
    const owner = document.createElement("section");
    const form = document.createElement("form"), box = document.createElement("textarea");
    const save = document.createElement("button"), status = document.createElement("small");
    const add = document.createElement("button"), hint = document.createElement("small");
    const history = document.createElement("div");
    owner.className = "rowMemo";
    history.className = "rowMemoHistory";
    status.className = "saveFault";
    status.setAttribute("role", "status");
    status.hidden = true;
    hint.setAttribute("role", "status");
    hint.hidden = true;
    form.hidden = true;
    add.className = "addMemo";
    add.type = "button";
    add.textContent = japanese ? "＋ メモ" : "+ Memo";
    const show = () => {
      add.hidden = true;
      form.hidden = false;
    };
    add.onclick = () => {
      box.value = readDraft(rowDraft)?.text ?? "";
      show();
      box.focus();
    };
    box.rows = 2;
    box.placeholder = rowMemoLabel;
    box.setAttribute("aria-label", rowMemoLabel);
    save.textContent = japanese ? "保存" : "Save";
    const draft = readDraft(rowDraft);
    if (draft?.text) {
      box.value = draft.text;
      show();
    }
    box.oninput = () => writeDraft(rowDraft, box.value ? {text:box.value} : null);
    const recovery = draftRecovery(rowDraft, saved => {
      if (box.value) return false;
      box.value = saved.text;
      show();
      box.focus();
      return true;
    });
    const close = () => {
      writeDraft(rowDraft, null);
      box.value = "";
      form.hidden = true;
      add.hidden = false;
      hint.hidden = true;
    };
    const keep = explicit => {
      const text = box.value.trim();
      if (!text) { close(); return; }
      if (!party()) {
        hint.textContent = chooseCompany;
        hint.hidden = false;
        if (explicit) askWho(chooseCompany);
        return;
      }
      read();
      const id = Math.max(0, ...timeline().map(n => n.id)) + 1;
      const chapter = row.querySelector(".cellHead strong")?.textContent.trim() || row.dataset.group;
      store({time:0, file:"", row:key, version:pageVersion, chapter, id, thread:newMemoThread(), rev:1, text, date:new Date().toISOString(), party:party()});
      close();
      render();
    };
    form.onsubmit = event => { event.preventDefault(); keep(true); };
    saveOnEditorExit(form, () => keep(false));
    box.onkeydown = event => {
      if (event.isComposing || event.key !== "Enter" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      keep(true);
    };
    form.append(box, save, hint);
    owner.append(add, form, status, history);
    if (recovery) owner.insertBefore(recovery, form);
    row.append(owner);
    rowMemos.set(key, {history, status});
  }
