(() => {
  for (const control of document.querySelectorAll(".excerptToggle")) {
    const panel = control.nextElementSibling;
    const part = control.parentElement;
    let pinned = false;
    const show = visible => {
      panel.hidden = !visible;
      control.setAttribute("aria-expanded", String(visible));
    };
    part.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse") show(true);
    });
    part.addEventListener("pointerleave", () => {
      if (!pinned && document.activeElement !== control) show(false);
    });
    control.addEventListener("focus", () => show(true));
    control.addEventListener("blur", () => {
      pinned = false;
      show(false);
    });
    control.addEventListener("click", () => {
      pinned = !pinned;
      show(pinned);
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !panel.hidden) {
        pinned = false;
        show(false);
      }
    });
  }
})();
