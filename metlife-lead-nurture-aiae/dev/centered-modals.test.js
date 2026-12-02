const test=require('node:test'),assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
for(const width of [1440,390])test(`shared dialogs center, maximize, restore and preserve input (${width}px)`,()=>{
 const expression=`(async()=>{
  const A=AIAE,wait=()=>new Promise(r=>setTimeout(r,240)),fits=d=>{const b=d.getBoundingClientRect();return b.left>=-1&&b.top>=-1&&b.right<=innerWidth+1&&b.bottom<=innerHeight+1;};
  const trigger=document.querySelector('main button');trigger.focus();let captured=null;
  const opened=A.ui.sheet.open({title:'Review details',description:'Current version',width:760,className:A.ctx().pageKey==='design'?'p-design-history-sheet':'',primary:'Save',body:A.util.raw('<label>Review note<input name="note" autofocus></label>'+Array.from({length:30},(_,i)=>'<p>Detail '+i+'</p>').join('')),onPrimary:data=>{captured=data.note;}}),d=opened.el;
  await wait();const b=d.getBoundingClientRect(),centered=Math.abs(b.left+b.width/2-innerWidth/2)<2&&Math.abs(b.top+b.height/2-innerHeight/2)<2,initialFits=fits(d),focusInside=d.contains(document.activeElement);
  d.querySelector('input').value='Keep this unsaved note';const body=d.querySelector('.c-overlay__body');body.scrollTop=120;
  const toggle=d.querySelector('[data-action=overlay-maximize]');toggle.click();await wait();const full=d.getBoundingClientRect(),maximized=toggle.getAttribute('aria-pressed')==='true'&&toggle.getAttribute('aria-label')==='Restore'&&full.width>=innerWidth-33&&full.height>=innerHeight-33&&fits(d),savedInput=d.querySelector('input').value==='Keep this unsaved note';
  const foot=d.querySelector('.c-overlay__foot').getBoundingClientRect(),fixedActions=foot.bottom<=innerHeight&&foot.top>=0&&body.scrollHeight>body.clientHeight;
  toggle.click();await wait();const restored=Math.abs(d.getBoundingClientRect().width-b.width)<2&&toggle.getAttribute('aria-pressed')==='false'&&d.querySelector('input').value==='Keep this unsaved note';
  d.querySelector('[type=submit]').click();await opened;await wait();const submitted=captured==='Keep this unsaved note'&&!d.isConnected,focusRestored=document.activeElement===trigger;
  const modal=A.ui.modal.open({title:'Another detail',body:A.util.raw('<p>Content</p>'),secondary:'Close'});await wait();const consistent=!!modal.el.querySelector('[data-action=overlay-maximize]')&&fits(modal.el);modal.el.querySelector('[data-action=overlay-maximize]').click();modal.el.dispatchEvent(new Event('cancel',{cancelable:true}));await modal;await wait();const escapeClosed=!modal.el.isConnected;
  const sheet=A.ui.sheet.open({title:'Close via shared API',body:A.util.raw('<p>Content</p>')});A.ui.sheet.close();await sheet;await wait();const apiClosed=!sheet.el.isConnected;
  if(A.ctx().pageKey==='cases'){document.querySelector('.cases-row').click();await wait();}A.jobs.stopTimers();
  return {centered,initialFits,focusInside,maximized,savedInput,fixedActions,restored,submitted,focusRestored,consistent,escapeClosed,apiClosed};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port',String(width===1440?9610:9611),'--width',String(width),'--height','1100','--wait','650','--shots','/tmp/metlife-centered-modals','--eval',expression,'design.html?sys=jp-newsletter&view=architecture&at=design.done&u=1&coach=0','cases.html?sys=jp-newsletter&view=cases&at=design.done&u=1&coach=0'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:10e6});
 assert.equal(run.status,0,run.stdout+run.stderr);for(const row of JSON.parse(run.stdout)){assert.deepEqual(row.errors,[]);assert.deepEqual(row.warnings,[]);assert.equal(row.overflowX,false);assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));for(const [key,value]of Object.entries(row.eval))assert.equal(value,true,key);}
});

test('dialog validates required fields, submits once, and keeps entries after a failed save', () => {
  const expression = `(async () => {
    let saves = 0, settle;
    const dialog = AIAE.ui.modal.open({
      title: 'Review', primary: 'Save', secondary: 'Cancel', body: AIAE.ui.input({ name: 'note', label: 'Note', required: true }),
      onPrimary: () => { saves++; return new Promise((resolve, reject) => { settle = { resolve, reject }; }); }
    });
    const field = dialog.el.querySelector('input'), save = dialog.el.querySelector('[data-value=primary]');
    const cancel = dialog.el.querySelector('[data-value=secondary]'), close = dialog.el.querySelector('.c-overlay__close');
    const initialField = document.activeElement === field;
    save.click();
    const required = !field.validity.valid && saves === 0;
    field.value = 'Keep my note';
    save.click(); save.click();
    const single = saves === 1 && save.getAttribute('aria-busy') === 'true';
    cancel.click();
    const pending = dialog.el.open && [save, cancel].every(button => button.getAttribute('aria-disabled') === 'true') && !close.hasAttribute('aria-disabled');
    settle.reject(new Error('Failed'));
    await new Promise(resolve => setTimeout(resolve, 30));
    const preserved = dialog.el.open && field.value === 'Keep my note' && !!dialog.el.querySelector('[role=alert]') &&
      [save, cancel, close].every(button => !button.hasAttribute('aria-disabled'));
    save.click();
    const clearedError = !dialog.el.querySelector('[data-overlay-error]');
    settle.resolve(true);
    const retry = (await dialog) === 'primary' && saves === 2;
    const confirmation = AIAE.ui.modal.open({ title: 'Details', form: false, primary: 'Done' });
    confirmation.el.querySelector('[data-value=primary]').click();
    const direct = (await confirmation) === 'primary';
    const danger = AIAE.ui.modal.open({ title: 'Delete?', tone: 'danger', primary: 'Delete', secondary: 'Cancel' });
    const safeFocus = document.activeElement === danger.el.querySelector('[data-value=secondary]');
    danger.el.querySelector('[data-value=secondary]').click();
    const cancelled = (await danger) === 'secondary';
    let dismissible = true;
    for (const method of ['close', 'escape']) {
      let calls = 0, finish;
      const sheet = AIAE.ui.sheet.open({
        title: 'Processing', primary: 'Save', onPrimary: () => { calls++; return new Promise(resolve => { finish = resolve; }); }
      });
      sheet.el.querySelector('[data-value=primary]').click();
      if (method === 'close') sheet.el.querySelector('.c-overlay__close').click();
      else sheet.el.dispatchEvent(new Event('cancel', { cancelable: true }));
      dismissible = (await sheet) === null && calls === 1 && dismissible;
      finish(true);
    }
    return { initialField, required, single, pending, preserved, clearedError, retry, direct, safeFocus, cancelled, dismissible };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '14540', '--eval', expression, 'index.html'],
    { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 30000 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval, {
    initialField: true, required: true, single: true, pending: true, preserved: true,
    clearedError: true, retry: true, direct: true, safeFocus: true, cancelled: true, dismissible: true
  });
});

test('a document footer link supports native navigation and resolves the sheet', () => {
  const expression = `(async () => {
    const sheet = AIAE.ui.sheet.open({ title: 'Document', primary: { label: 'Open document', href: '#document-preview' } });
    const link = sheet.el.querySelector('a[href="#document-preview"]');
    if (!link) return { link: false };
    link.click();
    const result = await sheet;
    await new Promise(resolve => setTimeout(resolve, 240));
    return { link: true, navigated: location.hash === '#document-preview', closed: !sheet.el.isConnected, result };
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--port', '13931', '--eval', expression, 'index.html'],
    { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 30000 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  assert.deepEqual(JSON.parse(run.stdout)[0].eval, { link: true, navigated: true, closed: true, result: 'primary' });
});
