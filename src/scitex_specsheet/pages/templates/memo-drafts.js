  const writer = crypto.getRandomValues(new Uint32Array(4)).join("-");
  // Each open page has its own keys. A closed page offers its drafts to the next one.
  const draftKey = (draftScope, field) => "specsheet-note-draft/" + JSON.stringify([draftScope, field]);
  const filmDraft = draftKey(scope, "film");
  const ownedDrafts = new Set();
  const openKey = key => key + "/open/" + writer;
  const closedKey = key => key + "/closed/" + writer;
  const ownedKey = /\/(?:open|closed)\/([^/]+)$/;
  const copiedKey = key => ownedKey.test(key)
    ? key.replace(ownedKey, "/copied/$1") : key + "/copied/legacy";
  let revision = 0;
  function unreadDraft(key) {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const draft = JSON.parse(raw);
    const version = draft.revision ?? raw;  // Older drafts have only their saved contents.
    return localStorage.getItem(copiedKey(key)) === version ? null : {draft, version};
  }
  function readDraft(key) {
    try {
      const own = localStorage.getItem(openKey(key));
      if (own) return JSON.parse(own);
      const closed = Object.keys(localStorage).filter(k => k.startsWith(key + "/closed/"));
      for (const previous of [key, ...closed]) {
        const saved = unreadDraft(previous);
        if (!saved) continue;
        const {draft} = saved;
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
        const saved = unreadDraft(savedKey);
        if (!saved?.draft.text) continue;
        const {draft, version} = saved;
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = draft.text.length > 60 ? draft.text.slice(0, 57) + "…" : draft.text;
        button.onclick = () => {
          try {
            // Another tab may have changed or recovered the draft since the button appeared.
            if (unreadDraft(savedKey)?.version !== version) {
              button.remove();
              if (picker.childElementCount === 1) picker.remove();
              return;
            }
            if (!restore(draft)) return;
            if (writeDraft(key, draft)) localStorage.setItem(copiedKey(savedKey), version);
            picker.remove();
          } catch { temporary = true; }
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
