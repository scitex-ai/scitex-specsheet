// Remember the semantic keys so a column stays closed across a reorder.
const columnKeys = [...kinds.map(kind => kind === "work" ? "implementation" : kind), "video"];
const foldKey = "specsheet-folds:" + location.pathname;
let foldsReady = false;

function restoreFolds() {
  try {
    const saved = JSON.parse(localStorage.getItem(foldKey));
    if (saved && typeof saved === "object") {
      folded.clear();
      columnKeys.forEach((key, i) => {
        if (saved[key] === "left" || saved[key] === "right") folded.set(i, saved[key]);
      });
    }
  } catch {
    // Storage can be disabled for offline pages.
  }
  foldsReady = true;
}

function rememberFolds() {
  if (!foldsReady) return;
  try {
    localStorage.setItem(foldKey, JSON.stringify(
      Object.fromEntries([...folded].map(([i, side]) => [columnKeys[i], side]))
    ));
  } catch {
    // The current screen keeps its state even without browser storage.
  }
}

function focusFold(i, closed) {
  if (i === VIDEO) {
    const control = closed ? byId("right").querySelector("button") : document.querySelector(".videoHead [data-fold]");
    control?.focus();
    return;
  }
  const cell = document.querySelector(".columns").children[i];
  cell.querySelector(closed ? ".reopen" : "[data-fold]")?.focus();
}
