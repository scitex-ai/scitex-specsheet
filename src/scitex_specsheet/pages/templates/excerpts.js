(() => {
  let active;
  let pinned = false;

  function close() {
    if (!active) return;
    active.nextElementSibling.hidePopover();
    active.setAttribute("aria-expanded", "false");
    active = undefined;
    pinned = false;
  }

  function place() {
    if (!active) return;
    const panel = active.nextElementSibling;
    const anchor = active.parentElement.getBoundingClientRect();
    const {clientWidth: width, clientHeight: height} = document.documentElement;
    if (!anchor.width || anchor.bottom < 0 || anchor.top > height) {
      close();
      return;
    }
    const left = Math.max(0, Math.min(anchor.left, width - panel.offsetWidth));
    const above = anchor.top - panel.offsetHeight;
    const top = anchor.bottom + panel.offsetHeight <= height || above < 0
      ? Math.min(anchor.bottom, height - panel.offsetHeight)
      : above;
    panel.style.left = left + "px";
    panel.style.top = Math.max(0, top) + "px";
  }

  function open(control) {
    if (active !== control) {
      close();
      active = control;
      control.nextElementSibling.showPopover();
      control.setAttribute("aria-expanded", "true");
    }
    place();
  }

  for (const control of document.querySelectorAll(".excerptToggle")) {
    const panel = control.nextElementSibling;
    const part = control.parentElement;
    panel.setAttribute("popover", "manual");
    panel.hidden = false;
    panel.querySelector("img").addEventListener("load", () => {
      if (active === control) place();
    });
    part.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse" && !pinned) open(control);
    });
    part.addEventListener("pointerleave", () => {
      if (active === control && !pinned && document.activeElement !== control) close();
    });
    control.addEventListener("focus", () => open(control));
    control.addEventListener("blur", () => {
      if (active === control) close();
    });
    control.addEventListener("click", () => {
      if (active === control && pinned) close();
      else {
        open(control);
        pinned = active === control;
      }
    });
  }
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") close();
  });
  document.addEventListener("pointerdown", event => {
    if (active && !active.parentElement.contains(event.target)) close();
  });
  window.addEventListener("resize", place);
  window.addEventListener("scroll", place, {capture: true, passive: true});
})();
