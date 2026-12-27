window.previewDecision = async (dialog) => {
  if (dialog.open || dialog.dataset.pendingDecision) return false;
  const previous = document.activeElement;
  // The sandbox blocks form navigation. Resolve native dialog forms locally.
  const submit = event => {
    if (event.defaultPrevented || event.target.method !== "dialog") return;
    event.preventDefault();
    dialog.close(event.submitter?.value ?? "");
  };
  dialog.dataset.pendingDecision = "true";
  try {
    dialog.returnValue = "";
    dialog.addEventListener("submit", submit);
    dialog.showModal();
    dialog.querySelector('button[value="cancel"]')?.focus();
    await new Promise(resolve => dialog.addEventListener("close", resolve, {once: true}));
    return dialog.returnValue === "accept";
  } finally {
    dialog.removeEventListener("submit", submit);
    delete dialog.dataset.pendingDecision;
    if (previous?.isConnected) previous.focus();
  }
};
