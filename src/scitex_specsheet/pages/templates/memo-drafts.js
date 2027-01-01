  const writer = crypto.getRandomValues(new Uint32Array(4)).join("-");
  // Each open page has its own keys. A closed page offers its drafts to the next one.
  const draftKey = (draftScope, field) => "specsheet-note-draft/" + JSON.stringify([draftScope, field]);
  const filmDraft = draftKey(scope, "film");
  const ownedDrafts = new Set();
  const openKey = key => key + "/open/" + writer;
  const closedKey = key => key + "/closed/" + writer;
  const copiedKey = key => key.replace(/\/(?:open|closed)\/([^/]+)$/, "/copied/$1");
  let revision = 0;
  function unreadDraft(key) {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const draft = JSON.parse(raw);
    return draft?.revision && localStorage.getItem(copiedKey(key)) === draft.revision ? null : draft;
  }
  function readDraft(key) {
    try {
      const own = localStorage.getItem(openKey(key));
      if (own) return JSON.parse(own);
      const closed = Object.keys(localStorage).filter(k => k.startsWith(key + "/closed/"));
      for (const previous of [key, ...closed]) {
        const draft = unreadDraft(previous);
        if (!draft) continue;
        if (writeDraft(key, draft)) localStorage.removeItem(previous);
        return draft;
      }
      return null;
    } catch { return null; }
  }
  function writeDraft(key, draft) {
    try {
      if (draft) {
        const value = {...draft, revision:writer + ":" + ++revision};
        localStorage.setItem(openKey(key), JSON.stringify(value));
        ownedDrafts.add(key);
      } else {
        localStorage.removeItem(openKey(key));
        ownedDrafts.delete(key);
      }
      return true;
    } catch { temporary = true; return false; }
  }
  function draftRecovery(key, restore) {
    const picker = document.createElement("details");
    const heading = document.createElement("summary");
    const japanese = document.documentElement.lang === "ja";
    heading.textContent = japanese ? "保存された下書きをコピー" : "Copy a saved draft";
    picker.append(heading);
    try {
      for (const savedKey of Object.keys(localStorage)) {
        if (savedKey === openKey(key) || !savedKey.startsWith(key + "/open/")) continue;
        const draft = unreadDraft(savedKey);
        if (!draft?.text) continue;
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = draft.text.length > 60 ? draft.text.slice(0, 57) + "…" : draft.text;
        button.onclick = () => {
          // The other tab may still be open. Copy only on request and leave its draft intact.
          if (!restore(draft)) return;
          if (writeDraft(key, draft) && draft.revision) {
            try { localStorage.setItem(copiedKey(savedKey), draft.revision); }
            catch { temporary = true; }
          }
          picker.remove();
        };
        picker.append(button);
      }
    } catch { temporary = true; }
    return picker.childElementCount > 1 ? picker : null;
  }
  window.addEventListener("pagehide", event => {
    if (event.persisted) return;
    for (const key of ownedDrafts) {
      try {
        const value = localStorage.getItem(openKey(key));
        if (value) localStorage.setItem(closedKey(key), value);
        localStorage.removeItem(openKey(key));
      } catch { temporary = true; }
    }
  });
