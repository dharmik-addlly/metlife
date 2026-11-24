// Run: node --test dev/tour-project.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup(sys) {
  const state = { session: { tour: {} } };
  let context = { sys, ws: { id: sys.workspaceId }, params: {}, pageKey: 'data', view: 'mapping' };
  let route;
  const A = { util: {}, registry: {}, actions: {}, ctx: () => context,
    defineTourSteps: steps => { A.registry.tourSteps = steps; },
    store: { get: () => state, persist() {} },
    nav: { go: (page, params) => { route = { page, params }; }, href: (page, params) => ({ page, params }) },
    dataDesignModel: { mappingMaps: () => [{ id: 'MAP-OPTIN', to: 'consent.email_opt_in' }] }
  };
  const sandbox = { window: { AIAE: A }, document: { querySelectorAll: () => [{ getBoundingClientRect: () => ({ width: 100, height: 50 }) }] } };
  for (const file of ['data/tour-steps.js', 'tour.js']) vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js', file), 'utf8'), sandbox);
  const index = id => A.registry.tourSteps.findIndex(s => s.id === id);
  return { A, index, route: () => route, state, context: value => { context = value; } };
}

for (const sys of [
  { id: 'jp-newsletter', workspaceId: 'ws-jp-digital-sales' },
  { id: 'in-lead-nurturing', workspaceId: 'ws-in-digital-marketing' },
  { id: 'saved-japan-project', workspaceId: 'ws-jp-digital-sales' }
]) test('Next, Back and chapter jumps preserve ' + sys.id, () => {
  const h = setup(sys), { A } = h;
  A.tour.goto(h.index('T35'));
  A.tour.next(); // Previously jumped between Japan and India projects at a step boundary.
  assert.equal(h.route().params.tourId, 'T35P');
  assert.equal(h.route().params.sys, sys.id);
  assert.equal(h.route().params.ws, sys.workspaceId);
  A.tour.prev();
  assert.equal(h.route().params.sys, sys.id);
  for (const id of ['T32', 'T34', 'T35', 'T36']) {
    A.tour.goto(h.index(id));
    assert.equal(h.route().params.sys, sys.id);
    assert.equal(h.route().params.ws, sys.workspaceId);
  }
  A.tour.goto(h.index('T32'));
  h.context({ sys, ws: { id: sys.workspaceId }, params: h.route().params, pageKey: 'data', view: 'mapping' });
  assert.equal(A.tour.activeTarget().onPage, true);
  assert.equal(A.tour.activeTarget().found, true);
  const href = A.tour.stagePreviewHref({ sys, params: {} }, { page: 'data' });
  assert.equal(href.params.sys, sys.id);
  assert.equal(href.params.ws, sys.workspaceId);
});

test('no selected project retains the tour default', () => {
  const h = setup({ id: 'jp-newsletter', workspaceId: 'ws-jp-digital-sales' });
  h.context({ params: {}, pageKey: 'index' });
  h.A.tour.goto(h.index('T31'));
  assert.equal(h.route().params.sys, 'in-lead-nurturing');
});

test('mapping inspector uses a mapping from the selected project', () => {
  const h = setup({ id: 'jp-newsletter', workspaceId: 'ws-jp-digital-sales' });
  h.A.registry.tourSteps.push({ id: 'inspect', page: 'data', params: { sys: 'in-lead-nurturing', view: 'mapping', item: 'MAP-CONSENT' } });
  h.A.tour.goto(h.index('inspect'));
  assert.equal(h.route().params.item, 'MAP-OPTIN');
});

for (const market of ['JP', 'IN']) test('prototype tour opens a supported screen for ' + market, () => {
  const h = setup({ id: market === 'JP' ? 'jp-consult' : 'in-lead-nurturing', market, workspaceId: 'ws-' + market });
  h.A.tour.goto(h.index('T42'));
  assert.equal(h.route().params.screen, market === 'JP' ? 'signup' : 'message-templates');
  assert.equal(h.route().params.sys, market === 'JP' ? 'jp-consult' : 'in-lead-nurturing');
});

for (const market of ['JP', 'IN']) test('one Next click advances exactly one Design step for ' + market, () => {
  const sys = { id:market === 'JP' ? 'jp-consult' : 'in-lead-nurturing', market, workspaceId:'ws-' + market };
  const h = setup(sys), steps = h.A.registry.tourSteps;
  for (let i = 0; i < steps.length - 1; i++) {
    if (steps[i].chapter !== 'Design & prototype') continue;
    h.A.tour.goto(i);
    h.A.tour.next();
    assert.equal(h.route().params.tourId, steps[i + 1].id);
    assert.equal(h.route().params.sys, sys.id);
  }
});

for (const market of ['JP', 'IN']) test('Build sample walkthrough advances once per click and retains ' + market + ' through Test', () => {
  const sys = {id: market === 'JP' ? 'jp-consult' : 'in-lead-nurturing', market, workspaceId: 'ws-' + market};
  const h = setup(sys), steps = h.A.registry.tourSteps;
  for (let i = 0; i < steps.length - 1; i++) {
    if (steps[i].chapter !== 'Build') continue;
    h.A.tour.goto(i);
    h.context({sys, ws:{id:sys.workspaceId}, params:h.route().params, pageKey:'build',view:h.route().params.view});
    h.A.tour.next();
    assert.equal(h.route().params.tourId,steps[i+1].id);
    assert.equal(h.route().params.sys,sys.id);
    assert.equal(h.route().params.ws,sys.workspaceId);
  }
});

test('opening the prototype tab starts with the gallery introduction instead of retained feedback', () => {
  const sys={id:'jp-newsletter',workspaceId:'ws-jp-digital-sales'},h=setup(sys);
  const ctx={sys,ws:{id:sys.workspaceId},params:{tour:h.index('T41'),tourId:'T41'},pageKey:'design',view:'prototype'};
  const entry=h.A.tour.viewPreviewHref(ctx,'design','prototype');
  assert.equal(entry.params.tourId,'T40I');
  assert.equal(entry.params.view,'prototype');
  assert.equal(entry.params.sys,sys.id);
  const chapter=h.A.tour.stagePreviewHref(ctx,{page:'design'});
  assert.equal(chapter.params.tourId,'T36');
});
