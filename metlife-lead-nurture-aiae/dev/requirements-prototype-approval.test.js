const confirmedClarifications = require('./confirmed-clarifications');
const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');

for (const width of [1440, 390]) test(`prototype requirements approve with unresolved source and owner details (${width}px)`, () => {
  const expression = `(async () => {
    const A=AIAE; A.preview=false; A.nav.go=()=>{};
    const s=A.ctx().sys, R=A.requirementsModel;
    if(A.ctx().pageKey==='context') {
      ${confirmedClarifications}
      A.contextKit.approveUnderstanding(s,A.content(s,'context'),A.ctx().user.id);
      A.registry.jobDefs['context.package'].complete(s,A.content(s,'context'));A.rerender();
      document.querySelector('[data-action=ctx-pkg-approve]').click();
      await new Promise(r=>setTimeout(r,100));A.jobs.stopTimers();
      return {contextApproved:s.gates.context.status==='approved'};
    }
    for(let i=0;i<100&&!document.querySelector('.req-story-list');i++)await new Promise(r=>setTimeout(r,30));
    A.jobs.stopTimers();
    A.store.commit('Unresolved metadata fixture',state=>{
      const project=state.systems[s.id];
      project.requirements.items.forEach(item=>{item.ownerId=null;item.sourceRefs=['missing-source'];item.pending=true;});
      project.context.sources[0].status='quarantined';project.context.sources[0].permittedUse=null;
      project.approvers.businessOwner=null;project.approvers.techLead=null;project.stageApprovers={requirements:null};
    });
    const before=JSON.stringify({items:s.requirements.items,sources:s.context.sources});
    const ready=R.approvalState(s,A.ctx().user.id,'businessOwner').ok;
    A.prototypeApprovalsOpen=false;
    const strict=R.approvalState(s,null,null),strictRetained=!strict.ok&&strict.reasons.some(r=>r.includes('permitted source evidence'))&&strict.reasons.some(r=>r.includes('recorded project owner'));
    A.prototypeApprovalsOpen=true;A.rerender();
    const footer=document.querySelector('.req-workspace-approval'),button=footer.querySelector('[data-action=req-approve-version]');
    const enabled=!button.disabled&&button.getAttribute('aria-disabled')!=='true';
    const clean=!/pending|unresolved|permitted source|owner|needs/i.test(footer.textContent);
    const transitions=[];A.nav.go=(page)=>transitions.push(page);button.click();
    await new Promise(r=>setTimeout(r,200));A.jobs.stopTimers();
    const saved=JSON.parse(localStorage.getItem(A.store.key)).systems[s.id];
    return {ready,strictRetained,enabled,clean,approved:R.currentRequirementsApproval(s),
      unchanged:before===JSON.stringify({items:s.requirements.items,sources:s.context.sources}),
      persisted:saved.gates.requirements.status==='approved',advanced:transitions.includes('data'),
      bothRoles:Object.values(s.requirements.approvals[s.gates.requirements.version].signoffs).every(signoff=>signoff.by===A.ctx().user.id)};
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js', '--fresh', '--port', String(width===1440?9850:9851), '--width', String(width), '--height', '1000', '--wait', '500', '--shots', '/tmp/aiae-requirements-unblocked', '--eval', expression,
    'context.html?sys=jp-newsletter&view=package&at=context.documents&u=1&coach=0', 'requirements.html?sys=jp-newsletter&view=review&speed=instant&coach=0'],
    {cwd:root,encoding:'utf8',maxBuffer:12e6,timeout:60000});
  assert.equal(run.status,0,run.stdout+run.stderr);
  const reports=JSON.parse(run.stdout);
  reports.forEach(report=>{assert.deepEqual(report.errors,[]);assert.equal(report.overflowX,false);assert.equal(report.eval.evalError,undefined,JSON.stringify(report.eval));});
  assert.equal(reports[0].eval.contextApproved,true);
  for(const [key,value] of Object.entries(reports[1].eval)) assert.equal(value,true,key);
});
