// Keep the right edge visible while there are columns beyond it.
for (const scroller of document.querySelectorAll(".specTableScroll")) {
  const update = () => {
    const remaining = scroller.scrollWidth - scroller.clientWidth - scroller.scrollLeft;
    scroller.parentElement.toggleAttribute("data-more", remaining > 1);
  };
  const observer = new ResizeObserver(update);
  observer.observe(scroller);
  observer.observe(scroller.firstElementChild);
  scroller.addEventListener("scroll", update, {passive: true});
  update();
}
