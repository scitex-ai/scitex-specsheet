"use strict";
{
  const chapter = document.getElementById("jump");
  const updateTooltip = () => {
    const label = chapter.selectedOptions[0]?.text ?? "";
    if (chapter.title !== label) chapter.title = label;
  };

  // The viewer updates the selected chapter and the seek label together.
  new MutationObserver(updateTooltip).observe(document.getElementById("seek"), {
    attributeFilter: ["aria-valuetext"],
  });
  chapter.addEventListener("change", updateTooltip);
  updateTooltip();
}
