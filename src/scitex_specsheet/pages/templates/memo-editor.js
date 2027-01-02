"use strict";

function saveOnEditorExit(editor, save, controls = editor) {
  let deferToClick = false;
  function pointer(event) {
    const target = event.target;
    if (event.button !== 0 || editor.contains(target)) return;
    const link = target.closest("a[href], button[formaction], input[formaction]");
    deferToClick = controls.contains(target) || (!!link && !link.getAttribute("href")?.startsWith("#"));
    if (deferToClick) {
      setTimeout(() => { deferToClick = false; }, 0);
      return;
    }
    save();
  }
  editor.addEventListener("focusin", () => document.addEventListener("pointerdown", pointer));
  editor.addEventListener("focusout", event => {
    if (editor.contains(event.relatedTarget)) return;
    document.removeEventListener("pointerdown", pointer);
    // Switching windows and closing the page leave the draft where it was.
    if (!deferToClick && event.relatedTarget) save();
  });
}

function setupMemoEditor({refresh, clear, record, saveDraft, askWho}) {
  const panel = video.parentElement;
  const notebook = byId("notebook"), entry = byId("entry");
  const memoButton = byId("memo"), saveButton = byId("record");
  const info = byId("storageInfo");
  const fullscreenNote = () => panel.classList.contains("noting");
  let leavingByEscape = false;

  function unlockEscape() {
    try { navigator.keyboard?.unlock?.(); } catch {}
  }

  function lockEscape() {
    // Browsers may keep Escape for themselves, even when Keyboard Lock is available.
    try {
      navigator.keyboard?.lock?.(["Escape"])?.then(() => {
        if (!fullscreenNote()) unlockEscape();
      }).catch(() => {});
    } catch {}
  }

  function closeFullscreenNote() {
    video.focus({preventScroll:true});
    panel.classList.remove("noting");
    unlockEscape();
  }
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement !== panel && fullscreenNote()) closeFullscreenNote();
  });

  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || e.isComposing || e.keyCode === 229 ||
        e.defaultPrevented || !fullscreenNote()) return;
    e.preventDefault();
    closeFullscreenNote();
  });

  function showEntry() {
    entry.focus({preventScroll:true});
    if (fullscreenNote()) return;
    const box = entry.getBoundingClientRect();
    const top = Math.max(0, panel.querySelector(".videoHead").getBoundingClientRect().bottom);
    const bottom = Math.min(innerHeight, panel.getBoundingClientRect().top + panel.clientHeight);
    if (box.top < top) panel.scrollTop -= Math.ceil(top - box.top);
    else if (box.bottom > bottom) panel.scrollTop += Math.ceil(box.bottom - bottom);
  }

  notebook.addEventListener("focusin", () => memoButton.setAttribute("aria-pressed", "true"));
  notebook.addEventListener("focusout", e => {
    if (!notebook.contains(e.relatedTarget)) memoButton.setAttribute("aria-pressed", "false");
  });
  memoButton.onclick = () => {
    video.pause();
    if (folded.delete(VIDEO)) layout();
    refresh();
    memoButton.setAttribute("aria-pressed", "true");
    if (document.fullscreenElement === panel && !fullscreenNote()) {
      panel.classList.add("noting");
      lockEscape();
      info.textContent = "";
    }
    showEntry();
  };
  byId("cancelEdit").onclick = clear;
  entry.oninput = () => {
    saveDraft();
    for (const b of byId("historyList").querySelectorAll("section button:nth-child(2)"))
      b.disabled = !!entry.value;
  };

  function save(separate) {
    if (!record(separate)) return;
    // After a save, Space belongs to the video again.
    if (fullscreenNote()) video.focus({preventScroll:true});
    else document.activeElement?.blur();
  }
  // A regular note may already have been saved when the box lost focus.
  saveButton.onclick = () => { save(false); if (!entry.value) saveButton.blur(); };
  saveOnEditorExit(entry, () => {
    if (!leavingByEscape && !fullscreenNote()) save(false);
  }, notebook);
  window.addEventListener("pagehide", () => {
    if (fullscreenNote()) unlockEscape();
  });
  byId("saveSeparate").onclick = () => save(true);
  entry.onkeydown = e => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Escape") {
      e.preventDefault();
      if (fullscreenNote()) closeFullscreenNote();
      else {
        leavingByEscape = true;
        try { video.focus({preventScroll:true}); }
        finally { leavingByEscape = false; }
      }
    } else if (fullscreenNote() && e.ctrlKey && !e.altKey && !e.metaKey &&
               !e.shiftKey && e.key.toLowerCase() === "m") {
      // The viewer capture handler leaves textarea keys to the editor.
      e.preventDefault();
      closeFullscreenNote();
    } else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      saveButton.click();
    }
  };
  return {
    save,
    requestParty() {
      if (fullscreenNote()) info.textContent = "全画面を閉じて会社を選ぶと保存できます。入力した文は残ります。";
      else askWho();
    },
  };
}
