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

test('each requirement has multiple scenarios and four cases per scenario', () => {
  const result = browser(`(async () => {
    const ctx = AIAE.ctx();
    const reqs = ctx.content('plan').requirements;
    const tiles = [...document.querySelectorAll('.p-plan-testtile')];
    tiles[0]?.click();
    await new Promise(resolve => setTimeout(resolve, 80));
    const sheet = document.querySelector('dialog.c-sheet[open]');
    return {
      requirements: reqs.length,
      tiles: tiles.length,
      clutter: document.querySelectorAll('.p-plan-summary,.p-plan-cov,.p-plan-filters,.p-plan-rail').length,
      sheetTitle: sheet?.querySelector('.c-overlay__title')?.textContent.trim(),
      scenarios: sheet?.querySelectorAll('.p-plan-scenario').length,
      scenarioIds: [...(sheet?.querySelectorAll('.p-plan-scenario__id') || [])].map(x => x.textContent.trim()),
      casesPerScenario: [...(sheet?.querySelectorAll('.p-plan-scenario') || [])].map(x => x.querySelectorAll('.p-plan-case').length),
      typesPerScenario: [...(sheet?.querySelectorAll('.p-plan-scenario') || [])].map(x => [...x.querySelectorAll('.p-plan-case__type')].map(y => y.textContent.trim())),
      caseIds: [...(sheet?.querySelectorAll('.p-plan-case__id') || [])].map(x => x.textContent.trim()),
      cases: sheet?.querySelectorAll('.p-plan-case').length,
      steps: sheet?.querySelectorAll('.p-plan-case .p-plan-case__steps').length,
      expected: sheet?.querySelectorAll('.p-plan-case .p-plan-case__expected').length,
      oldLabels: /\b(Given|When|Then|Sample data)\b/i.test(sheet?.textContent || '')
    };
  })()`, 'plan.html?sys=in-lead-nurturing&view=tests&at=plan.review&u=1', 9522);

  assert.equal(result.tiles, result.requirements);
  assert.equal(result.clutter, 0);
  assert.match(result.sheetTitle, /REQ-01.*Capture/i);
  assert.ok(result.scenarios > 1);
  assert.equal(new Set(result.scenarioIds).size, result.scenarios);
  assert.ok(result.scenarioIds.every(id => /^SC-\d+$/i.test(id)));
  assert.ok(result.casesPerScenario.every(count => count === 4));
  assert.ok(result.typesPerScenario.every(types => JSON.stringify(types) === JSON.stringify(['Positive', 'Negative', 'Boundary', 'Edge'])));
  assert.equal(result.cases, result.scenarios * 4);
  assert.equal(new Set(result.caseIds).size, result.cases);
  assert.ok(result.caseIds.every(id => /^TC-SC-\d+-(P|N|B|E)$/i.test(id)));
  assert.equal(result.steps, result.cases);
  assert.equal(result.expected, result.cases);
  assert.equal(result.oldLabels, false);
});

test('a requirement link opens the same requirement in Test scenarios', () => {
  const result = browser(`(async () => {
    await new Promise(resolve => setTimeout(resolve, 120));
    const sheet = document.querySelector('dialog.c-sheet[open]');
    return {
      view: AIAE.ctx().view,
      title: sheet?.querySelector('.c-overlay__title')?.textContent.trim(),
      scenarios: sheet?.querySelectorAll('.p-plan-scenario').length,
      cases: sheet?.querySelectorAll('.p-plan-case').length
    };
  })()`, 'plan.html?sys=in-lead-nurturing&view=tests&req=REQ-04&at=plan.review&u=1', 9523);

  assert.equal(result.view, 'tests');
  assert.match(result.title, /REQ-04/);
  assert.ok(result.scenarios > 1);
  assert.equal(result.cases, result.scenarios * 4);
});
