const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function browser(expression, pages, port) {
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', String(port), '--width', '1440', '--wait', '450', '--eval', expression, ...pages], {
    cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024
  });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout).map(report => {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval?.error, undefined, JSON.stringify(report.eval));
    return report.eval;
  });
}

test('every lifecycle stage opens the same conversation drawer with one multi-file composer', () => {
  const pages = [
    'context.html?sys=in-lead-nurturing&view=questions&at=context.questions&u=1',
    'requirements.html?sys=in-lead-nurturing&view=review&at=requirements.review&u=1',
    'data.html?sys=in-lead-nurturing&view=mapping&at=data.mapping&u=1',
    'design.html?sys=in-lead-nurturing&view=prototype&at=design.done&u=1',
    'plan.html?sys=in-lead-nurturing&view=plan&at=plan.review&u=1',
    'build.html?sys=in-lead-nurturing&view=build&at=build.running&u=1',
    'test.html?sys=in-lead-nurturing&view=results&at=test.fixed&u=1',
    'uat.html?sys=in-lead-nurturing&view=testing&at=uat.testing&u=1',
    'go-live.html?sys=in-lead-nurturing&view=readiness&at=golive.readiness&u=1',
    'operations.html?sys=in-lead-nurturing&view=health&at=acceptance.approved&u=1'
  ];
  const results = browser(`(() => {
    document.querySelector('[data-action="shell-toggle-ask"]').click();
    const visible = el => !!el && getComputedStyle(el).display !== 'none' && !el.closest('[hidden]');
    const drawer = document.querySelector('#s-ask');
    const input = drawer?.querySelector('input[data-shell-chat-files]');
    return {
      page:AIAE.ctx().pageKey,
      stageSubtitle:!!drawer?.querySelector('.s-ask__head .s-ask__sub'),
      drawer:!!drawer,
      multiple:!!input?.multiple,
      paperclip:!!drawer?.querySelector('[data-action="shell-chat-attach"]'),
      composers:[...document.querySelectorAll('textarea[data-composer]')].filter(visible).length
    };
  })()`, pages, 9460);

  results.forEach((result, index) => {
    assert.equal(result.drawer, true, pages[index]);
    assert.equal(result.multiple, true, pages[index]);
    assert.equal(result.paperclip, true, pages[index]);
    assert.equal(result.composers, 1, pages[index]);
    assert.equal(result.stageSubtitle,false,pages[index]);
  });
});

test('conversation attachments can be removed, sent, shown in history and stored in Files once', () => {
  const [result] = browser(`(async () => {
    AIAE.preview = false;
    document.querySelector('[data-action="shell-toggle-ask"]').click();
    const input = document.querySelector('#s-ask input[data-shell-chat-files]');
    const dt = new DataTransfer();
    dt.items.add(new File(['architecture'], 'Architecture-notes.pdf', {type:'application/pdf', lastModified:1}));
    dt.items.add(new File(['fields'], 'Field-map.csv', {type:'text/csv', lastModified:2}));
    Object.defineProperty(input, 'files', {value:dt.files, configurable:true});
    input.dispatchEvent(new Event('change', {bubbles:true}));
    await new Promise(r => setTimeout(r, 40));
    const before = document.querySelectorAll('#s-ask [data-chat-pending-file]').length;
    document.querySelector('#s-ask [data-action="shell-chat-remove-file"]').click();
    await new Promise(r => setTimeout(r, 30));
    const afterRemove = document.querySelectorAll('#s-ask [data-chat-pending-file]').length;
    const form = document.querySelector('#s-ask [data-form="shell-ask-send"]');
    form.querySelector('textarea').value = 'Use this as supporting design evidence.';
    form.requestSubmit();
    await new Promise(r => setTimeout(r, 90));
    const ctx = AIAE.ctx();
    const message = (ctx.sys.threads.design || []).filter(m => m.role === 'user').slice(-1)[0];
    const saved = ctx.sys.context.sources.filter(s => s.name === 'Field-map.csv');
    return {
      before,
      afterRemove,
      pendingAfter:document.querySelectorAll('#s-ask [data-chat-pending-file]').length,
      messageFiles:message?.attachments?.map(a => a.name) || [],
      visibleFiles:[...document.querySelectorAll('#s-ask .c-msg__attachment')].map(el => el.textContent.trim()),
      saved:saved.map(s => ({stage:s.stage, addedIn:s.addedIn, status:s.status})),
      historyFiles:AIAE.chat.history(ctx).filter(m => m.id === message?.id)[0]?.attachments?.map(a => a.name) || []
    };
  })()`, ['design.html?sys=in-lead-nurturing&view=architecture&at=design.done&u=1'], 9461);

  assert.equal(result.before, 2);
  assert.equal(result.afterRemove, 1);
  assert.equal(result.pendingAfter, 0);
  assert.deepEqual(result.messageFiles, ['Field-map.csv']);
  assert.ok(result.visibleFiles.some(name => name.includes('Field-map.csv')));
  assert.deepEqual(result.historyFiles, ['Field-map.csv']);
  assert.deepEqual(result.saved, [{stage:'design', addedIn:'conversation', status:'read'}]);
});

test('a Context conversation attachment waits for the next Understanding analysis', () => {
  const [result] = browser(`(async () => {
    AIAE.preview = false;
    document.querySelector('[data-action="shell-toggle-ask"]').click();
    const input = document.querySelector('#s-ask input[data-shell-chat-files]');
    const dt = new DataTransfer();
    dt.items.add(new File(['new decision'], 'Latest-decision.docx', {type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document', lastModified:3}));
    Object.defineProperty(input, 'files', {value:dt.files, configurable:true});
    input.dispatchEvent(new Event('change', {bubbles:true}));
    await new Promise(r => setTimeout(r, 30));
    document.querySelector('#s-ask [data-form="shell-ask-send"]').requestSubmit();
    await new Promise(r => setTimeout(r, 80));
    const ctx = AIAE.ctx();
    const source = ctx.sys.context.sources.find(s => s.name === 'Latest-decision.docx');
    const message = (ctx.sys.threads.context || []).filter(m => m.role === 'user').slice(-1)[0];
    return {source:{stage:source?.stage,status:source?.status,addedIn:source?.addedIn}, text:message?.text, files:message?.attachments?.length};
  })()`, ['context.html?sys=in-lead-nurturing&view=analysis&at=context.ready&u=1'], 9462);

  assert.deepEqual(result.source, {stage:'context', status:'queued', addedIn:'conversation'});
  assert.equal(result.text, 'Shared Latest-decision.docx');
  assert.equal(result.files, 1);
});
