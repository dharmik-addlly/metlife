// Only associate an adjacent, otherwise unnamed field with its visible label.
(() => {
  let seq = 0;
  const bind = label => {
    const field = label.nextElementSibling;
    if (label.hasAttribute("for") || label.control || !label.textContent.trim() ||
        !field?.matches("input,textarea,select") || field.labels?.length ||
        field.matches("[aria-label],[aria-labelledby]") ||
        ["hidden","button","submit","image","reset"].includes(field.type)) return;
    if (field.id && document.getElementById(field.id) !== field) return;
    if (!field.id) {
      let id;
      do { id = "aiae-field-" + ++seq; } while (document.getElementById(id));
      field.id = id;
    }
    label.htmlFor = field.id;
  };
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("label:not([for])").forEach(bind);
    new MutationObserver(records => {
      for (const record of records) for (const node of record.addedNodes) {
        if (node.nodeType !== 1 || !node.isConnected) continue;
        if (node.matches("label")) bind(node);
        if (node.previousElementSibling?.matches("label")) bind(node.previousElementSibling);
        node.querySelectorAll("label:not([for])").forEach(bind);
      }
    }).observe(document.body, {childList:true, subtree:true});
  }, {once:true});
})();
