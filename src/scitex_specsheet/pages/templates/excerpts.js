(() => {
  let active;
  let pinned = false;
  const mobile = matchMedia("(max-width:480px)");

  function close() {
    if (!active) return;
    active.nextElementSibling.hidePopover();
    document.documentElement.classList.remove("cutoutModal");
    active.setAttribute("aria-expanded", "false");
    active = undefined;
    pinned = false;
  }

  function place() {
    if (!active) return;
    const panel = active.nextElementSibling;
    document.documentElement.classList.toggle("cutoutModal", mobile.matches);
    if (mobile.matches) return;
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
      const panel = control.nextElementSibling;
      panel.showPopover();
      if (mobile.matches) {
        const scroll = panel.querySelector(".cutoutScroll");
        scroll.scrollLeft = 0;
        scroll.scrollTop = 0;
        scroll.focus({preventScroll: true});
      }
      control.setAttribute("aria-expanded", "true");
    }
    place();
  }

  for (const control of document.querySelectorAll(".excerptToggle")) {
    const panel = control.nextElementSibling;
    const part = control.parentElement;
    panel.setAttribute("popover", "manual");
    panel.hidden = false;
    const image = panel.querySelector("img");
    const scroll = document.createElement("span");
    scroll.className = "cutoutScroll";
    scroll.tabIndex = 0;
    image.before(scroll);
    scroll.append(image);
    const dismiss = document.createElement("button");
    dismiss.className = "cutoutClose";
    dismiss.type = "button";
    dismiss.textContent = "×";
    dismiss.setAttribute("aria-label", document.documentElement.lang === "ja" ? "閉じる" : "Close");
    dismiss.addEventListener("click", close);
    panel.prepend(dismiss);
    scroll.addEventListener("keydown", event => {
      if (!mobile.matches || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      scroll.scrollLeft += event.key === "ArrowLeft" ? -80 : 80;
    });
    panel.querySelector("img").addEventListener("load", () => {
      if (active === control) place();
    });
    part.addEventListener("pointerenter", event => {
      if (!mobile.matches && event.pointerType === "mouse" && !pinned) open(control);
    });
    part.addEventListener("pointerleave", () => {
      if (active === control && !pinned && document.activeElement !== control) close();
    });
    control.addEventListener("focus", () => { if (!mobile.matches) open(control); });
    control.addEventListener("blur", () => {
      if (!mobile.matches && active === control) close();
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
