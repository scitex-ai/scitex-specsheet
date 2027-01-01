  const writer = crypto.getRandomValues(new Uint32Array(4)).join("-");
  // Each open page has its own keys. A closed page offers its drafts to the next one.
  const draftKey = (draftScope, field) => "specsheet-note-draft/" + JSON.stringify([draftScope, field]);
  const filmDraft = draftKey(scope, "film");
  const ownedDrafts = new Set();
  const openKey = key => key + "/open/" + writer;
  const closedKey = key => key + "/closed/" + writer;
  function readDraft(key) {
    try {
      const own = localStorage.getItem(openKey(key));
      if (own) return JSON.parse(own);
      const closed = Object.keys(localStorage).filter(k => k.startsWith(key + "/closed/"));
      const previous = [key, ...closed].find(k => localStorage.getItem(k));
      if (!previous) return null;
      const value = localStorage.getItem(previous);
      writeDraft(key, JSON.parse(value));
      if (localStorage.getItem(openKey(key)) === value) localStorage.removeItem(previous);
      return JSON.parse(value);
    } catch { return null; }
  }
  function writeDraft(key, draft) {
    try {
      if (draft) {
        localStorage.setItem(openKey(key), JSON.stringify(draft));
        ownedDrafts.add(key);
      } else {
        localStorage.removeItem(openKey(key));
        ownedDrafts.delete(key);
      }
    } catch { temporary = true; }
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
