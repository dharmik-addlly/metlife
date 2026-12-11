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
    A.rerender();
    const visible = () => [...document.querySelectorAll('.p-systems-cell')].filter(el => getComputedStyle(el).display !== 'none');
    const search = value => { const input = $('[data-pfilter="q"]'); input.value = value; input.dispatchEvent(new Event('input', {bubbles:true})); };
    const saved = JSON.stringify(AIAE.store.get().systems);
    const count = document.querySelectorAll('.p-systems-card').length;
    const initial = {heading: $('h1').textContent, count,
      firstCardTop: $('.p-systems-card').getBoundingClientRect().top,
      guidesClosed: [...document.querySelectorAll('.p-systems-guide')].every(el => !el.open),
      create: $('.p-systems-head a').getAttribute('href')};
    $('.p-systems-guide > summary').click();
    const journeyWorks = $('.p-systems-guide').open && $('.p-systems-jstep').getBoundingClientRect().height > 0;
    $('.p-systems-guide > summary').click();
    const prep = document.querySelectorAll('.p-systems-guide')[1];
    prep.querySelector('summary').click();
    const guidanceWorks = journeyWorks && prep.open && $('.p-systems-prep__list').getBoundingClientRect().height > 0;
    prep.querySelector('summary').click();
    search('no-matching-project');
    const searchEmpty = visible().length === 0 && !$('.p-systems-noresults').hidden;
    $('[data-action="p-systems-clear"]').click();
    const cleared = visible().length === count;
    const stage = $('[data-pfilter="stage"]');
    stage.value = stage.options[1].value;
    stage.dispatchEvent(new Event('change', {bubbles:true}));
    const stageWorks = visible().length > 0 && visible().every(el => el.dataset.pfStage === stage.value);
    $('[data-action="p-systems-clear"]').click();
    $('[data-action="p-systems-layout"][data-value="table"]').click();
    await wait();
    const tableWorks = !!$('.p-systems-table') && visible().length === count;
    search('no-matching-project');
    const tableEmpty = visible().length === 0 && getComputedStyle($('.p-systems-table')).display === 'none';
    $('[data-action="p-systems-clear"]').click();
    const tableRestored = visible().length === count && getComputedStyle($('.p-systems-table')).display !== 'none';
    $('[data-action="p-systems-layout"][data-value="grid"]').click();
    await wait();
    return {initial, guidanceWorks, searchEmpty, cleared, stageWorks, tableWorks, tableEmpty, tableRestored,
      cardsRestored: document.querySelectorAll('.p-systems-card').length === count,
      unchanged: JSON.stringify(AIAE.store.get().systems) === saved};
  })()`, ['systems.html?u=1&coach=0'], 9583);
  assert.equal(result.initial.heading, 'Your projects');
  assert.ok(result.initial.count >= 2);
  assert.ok(result.initial.firstCardTop < 600);
  assert.equal(result.initial.guidesClosed, true);
  assert.match(result.initial.create, /new-system\.html/);
  for (const key of ['guidanceWorks', 'searchEmpty', 'cleared', 'stageWorks', 'tableWorks', 'tableEmpty', 'tableRestored', 'cardsRestored', 'unchanged']) {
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
    assert.deepEqual(result.guides, [false, false]);
  }
  assert.equal(results[2].continue, true);
  for (const result of results.slice(3)) {
    assert.deepEqual(result.guides, [true, true]);
    assert.equal(result.target.found, true);
  }
});
