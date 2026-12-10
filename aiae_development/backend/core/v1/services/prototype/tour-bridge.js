// Only the disposable preview frame executes a journey's sample actions.
(() => {
  const journeys = window.prototypeTour?.journeys || [];
  let currentStep;
  let problem = false;
  let replaying = false;
  function report() {
    if (replaying) return;
    const id = window.prototypePreview?.currentScreen?.() || document.querySelector('#screens')?.value;
    const screen = [...document.querySelectorAll('[data-screen-id]')].find(el => el.dataset.screenId === id);
    parent.postMessage({
      type: 'prototype-tour-screen',
      lang: document.documentElement.lang || 'en',
      screen: id,
      heading: screen?.querySelector('h1,h2')?.textContent,
      journeys: journeys.map(journey => ({title: journey.title, count: journey.steps.length})),
      title: currentStep?.title,
      hint: currentStep?.hint,
      problem
    }, '*');
  }
  window.addEventListener('message', async event => {
    if (event.source !== parent || event.data?.type !== 'tour-visit') return;
    const {track, index, locale, screen} = event.data;
    replaying = typeof track === 'number';
    if (locale && document.documentElement.lang !== locale) {
      [...document.querySelectorAll('[data-lang]')].find(el => el.dataset.lang === locale)?.click();
    }
    if (track === 'discover' || track === 'exit') { report(); return; }
    if (typeof track === 'number') {
      try {
        const steps = journeys[track].steps;
        currentStep = steps[index];
        for (const step of steps.slice(0, index + 1)) {
          await step.run?.();
          const target = document.querySelector(step.target);
          if (!target || !target.checkVisibility()) throw new Error('Step unavailable');
        }
        const target = document.querySelector(currentStep.target);
        target.style.outline = '2px solid #346ca2';
        target.style.outlineOffset = '2px';
        target.scrollIntoView({block: 'nearest'});
      } catch {
        problem = true;
      }
    } else if (window.prototypePreview) {
      window.prototypePreview.navigate(screen);
    } else {
      const picker = document.querySelector('#screens');
      if (picker) { picker.value = screen; picker.dispatchEvent(new Event('change')); }
    }
    replaying = false;
    report();
  });
  new MutationObserver(report).observe(document.documentElement, {attributes:true, attributeFilter:['lang']});
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !event.defaultPrevented && !document.querySelector('dialog[open]')) {
      parent.postMessage({type:'prototype-tour-exit'}, '*');
    }
  });
})();
