const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port, width = 1440) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', String(width), '--wait', '500', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('architecture and prototype run in parallel but each tab shows only its own agent', () => {
  const results = browser(`(() => ({
    view: AIAE.ctx().view,
    agents: [...document.querySelectorAll('.p-design-agent')].map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
    architectureRunning: AIAE.ctx().sys.jobs?.['design.architecture']?.status === 'running',
    prototypeRunning: AIAE.ctx().sys.jobs?.['design.prototype']?.status === 'running',
    combinedCopy: /Architecture & design in progress|Step 1|Step 2/i.test(document.querySelector('main')?.textContent || '')
  }))()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.running&u=1',
    'design.html?sys=in-lead-nurturing&view=prototype&at=design.running&u=1'
  ], 9473);

  assert.equal(results[0].agents.length, 1);
  assert.match(results[0].agents[0], /Architecture agent/);
  assert.doesNotMatch(results[0].agents[0], /Prototype agent/);
  assert.equal(results[0].architectureRunning, true);
  assert.equal(results[0].prototypeRunning, true);
  assert.equal(results[0].combinedCopy, false);

  assert.equal(results[1].agents.length, 1);
  assert.match(results[1].agents[0], /Prototype agent/);
  assert.doesNotMatch(results[1].agents[0], /Architecture agent/);
  assert.equal(results[1].architectureRunning, true);
  assert.equal(results[1].prototypeRunning, true);
  assert.equal(results[1].combinedCopy, false);
});

test('Prototype V1 is a clean screen gallery with preview, scoped feedback, and one approval', () => {
  const [result] = browser(`(() => ({
    expectedScreens: AIAE.content(AIAE.ctx().sys, 'design').prototype.screens.length,
    tiles: [...document.querySelectorAll('.p-proto-tile')].map(tile => ({
      label: tile.querySelector('.p-proto-tile__title')?.textContent.trim(),
      preview: tile.querySelectorAll('a[data-prototype-preview]').length,
      key: tile.dataset.screen,
      perTileChange: tile.querySelectorAll('[data-action="design-request-changes"][data-screen="' + tile.dataset.screen + '"]').length
    })),
    requestChanges: document.querySelectorAll('[data-action="design-request-changes"]').length,
    approve: document.querySelectorAll('[data-action="design-approve-stage"]').length,
    fullPrototype: document.querySelectorAll('[data-tour="open-prototype"]').length,
    body: document.querySelector('main')?.textContent || '',
    overflow: document.documentElement.scrollWidth > innerWidth
  }))()`, ['design.html?sys=in-lead-nurturing&view=prototype&v=1&at=design.done&u=1'], 9474);

  assert.ok(result.tiles.length >= 9);
  assert.equal(result.tiles.length, result.expectedScreens);
  assert.ok(result.tiles.every(tile => tile.preview === 1));
  assert.ok(result.tiles.every(tile => tile.perTileChange === 1));
  assert.ok(result.tiles.some(tile => /sign[- ]?in|auth/i.test(tile.label)));
  assert.ok(result.tiles.some(tile => /dashboard/i.test(tile.label)));
  assert.equal(result.requestChanges, result.tiles.length);
  assert.equal(result.approve, 1);
  assert.equal(result.fullPrototype, 1);
  assert.match(result.body, /Prototype V1/i);
  assert.doesNotMatch(result.body, /Step 1|Step 2|prerequisite pending/i);
  assert.equal(result.overflow, false);
});

test('Architecture separates system, infrastructure and AI views; system and infrastructure share one approval and AI has its own', () => {
  const results = browser(`(() => ({
    title: [...document.querySelectorAll('h1')].map(x => x.textContent.trim()).find(t => /architecture/i.test(t)),
    documentTitle: document.querySelector('.p-context-package-doc__cover h2')?.textContent.trim(),
    modes: [...document.querySelectorAll('[data-action="arch-kind"]')].map(x => ({ kind: x.dataset.kind, current: x.getAttribute('aria-pressed') })),
    canvas: document.querySelector('[data-p-canvas]')?.getAttribute('data-p-canvas'),
    aiDelivery: /MetIQ LLM|LangGraph|LangSmith/.test(document.querySelector('[data-p-canvas]')?.textContent || ''),
    aiArchitecture: /MetIQ|LangGraph|RAG|LangSmith/.test(document.querySelector('[data-p-canvas]')?.textContent || ''),
    infrastructure: /Azure SQL|Key Vault|Azure Monitor|Application Gateway/.test(document.querySelector('[data-p-canvas]')?.textContent || ''),
    approvals: document.querySelectorAll('[data-action="design-approve-arch"],[data-action="design-approve-ai"]').length,
    approveAction: document.querySelector('[data-action="design-approve-arch"],[data-action="design-approve-ai"]')?.dataset.action
  }))()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&at=design.done&u=1',
    'design.html?sys=in-lead-nurturing&view=architecture&kind=infrastructure&at=design.done&u=1',
    'design.html?sys=in-lead-nurturing&view=architecture&kind=ai&at=design.done&u=1'
  ], 9476);

  assert.match(results[0].title, /System architecture/i);
  assert.match(results[0].documentTitle, /System Architecture/i);
  assert.equal(results[0].modes.length, 3);
  assert.equal(results[0].modes.find(x => x.kind === 'system').current, 'true');
  assert.equal(results[0].aiDelivery, false);
  assert.equal(results[0].infrastructure, false);
  assert.equal(results[0].approvals, 1);
  assert.equal(results[0].approveAction, 'design-approve-arch');

  assert.match(results[1].title, /Infrastructure architecture/i);
  assert.match(results[1].documentTitle, /Infrastructure Architecture/i);
  assert.equal(results[1].modes.length, 3);
  assert.equal(results[1].modes.find(x => x.kind === 'infrastructure').current, 'true');
  assert.equal(results[1].canvas, 'infrastructure');
  assert.equal(results[1].aiDelivery, false);
  assert.equal(results[1].infrastructure, true);
  assert.equal(results[1].approvals, 1);
  assert.equal(results[1].approveAction, 'design-approve-arch');

  assert.match(results[2].title, /AI architecture/i);
  assert.match(results[2].documentTitle, /AI Architecture/i);
  assert.equal(results[2].modes.length, 3);
  assert.equal(results[2].modes.find(x => x.kind === 'ai').current, 'true');
  assert.equal(results[2].aiArchitecture, true);
  assert.equal(results[2].approvals, 1);
  assert.equal(results[2].approveAction, 'design-approve-ai');
});

test('a screen change request stays scoped to the selected prototype screen', () => {
  const [result] = browser(`(async () => {
    const editableUrl = new URL(location.href);
    editableUrl.searchParams.delete('at');
    editableUrl.searchParams.delete('preview');
    editableUrl.searchParams.delete('freeze');
    history.replaceState(null, '', editableUrl.href);
    AIAE.preview = false;
    AIAE.ctx().rerender();
    await new Promise(resolve => setTimeout(resolve, 60));
    document.querySelector('.p-proto-tile[data-screen="thanks"] [data-action="design-request-changes"]')?.click();
    await new Promise(resolve => setTimeout(resolve, 60));
    const sheet = document.querySelector('.c-sheet[open]');
    const target = sheet?.querySelector('[data-design-change-target]');
    const title = sheet?.querySelector('.c-overlay__title')?.textContent.trim();
    const notes = sheet?.querySelector('[data-design-change-notes]');
    if (notes) notes.value = 'Make the confirmation message shorter.';
    sheet?.querySelector('button[type="submit"]')?.click();
    await new Promise(resolve => setTimeout(resolve, 120));
    return {
      title,
      selected: target?.value,
      pendingScreens: AIAE.ctx().sys.design.pending?.screens || [],
      job: AIAE.ctx().sys.jobs?.['design.prototype-revise']?.status
    };
  })()`, ['design.html?sys=in-lead-nurturing&view=prototype&v=1&at=design.done&u=1'], 9477);

  assert.match(result.title, /Thank you/i);
  assert.equal(result.selected, 'proto-thanks');
  assert.deepEqual(result.pendingScreens, ['thanks']);
  assert.match(result.job, /running|done/);
});

test('system and infrastructure architecture, AI architecture and prototype approve independently, then complete Design together', () => {
  const results = browser(`(async () => {
    const editableUrl = new URL(location.href);
    editableUrl.searchParams.delete('at');
    editableUrl.searchParams.delete('preview');
    editableUrl.searchParams.delete('freeze');
    history.replaceState(null, '', editableUrl.href);
    AIAE.preview = false;
    AIAE.ctx().rerender();
    await new Promise(resolve => setTimeout(resolve, 60));
    const action = AIAE.ctx().view === 'architecture' ? 'design-approve-arch' : 'design-approve-stage';
    if (AIAE.ctx().view === 'prototype') {
      /* the AI architecture is the third approval; it was not approved on the first page */
      const aiBefore = AIAE.lifecycle.artifact(AIAE.ctx().sys, 'art-ai-architecture')?.status;
      if (aiBefore !== 'approved') { await AIAE.registry.pages.design.actions['design-approve-ai'](AIAE.ctx()); await new Promise(resolve => setTimeout(resolve, 120)); }
    }
    document.querySelector('[data-action="' + action + '"]')?.click();
    await new Promise(resolve => setTimeout(resolve, 120));
    const ctx = AIAE.ctx();
    const artifact = id => AIAE.lifecycle.artifact(ctx.sys, id)?.status;
    return {
      view: ctx.view,
      ai: artifact('art-ai-architecture'),
      architecture: artifact('art-architecture'),
      prototype: artifact('art-prototype-v1'),
      gate: ctx.sys.gates.design.status,
      modal: document.querySelectorAll('.c-modal[open],[role="dialog"]').length
    };
  })()`, [
    'design.html?sys=in-lead-nurturing&view=architecture&v=1&at=design.done&u=1',
    'design.html?sys=in-lead-nurturing&view=prototype&v=1&u=1'
  ], 9475);

  assert.equal(results[0].architecture, 'approved');
  assert.notEqual(results[0].ai, 'approved');
  assert.notEqual(results[0].prototype, 'approved');
  assert.notEqual(results[0].gate, 'approved');
  assert.equal(results[0].modal, 0);

  assert.equal(results[1].architecture, 'approved');
  assert.equal(results[1].ai, 'approved');
  assert.equal(results[1].prototype, 'approved');
  assert.equal(results[1].gate, 'approved');
  assert.equal(results[1].modal, 0);
});
