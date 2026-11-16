const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, page, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--wait', '500', '--eval', expression, page], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const report = JSON.parse(run.stdout)[0];
  assert.deepEqual(report.errors, []);
  assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
  return report.eval;
}

test('Build plan is a clean task list with description, detail and requirement tags only', () => {
  const result = browser(`(() => {
    const ctx = AIAE.ctx();
    const tasks = ctx.content('plan').tasks;
    const tiles = [...document.querySelectorAll('.p-plan-task')];
    return {
      taskCount: tasks.length,
      tiles: tiles.length,
      firstTile: tiles[0]?.textContent.replace(/\\s+/g, ' ').trim(),
      descriptions: document.querySelectorAll('.p-plan-task__description').length,
      details: document.querySelectorAll('.p-plan-task__detail').length,
      requirementGroups: document.querySelectorAll('.p-plan-task__requirements').length,
      requirementTags: document.querySelectorAll('.p-plan-task__requirements .c-req').length,
      oldRequirementTiles: document.querySelectorAll('.p-plan-reqtile').length,
      clutter: document.querySelectorAll('.p-plan-kpis,.p-plan-tags,.p-plan-segrow,.p-plan-rail,.p-plan-reqtile__meta').length,
      hasNeeds: /Needs from you/i.test(document.querySelector('main')?.textContent || ''),
      extraMetadata: /\\b(Phase \\d|Depends on|View test cases|AI agents|\\d+ h|\\d+ day)\\b/i.test(document.querySelector('main')?.textContent || '')
    };
  })()`, 'plan.html?sys=in-lead-nurturing&view=plan&at=plan.review&u=1', 9521);

  assert.equal(result.tiles, result.taskCount);
  assert.match(result.firstTile, /T-01/i);
  assert.equal(result.descriptions, result.taskCount);
  assert.equal(result.details, result.taskCount);
  assert.equal(result.requirementGroups, result.taskCount);
  assert.ok(result.requirementTags >= result.taskCount);
  assert.equal(result.oldRequirementTiles, 0);
  assert.equal(result.clutter, 0);
  assert.equal(result.hasNeeds, false);
  assert.equal(result.extraMetadata, false);
});

test('each requirement has multiple scenarios and all seven case types', () => {
  const result = browser(`(async () => {
    const ctx = AIAE.ctx();
    const reqs = AIAE.requirementsModel.caseRequirements(ctx.sys);
    const tiles = [...document.querySelectorAll('.p-reqcases-tile')];
    tiles[0]?.click();
    await new Promise(resolve => setTimeout(resolve, 80));
    const sheet = document.querySelector('dialog.c-sheet[open]');
    return {
      requirements: reqs.length,
      tiles: tiles.length,
      clutter: document.querySelectorAll('.p-reqcases-summary,.p-reqcases-cov,.p-reqcases-filters,.p-reqcases-rail').length,
      sheetTitle: sheet?.querySelector('.c-overlay__title')?.textContent.trim(),
      scenarios: sheet?.querySelectorAll('.p-reqcases-scenario').length,
      scenarioIds: [...(sheet?.querySelectorAll('.p-reqcases-scenario__id') || [])].map(x => x.textContent.trim()),
      casesPerScenario: [...(sheet?.querySelectorAll('.p-reqcases-scenario') || [])].map(x => x.querySelectorAll('.p-reqcases-case').length),
      typesPerScenario: [...(sheet?.querySelectorAll('.p-reqcases-scenario') || [])].map(x => [...x.querySelectorAll('.p-reqcases-case__type')].map(y => y.textContent.trim())),
      caseIds: [...(sheet?.querySelectorAll('.p-reqcases-case__id') || [])].map(x => x.textContent.trim()),
      cases: sheet?.querySelectorAll('.p-reqcases-case').length,
      steps: sheet?.querySelectorAll('.p-reqcases-case .p-reqcases-case__steps').length,
      expected: sheet?.querySelectorAll('.p-reqcases-case .p-reqcases-case__expected').length,
      oldLabels: /\b(Given|When|Then|Sample data)\b/i.test(sheet?.textContent || '')
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=cases&at=requirements.approved&u=1', 9522);

  assert.equal(result.tiles, result.requirements);
  assert.equal(result.clutter, 0);
  assert.match(result.sheetTitle, /REQ-01.*Capture/i);
  assert.ok(result.scenarios > 1);
  assert.equal(new Set(result.scenarioIds).size, result.scenarios);
  assert.ok(result.scenarioIds.every(id => /^SC-\d+$/i.test(id)));
  assert.ok(result.casesPerScenario.every(count => count === 7));
  assert.ok(result.typesPerScenario.every(types => JSON.stringify(types) === JSON.stringify(['Positive', 'Negative', 'Boundary', 'Failure', 'Consent', 'Permission', 'Recovery'])));
  assert.equal(result.cases, result.scenarios * 7);
  assert.equal(new Set(result.caseIds).size, result.cases);
  assert.ok(result.caseIds.every(id => /^TC-SC-\d+-(P|N|B|F|C|A|R)$/i.test(id)));
  assert.equal(result.steps, result.cases);
  assert.equal(result.expected, result.cases);
  assert.equal(result.oldLabels, false);
});

test('a requirement link opens the same requirement in Test cases', () => {
  const result = browser(`(async () => {
    await new Promise(resolve => setTimeout(resolve, 120));
    const sheet = document.querySelector('dialog.c-sheet[open]');
    return {
      view: AIAE.ctx().view,
      title: sheet?.querySelector('.c-overlay__title')?.textContent.trim(),
      scenarios: sheet?.querySelectorAll('.p-reqcases-scenario').length,
      cases: sheet?.querySelectorAll('.p-reqcases-case').length
    };
  })()`, 'requirements.html?sys=in-lead-nurturing&view=cases&req=REQ-04&at=requirements.approved&u=1', 9523);

  assert.equal(result.view, 'cases');
  assert.match(result.title, /REQ-04/);
  assert.ok(result.scenarios > 1);
  assert.equal(result.cases, result.scenarios * 7);
});

test('Plan only summarises the locked test cases and links to Requirements', () => {
  const result = browser(`(() => ({
    generators: document.querySelectorAll('.p-plan-agent').length,
    tiles: [...document.querySelectorAll('a.p-plan-testtile')].map(a => a.getAttribute('href')),
    banner: document.querySelector('main')?.textContent || ''
  }))()`, 'plan.html?sys=in-lead-nurturing&view=tests&at=plan.review&u=1', 9524);

  assert.equal(result.generators, 0);
  assert.ok(result.tiles.length > 0);
  assert.ok(result.tiles.every(href => /requirements\.html.*view=cases.*req=REQ-\d+/.test(href)));
  assert.match(result.banner, /Approved test cases \(locked\)/);
});

test('Plan only summarises the locked test cases and links to Requirements', () => {
  const result = browser(`(() => ({
    generators: document.querySelectorAll('.p-plan-agent').length,
    tiles: [...document.querySelectorAll('a.p-plan-testtile')].map(a => a.getAttribute('href')),
    banner: document.querySelector('main')?.textContent || ''
  }))()`, 'plan.html?sys=in-lead-nurturing&view=tests&at=plan.review&u=1', 9524);

  assert.equal(result.generators, 0);
  assert.ok(result.tiles.length > 0);
  assert.ok(result.tiles.every(href => /requirements\.html.*view=cases.*req=REQ-\d+/.test(href)));
  assert.match(result.banner, /Approved test cases \(locked\)/);
});
