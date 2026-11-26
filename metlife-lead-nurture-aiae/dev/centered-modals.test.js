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
