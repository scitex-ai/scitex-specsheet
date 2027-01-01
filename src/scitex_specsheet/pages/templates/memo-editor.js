"use strict";

function setupMemoEditor({refresh, clear, record, askWho}) {
  const panel = video.parentElement;
  const notebook = byId("notebook"), entry = byId("entry");
  const memoButton = byId("memo"), saveButton = byId("record");
  const info = byId("storageInfo");
  const fullscreenNote = () => panel.classList.contains("noting");
  let leavingByEscape = false;

  function closeFullscreenNote() {
    video.focus({preventScroll:true});
    panel.classList.remove("noting");
  }
  document.addEventListener("fullscreenchange", () => {
    if (document.fullscreenElement !== panel && fullscreenNote()) closeFullscreenNote();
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
    if (document.fullscreenElement === panel) {
      panel.classList.add("noting");
      info.textContent = "";
    }
    showEntry();
  };
  byId("cancelEdit").onclick = clear;
  entry.oninput = () => {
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
  entry.onblur = () => {
    if (!leavingByEscape && !fullscreenNote() && document.activeElement !== entry) save(false);
  };
  // Escape leaves text in the box without the focus; keep it when the page closes.
  window.addEventListener("pagehide", () => { if (entry.value) save(false); });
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
