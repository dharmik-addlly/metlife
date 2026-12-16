const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(port),
    '--width', String(width), '--wait', '650', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 12 * 1024 * 1024, timeout: 60000
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.equal(report.eval?.evalError, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('projects lead the page while search, stages, layouts and optional guidance work', () => {
  const [result] = browser(`(async () => {
    const wait = () => new Promise(resolve => setTimeout(resolve, 100));
    const $ = selector => document.querySelector(selector);
    const A = AIAE;
    A.store.get().systems['jp-newsletter'] = A.model.build(A.registry.systemSeeds['jp-newsletter'], 'setup.created', {seed:true});
    A.store.get().systems['jp-newsletter'].updatedAt = Date.now();
    const progress = A.lifecycle.progress;
    A.lifecycle.progress = sys => {
      const status = progress(sys);
      return {...status, currentStage: sys.id === 'jp-newsletter' ? 'plan' : sys.id === 'jp-seminar' ? 'data' : status.currentStage};
    };
    A.rerender();
    const visible = () => [...document.querySelectorAll('.p-systems-cell')].filter(el => getComputedStyle(el).display !== 'none');
    const open = key => {
      $('[data-pfilter="'+key+'"]').click();
      return $('.p-systems-filter-popover');
    };
    const search = (popup, value) => {
      const input = popup.querySelector('input[type=search]');
      input.value = value;
      input.dispatchEvent(new Event('input', {bubbles:true}));
    };
    const select = (key,value) => open(key).querySelector('[data-filter-value="'+value+'"]').click();
    const saved = JSON.stringify(AIAE.store.get().systems);
    const count = document.querySelectorAll('.p-systems-card').length;
    const initial = {heading: $('h1').textContent, count,
      firstCardTop: $('.p-systems-card').getBoundingClientRect().top,
      guidesClosed: [...document.querySelectorAll('.p-systems-guide')].every(el => !el.open),
      create: $('.p-systems-head a').getAttribute('href')};
    $('.p-systems-guide > summary').click();
    const journeyWorks = $('.p-systems-guide').open && $('.p-systems-jstep').getBoundingClientRect().height > 0;
    $('.p-systems-guide > summary').click();
    const guidanceWorks = journeyWorks && document.querySelectorAll('.p-systems-guide').length === 1 &&
      !document.querySelector('[data-tour="prepare-checklist"]');
    const keys = [...document.querySelectorAll('[data-pfilter]')].map(button=>button.dataset.pfilter);
    const filterOrder = keys.join(',') === 'project,stage,journey,owner';
    const allSearchable = keys.every(key => {
      const popup = open(key);
      const input = popup.querySelector('input[type=search]');
      const option = popup.querySelector('[data-filter-value]:not([data-filter-value=""])');
      if (!input || !option) return false;
      search(popup,option.firstElementChild.firstChild.textContent.trim());
      const matches = !option.hidden && popup.querySelector('[data-filter-value=""]').hidden;
      search(popup,'no-matching-option');
      const empty = !popup.querySelector('.p-systems-filter-empty').hidden && !popup.querySelector('[data-filter-value]:not([hidden])');
      A.ui.closePopover();
      return matches && empty;
    });
    const stages = [...open('stage').querySelectorAll('[data-filter-value]')].map(option=>option.dataset.filterValue);
    const lifecycleOrder = stages[0] === '' && stages.indexOf('data') > 0 && stages.indexOf('data') < stages.indexOf('plan') &&
      stages.slice(1).join(',') === A.stages.map(stage=>stage.key).filter(key=>stages.includes(key)).join(',');
    A.ui.closePopover();
    select('project','jp-newsletter');
    const projectWorks = visible().length === 1 && visible()[0].dataset.pfProject === 'jp-newsletter';
    select('stage','data');
    const searchEmpty = visible().length === 0 && !$('.p-systems-noresults').hidden;
    $('[data-action="p-systems-clear"]').click();
    const cleared = visible().length === count;
    select('stage','data');
    const stageWorks = visible().length > 0 && visible().every(el => el.dataset.pfStage === 'data');
    $('[data-action="p-systems-clear"]').click();
    $('[data-action="p-systems-layout"][data-value="table"]').click();
    await wait();
    const tableWorks = !!$('.p-systems-table') && visible().length === count;
    select('project','jp-newsletter');
    select('stage','data');
    const tableEmpty = visible().length === 0 && getComputedStyle($('.p-systems-table')).display === 'none';
    $('[data-action="p-systems-clear"]').click();
    const tableRestored = visible().length === count && getComputedStyle($('.p-systems-table')).display !== 'none';
    $('[data-action="p-systems-layout"][data-value="grid"]').click();
    await wait();
    return {initial, guidanceWorks, filterOrder, allSearchable, lifecycleOrder, projectWorks, searchEmpty, cleared, stageWorks, tableWorks, tableEmpty, tableRestored,
      cardsRestored: document.querySelectorAll('.p-systems-card').length === count,
      unchanged: JSON.stringify(AIAE.store.get().systems) === saved};
  })()`, ['systems.html?u=1&coach=0'], 9583);
  assert.equal(result.initial.heading, 'Your projects');
  assert.ok(result.initial.count >= 2);
  assert.ok(result.initial.firstCardTop < 600);
  assert.equal(result.initial.guidesClosed, true);
  assert.match(result.initial.create, /new-system\.html\?step=prepare/);
  for (const key of ['guidanceWorks', 'filterOrder', 'allSearchable', 'lifecycleOrder', 'projectWorks', 'searchEmpty', 'cleared', 'stageWorks', 'tableWorks', 'tableEmpty', 'tableRestored', 'cardsRestored', 'unchanged']) {
    assert.equal(result[key], true, key);
  }
});

test('empty workspaces, returning users and tour guidance retain useful actions', () => {
  const results = browser(`(() => ({
    heading: document.querySelector('h1')?.textContent,
    empty: !!document.querySelector('.p-systems-empty'),
    create: document.querySelector('.p-systems-head a')?.getAttribute('href'),
    continue: !!document.querySelector('[data-tour="continue-row"]'),
    guides: [...document.querySelectorAll('.p-systems-guide')].map(el => el.open),
    target: AIAE.tour.activeTarget()
  }))()`, ['systems.html?sim=empty&coach=0',
    'systems.html?sim=empty&ws=ws-in-digital-marketing&coach=0',
    'systems.html?returning=1&ws=ws-jp-digital-sales&coach=0',
    'systems.html?tour=2&tourId=T03I&demo=1&coach=0'], 9584);
  for (const result of results.slice(0, 2)) {
    assert.equal(result.heading, 'Your projects');
    assert.equal(result.empty, true);
    assert.match(result.create, /new-system\.html/);
    assert.deepEqual(result.guides, [false]);
  }
  assert.equal(results[2].continue, true);
  for (const result of results.slice(3)) {
    assert.deepEqual(result.guides, [true]);
    assert.equal(result.target.found, true);
  }
});

for (const width of [1365, 390]) test(`project cards show the waiting badge beside the truncated name (${width}px)`, () => {
  const [result] = browser(`(() => {
    const system = AIAE.store.sys('jp-seminar');
    const card = () => document.querySelector('[data-pf-project="jp-seminar"] .p-systems-card');
    const phases = () => Array.from(card().querySelectorAll('.p-systems-card__phase'), phase => ({
      label: phase.lastElementChild.textContent,
      tone: phase.querySelector('.c-ring').dataset.tone,
      progress: phase.querySelector('.c-ring__value').textContent
    }));
    const status = () => card().querySelector('.p-systems-card__state').textContent;
    const initial = phases();
    const waitingForInput = status();
    const oldBar = !!card().querySelector('.p-systems-card__prog');
    system.gates.data.status = 'awaiting';
    system.gates.data.signoffs = {businessOwner: {by:'u-aiko'}};
    AIAE.rerender();
    const waitingForApproval = status();
    const fullName = 'Lead intake, qualification, follow-up, advisor handoff and outcome reporting for every customer journey';
    system.name = fullName;
    AIAE.rerender();
    const header = card().querySelector('.p-systems-card__top');
    const name = header.querySelector('.p-systems-card__name');
    const badge = header.querySelector('.p-systems-card__state');
    const nameBox = name.getBoundingClientRect(), badgeBox = badge.getBoundingClientRect();
    const inline = Math.abs((nameBox.top+nameBox.bottom)-(badgeBox.top+badgeBox.bottom))<2 &&
      nameBox.right<=badgeBox.left && badge.scrollWidth<=badge.clientWidth+1;
    const nameStyle = getComputedStyle(name);
    const truncated = nameStyle.whiteSpace==='nowrap' && nameStyle.textOverflow==='ellipsis' &&
      name.scrollWidth>name.clientWidth && name.querySelector('a').title===fullName;
    const substageRemoved = !card().querySelector('.p-systems-card__stage');
    system.jobs['data.mapping'] = {status:'failed'};
    AIAE.rerender();
    const failure = {tone: phases()[1].tone, message: status()};
    return {initial, waitingForInput, waitingForApproval, inline, truncated, substageRemoved, oldBar, failure,
      fits: document.documentElement.scrollWidth <= document.documentElement.clientWidth};
  })()`, ['systems.html?u=1&coach=0'], width===390?9589:9590, width);
  assert.deepEqual(result.initial.map(phase => phase.label), ['Requirements', 'Design', 'Validation', 'Build & Handover']);
  assert.deepEqual(result.initial.map(phase => phase.tone), ['success', 'warning', 'neutral', 'neutral']);
  assert.equal(result.initial[0].progress, '100%');
  assert.equal(result.initial[3].progress, '0%');
  assert.equal(result.waitingForInput, 'Waiting for Kenji Sato');
  assert.equal(result.waitingForApproval, 'Waiting for Kenji Sato');
  assert.equal(result.inline, true);
  assert.equal(result.truncated, true);
  assert.equal(result.substageRemoved, true);
  assert.deepEqual(result.failure, {tone:'danger', message:'Stage failed'});
  assert.equal(result.oldBar, false);
  assert.equal(result.fits, true);
});


for (const width of [1365, 390]) test(`project setup follows acknowledgement of the preparation screen (${width}px)`, () => {
  const rows = browser(`(async () => {
    const A = AIAE;
    const ctx = A.ctx();
    if (ctx.pageKey === 'systems') {
      A.store.commit('Select regional demo account', state => { state.session.userId = 'p-admin'; });
      A.rerender();
      document.querySelector('[data-action="shell-new-project-market"]').click();
      return [...document.querySelectorAll('[role="menuitem"][href*="new-system.html"]')].map(link => {
        const url = new URL(link.href);
        return [url.searchParams.get('step'), url.searchParams.get('ws')];
      });
    }

    const section = document.querySelector('.p-new-system--prepare');
    const name = () => document.querySelector('[name="name"]');
    if (ctx.params.resume) {
      return { view: ctx.view, name: name()?.value, workspace: ctx.ws.id };
    }

    const systemsBefore = JSON.stringify(ctx.state.systems);
    const ignoredDraft = !ctx.session.wizard || ctx.session.wizard.workspaceId !== ctx.ws.id;
    const dataListed = [...section.querySelectorAll('.p-new-system-prep-list')].map(list => list.children.length);
    const startHidden = !name() && !document.querySelector('.c-stepper-wrap');
    const button = section.querySelector('[data-action="wz-acknowledge"]');
    const fits = document.documentElement.scrollWidth <= innerWidth &&
      button.getBoundingClientRect().right <= innerWidth;
    window.scrollTo({ top: document.scrollingElement.scrollHeight, behavior: 'instant' });
    await new Promise(requestAnimationFrame);
    const footer = button.closest('.p-new-system-foot').getBoundingClientRect();
    const lastCard = section.querySelector('#wz-preparation-docs-h').closest('section').getBoundingClientRect();
    const endsAtFooter = window.scrollY > 0 && Math.abs(footer.bottom - innerHeight) <= 1 &&
      lastCard.bottom <= footer.top;
    const tour = document.querySelector('.s-tour__pill').getBoundingClientRect();
    const tourClearsFooter = !tour.width || tour.bottom <= footer.top;
    button.click();
    const after = A.ctx();
    A.runAction('wz-name', { value: 'Preparation walkthrough', dataset: {} });
    return {
      previous: ctx.view, now: after.view, nameVisible: !!name(), dataListed, ignoredDraft, startHidden, fits, endsAtFooter, tourClearsFooter,
      workspace: after.ws.id, draftWorkspace: after.session.wizard.workspaceId,
      acknowledged: after.session.wizard.preparationAcknowledged,
      unchanged: systemsBefore === JSON.stringify(after.state.systems),
      route: new URL(location.href).searchParams.get('step')
    };
  })()`, [
    'systems.html?u=1&coach=0',
    'new-system.html?step=prepare&ws=ws-in-digital-marketing&coach=0',
    'new-system.html?step=start&ws=ws-in-digital-marketing&coach=0&resume=1',
    'new-system.html?step=people&ws=ws-jp-digital-sales&coach=0',
  ], width === 390 ? 9598 : 9597, width);
  assert.deepEqual(rows[0].sort(), [['prepare', 'ws-in-digital-marketing'], ['prepare', 'ws-jp-digital-sales']]);
  for (const [index, workspace] of [[1, 'ws-in-digital-marketing'], [3, 'ws-jp-digital-sales']]) {
    assert.deepEqual(rows[index], {
      previous: 'prepare', now: 'start', nameVisible: true, dataListed: [4, 3, 4, 4],
      ignoredDraft: true, startHidden: true, fits: true, endsAtFooter: true, tourClearsFooter: true,
      workspace, draftWorkspace: workspace,
      acknowledged: true, unchanged: true, route: 'start'
    });
  }
  assert.deepEqual(rows[2], { view: 'start', name: 'Preparation walkthrough', workspace: 'ws-in-digital-marketing' });
});
