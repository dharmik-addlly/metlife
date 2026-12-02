const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function smoke(width, port, expression, page) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--port', String(port), '--width', String(width), '--height', '800',
    '--fresh', '--wait', '600', '--eval', expression, page
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 60000 });
  assert.equal(run.status, 0, run.stderr + run.stdout);
  const report = JSON.parse(run.stdout)[0];
  assert.equal(report.eval.evalError, undefined, JSON.stringify(report.eval));
  return report.eval;
}

const context = 'context.html?sys=jp-newsletter&u=1&at=context.ready&coach=0';
const actions = `
  const $ = selector => document.querySelector(selector);
  const button = action => $('[data-action="' + action + '"]');
  const key = value => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:value, bubbles:true, cancelable:true}));
  const wait = () => new Promise(resolve => setTimeout(resolve, 100));
`;

test('phone navigation, project switching and conversation support keyboard dismissal and focus return', () => {
  const report = smoke(390, 13920, `(async () => {
    ${actions}
    button('shell-toggle-sidebar').click();
    const nav = [button('shell-toggle-sidebar').getAttribute('aria-expanded'),
      document.activeElement.getAttribute('aria-label'), $('.s-nav-backdrop').offsetWidth > 0];
    key('Escape');
    nav.push(document.activeElement.dataset.action, button('shell-toggle-sidebar').getAttribute('aria-expanded'));
    const project = $('.s-system-context');
    project.click(); await wait();
    const selected = document.activeElement.getAttribute('data-system-option');
    key('Home');
    const first = document.activeElement.getAttribute('data-system-option');
    key('ArrowDown');
    const next = document.activeElement.getAttribute('data-system-option');
    key('Escape');
    const restored = document.activeElement === project;
    button('shell-account').click(); await wait();
    const help = Boolean($('.s-acct [data-action="shell-getting-started"]'));
    key('Escape');
    button('shell-toggle-ask').click(); await wait();
    const composer = document.activeElement.id;
    key('Escape'); await wait();
    return {nav, selected, first, next, restored, help, composer,
      closed:!AIAE.shell.isAskOpen(), returnTo:document.activeElement.dataset.action};
  })()`, context);
  assert.deepEqual(report.nav, ['true', 'Close navigation', true, 'shell-toggle-sidebar', 'false']);
  assert.equal(report.selected, 'jp-newsletter');
  assert.equal(report.first, 'all');
  assert.ok(report.next && report.next !== 'all');
  assert.equal(report.restored, true);
  assert.equal(report.help, true);
  assert.equal(report.composer, 's-ask-input');
  assert.equal(report.closed, true);
  assert.equal(report.returnTo, 'shell-toggle-ask');
});

test('the sign-in tour can be launched and dismissed on a phone', () => {
  const report = smoke(320, 13921, `(async () => {
    ${actions}
    const launcher = $('.s-tour__pill');
    const visible = launcher.offsetWidth > 0;
    launcher.click(); await wait();
    const opened = AIAE.tour.isOpen();
    key('Escape'); await wait();
    return [visible, opened, !AIAE.tour.isOpen(), document.activeElement === $('.s-tour__pill')];
  })()`, 'index.html?coach=0');
  assert.deepEqual(report, [true, true, true, true]);
});

test('the main landmark uses one page heading on overview, context and loading screens', () => {
  const pages = [
    'system.html?sys=jp-newsletter&u=1&coach=0&at=context.approved&view=overview',
    'context.html?sys=jp-newsletter&u=1&coach=0&at=context.approved&view=package',
    'system.html?sys=jp-newsletter&u=1&coach=0&at=context.approved&view=overview&sim=loading'
  ];
  for (const page of pages) {
    const report = smoke(1280, 13930, `(() => {
      const main = document.querySelector('main');
      const id = main.getAttribute('aria-labelledby');
      return [document.querySelectorAll('main').length, main.querySelectorAll('h1').length,
        document.querySelectorAll('#' + CSS.escape(id)).length,
        Boolean(document.getElementById(id)?.textContent.trim())];
    })()`, page);
    assert.deepEqual(report, [1, 1, 1, true], page);
  }
});

test('Files uses the individual document status, provenance and available upload text', () => {
  const report = smoke(1440, 13922, `(async () => {
    ${actions}
    const sys = AIAE.ctx().sys;
    const linked = AIAE.lifecycle.upsertArtifact(sys, {id:'ui-source', title:'Reviewed contact journeys'});
    const art = AIAE.lifecycle.upsertArtifact(sys, {id:'ui-art', kind:'context-summary', stage:'context',
      title:'Current project brief', summary:'Review the visitor handoff.', status:'stale', builtFrom:[linked.id]});
    sys.context.sources.push({id:'ui-no-text', name:'unreadable.pdf', status:'unreadable'});
    AIAE.shell.openExplorer(); await wait();
    $('[data-action="shell-preview-artifact"][data-id="ui-art"]').click(); await wait();
    const body = $('dialog[open]').innerText;
    AIAE.ui.sheet.close(); await wait();
    $('[data-action="shell-preview-source"][data-id="ui-no-text"]').click(); await wait();
    const upload = $('dialog[open]').innerText;
    return {body, upload, status:art.status};
  })()`, context);
  assert.match(report.body, /Needs re-approval/);
  assert.match(report.body, /Reviewed contact journeys/);
  assert.match(report.body, /Review the visitor handoff/);
  assert.doesNotMatch(report.body, /Hindi|IST|WhatsApp|Lead management BRD v1.0/);
  assert.equal(report.status, 'stale');
  assert.match(report.upload, /Size not recorded/);
  assert.match(report.upload, /Text preview unavailable/);
});
