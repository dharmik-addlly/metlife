// A connected preview has one state factory and one guarded route for clicks,
// form completions and host navigation. Business actions stay in the app.
window.previewRuntime = ({create, canVisit, render, intake}) => {
  const screens = new Map();
  let entry;
  for (const element of document.querySelectorAll("[data-screen-id]")) {
    const id = element.dataset.screenId;
    if (!id || screens.has(id) || (!element.hidden && entry)) {
      throw new Error("Use unique screens and exactly one visible entry.");
    }
    screens.set(id, element);
    if (!element.hidden) entry = id;
  }
  if (!entry) throw new Error("The preview needs an entry screen.");
  let state;
  let active;
  const allowed = id => screens.has(id) && canVisit(state, id) === true;
  const show = (id, focus) => {
    active = id;
    for (const [key, element] of screens) element.hidden = key !== active;
    for (const link of document.querySelectorAll("nav[data-primary-nav] [data-screen-target]")) {
      link.setAttribute("aria-current", link.dataset.screenTarget === active ? "page" : "false");
    }
    // Let a returning screen restore its saved position during render.
    if (focus && active) window.scrollTo(0, 0);
    render(state, active);
    if (focus && active) {
      const heading = screens.get(active).querySelector("h1, h2, [role=heading]");
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({preventScroll: true});
      }
    }
  };
  const refresh = () => {
    // A session or permission change can invalidate the currently visible route.
    const next = allowed(active) ? active : allowed(entry) ? entry : null;
    show(next, next !== active);
  };
  const navigate = id => {
    if (!allowed(id)) {
      if (!allowed(active)) refresh();
      return false;
    }
    show(id, true);
    return true;
  };
  const reset = mode => {
    // A demo reset gets fresh identity history. Navigation and updates keep it.
    state = intake ? create(mode, window.previewIntake(intake)) : create(mode);
    show(allowed(entry) ? entry : null, active !== undefined);
  };
  reset();
  window.prototypePreview = {navigate};
  return {get state() { return state; }, navigate, refresh, reset};
};
