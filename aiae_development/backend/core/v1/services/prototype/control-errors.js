window.previewErrors = (form, messages) => {
  let first;
  for (const input of form.elements) {
    if (!input.name || !input.matches("input:not([type=hidden]),textarea,select")) continue;
    const message = Object.hasOwn(messages, input.name) && messages[input.name];
    const id = input.id + "-error";
    const hint = document.getElementById(id);
    const refs = new Set((input.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
    if (hint && input.id) {
      hint.textContent = message || "";
      hint.hidden = !message;
      if (message) refs.add(id);
      else refs.delete(id);
      if (refs.size) input.setAttribute("aria-describedby", [...refs].join(" "));
      else input.removeAttribute("aria-describedby");
    }
    if (message) {
      input.setAttribute("aria-invalid", "true");
      first ??= input;
    } else input.removeAttribute("aria-invalid");
  }
  first?.focus();
  return !first;
};
