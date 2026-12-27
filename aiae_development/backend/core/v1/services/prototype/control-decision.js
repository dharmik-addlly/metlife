window.previewDecision = async (dialog) => {
  if (dialog.open || dialog.dataset.pendingDecision) return false;
  const previous = document.activeElement;
  dialog.dataset.pendingDecision = "true";
  try {
    dialog.returnValue = "";
    dialog.showModal();
    dialog.querySelector('button[value="cancel"]')?.focus();
    await new Promise(resolve => dialog.addEventListener("close", resolve, {once: true}));
    return dialog.returnValue === "accept";
  } finally {
    delete dialog.dataset.pendingDecision;
    if (previous?.isConnected) previous.focus();
  }
};
