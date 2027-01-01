(() => {
  const rows = [...document.querySelectorAll("article[data-matching-list]")];
  let frame = 0;
  function align() {
    frame = 0;
    for (const row of rows) {
      const lists = [...row.querySelectorAll(".proposalPoints, .own > .points, .checks")];
      for (const list of lists) {
        for (const item of list.children) item.style.minHeight = "";
      }
      const size = Number(row.dataset.matchingList);
      const open = lists.filter(list => !list.closest(".folded") && list.children.length >= size);
      for (let i = 0; i < size; i++) {
        const items = open.map(list => list.children[i]);
        const height = Math.max(0, ...items.map(item => item.getBoundingClientRect().height));
        for (const item of items) item.style.minHeight = height + "px";
      }
    }
  }
  const schedule = () => {
    if (!frame) frame = requestAnimationFrame(align);
  };
  const resize = new ResizeObserver(schedule);
  const changes = new MutationObserver(schedule);
  for (const row of rows) {
    resize.observe(row);
    for (const cell of row.querySelectorAll(":scope > div")) resize.observe(cell);
    changes.observe(row, {subtree: true, childList: true});
  }
  document.fonts.ready.then(schedule);
  schedule();
})();
