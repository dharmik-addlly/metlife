const test = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');

for (const width of [1440, 390]) test(`connected architecture diagrams and component details (${width}px)`, () => {
  const pages = ['infrastructure', 'ai'].map(kind => `design.html?sys=jp-newsletter&view=architecture&kind=${kind}&at=design.done&u=1&coach=0`);
  pages.push('design.html?sys=jp-newsletter&view=architecture&kind=system&at=design.done&u=1&coach=0','design.html?sys=in-lead-nurturing&view=architecture&kind=infrastructure&at=design.done&u=1&coach=0');
  const expression = `(async()=>{
    const A=AIAE,ctx=A.ctx(),kind=ctx.params.kind==='ai'?'ai':'infrastructure',graph=A.widgets.architecture.layout(kind,A.content(ctx.sys,'design'),ctx.sys,true);
    const before=JSON.stringify(ctx.sys.design),root=document.querySelector('.architecture-modern');
    const ids=new Set(graph.nodes.map(n=>n.id));
    const validEdges=graph.edges.every(e=>ids.has(e.source)&&ids.has(e.target)&&e.points.length>=2&&e.label);
    const connected=new Set([graph.nodes[0].id]);let changed=true;
    while(changed){changed=false;for(const e of graph.edges)if(connected.has(e.source)||connected.has(e.target))for(const id of [e.source,e.target])if(!connected.has(id)){connected.add(id);changed=true;}}
    const oneDecision=root.querySelectorAll('[data-action=design-request-changes]').length===1&&root.querySelectorAll('[data-action=design-gate-approve]').length===1;
    const noClutter=!root.querySelector('.p-design-artbar,.p-design-arch-summary,.p-design-review-workspace,.p-design-architecture-review,.p-limits');
    const auth=kind!=='infrastructure'||root.textContent.includes('Email + password');
    const header=document.querySelector('main .s-localtabs');
    const onlyRequestedViews=header.querySelectorAll('[data-action=arch-kind-view]').length===2&&document.querySelectorAll('[data-action=arch-kind-view]').length===2&&header.querySelector('[aria-selected=true]').dataset.kind===kind&&!root.textContent.includes('System architecture');
    const aboveContent=!!header&&header.getBoundingClientRect().height>0&&header.getBoundingClientRect().bottom<=root.getBoundingClientRect().top+1&&!document.querySelector('.s-viewtabs [role=tab]');
    const agents=kind!=='ai'||graph.nodes.filter(n=>n.agents).length===6&&graph.edges.filter(e=>e.source==='ai-langgraph'&&e.target.startsWith('agent-')).length===6;
    const japanAI=kind==='ai'&&ctx.sys.market==='JP';
    const japanOnly=!japanAI||!(/\\bRAG\\b|retrieval|vector|AIAE|engineering artifacts|Coding agents|Discovery agents/i.test(JSON.stringify(graph)))&&['gate-g1','gate-g2','gate-g3','gate-g4','gate-g5','lead-consent','lead-state','japan-integrations'].every(id=>ids.has(id));
    const exportsAligned=!japanAI||!(/RAG|retrieval|vector|Coding agents/i.test(A.widgets.architecture.toSvg('ai',A.content(ctx.sys,'design'),ctx.sys)))&&A.widgets.architecture.layout('ai',A.content(ctx.sys,'design'),ctx.sys).nodes.length===graph.nodes.length;
    function labelsClear(canvas) {
      if(kind!=='ai')return true;
      const boxes=selector=>Array.from(canvas.querySelectorAll(selector),el=>el.getBoundingClientRect());
      const badges=boxes('.d-edge__badge'), obstacles=boxes('.p-arch-node,.p-arch-group__label');
      const overlaps=(a,b)=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;
      return badges.length===graph.edges.length&&badges.every((badge,i)=>badge.width>0&&
        !obstacles.concat(badges.slice(i+1)).some(box=>overlaps(badge,box)));
    }
    const fitLabelsClear=labelsClear(root);
    const labelsVisible=[...root.querySelectorAll('.d-edge__badge')].every(el=>!el.classList.contains('d-text-hidden'));
    let details=true;for(const node of [...root.querySelectorAll('.p-arch-node')]){node.click();const panel=document.querySelector('dialog .architecture-component-detail');details=details&&!!panel&&panel.textContent.includes('Responsibility')&&panel.textContent.includes('Connections')&&(!japanAI||!(/RAG|retrieval|vector|AIAE|engineering artifacts|Coding agents/i.test(panel.textContent)))&&(!node.dataset.node.startsWith('agent-')||panel.textContent.includes('Agents in this group'));A.ui.sheet.close();await new Promise(r=>setTimeout(r,220));}
    const cardsReadable=[...root.querySelectorAll('.p-arch-node')].every(node=>node.scrollHeight<=node.clientHeight+1);
    const historyKept=JSON.stringify(ctx.sys.design)===before;
    root.querySelector('[data-action=diagram-expand]').click();await new Promise(r=>setTimeout(r,150));
    const fullScreen=document.querySelectorAll('dialog.d-fullscreen-modal .p-arch-node').length===graph.nodes.length&&labelsClear(document.querySelector('dialog.d-fullscreen-modal'));A.ui.modal.close();await new Promise(r=>setTimeout(r,220));
    root.querySelector('[data-action=design-request-changes]').click();await new Promise(r=>setTimeout(r,100));
    const target=document.querySelector('.s-ask__document');
    const linkedChanges=!!target&&target.textContent.toLowerCase().includes(kind==='infrastructure'?'infrastructure architecture':kind==='ai'?'ai architecture':'system architecture');
    A.shell.openAsk(false);
    A.prototypeApprovalsOpen=false;A.rerender();
    const cleanWithStrictPolicy=!!document.querySelector('.architecture-modern [data-p-canvas]')&&!document.querySelector('main .p-limits,main .p-design-arch-summary,main .p-design-review-workspace,main .p-design-architecture-review,main .p-design-review-rail,main .p-design-comments-panel,main .p-design-final-review');
    A.prototypeApprovalsOpen=true;A.rerender();A.jobs.stopTimers();
    return {nodes:graph.nodes.length,validEdges,connected:connected.size===ids.size,oneDecision,noClutter,onlyRequestedViews,aboveContent,auth,agents,japanOnly,exportsAligned,fitLabelsClear,labelsVisible,details,cardsReadable,historyKept,fullScreen,linkedChanges,cleanWithStrictPolicy};
  })()`;
  const run = spawnSync(process.execPath, ['dev/smoke.js','--fresh','--port',String(width===1440?9594:9595),'--width',String(width),'--height','1200','--wait','650','--shots','/tmp/metlife-architecture-ui','--eval',expression,...pages], {cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:15e6});
  assert.equal(run.status,0,run.stdout+run.stderr);
  for(const row of JSON.parse(run.stdout)) {
    assert.deepEqual(row.errors,[]);assert.deepEqual(row.warnings,[]);assert.equal(row.overflowX,false);
    assert.equal(row.eval.evalError,undefined,JSON.stringify(row.eval));assert.equal(row.eval.nodes,row.page.includes('kind=ai')?21:12);
    for(const [key,value] of Object.entries(row.eval)) if(key!=='nodes') assert.equal(value,true,`${row.page}: ${key}`);
  }
});

test('Japan prototype agent screen matches the lead-management architecture without a retrieval layer',()=>{
 const expression=`(()=>{
   const A=AIAE,J=A.japanPrototype;J.state(A.ctx()).signedIn=true;J.go(A.ctx(),'agents');
   const root=document.querySelector('.jp-orchestrator'),before=J.state(A.ctx()).events.length;
   const button=document.querySelector('[data-command=run]');button.click();
   return {japanOnly:!!root&&!/RAG|retrieval|AIAE|coding agent/i.test(root.textContent),leadFlow:document.querySelectorAll('[data-flow-node]').length>=20,actionWorks:J.state(A.ctx()).events.length>before};
 })()`;
 const run=spawnSync(process.execPath,['dev/smoke.js','--fresh','--port','9872','--wait','600','--eval',expression,'prototype.html?sys=jp-newsletter&view=app&experience=japan&jpScreen=agents&at=design.done&u=1&coach=0'],{cwd:path.resolve(__dirname,'..'),encoding:'utf8',maxBuffer:8e6,timeout:30000});
 assert.equal(run.status,0,run.stdout+run.stderr);const report=JSON.parse(run.stdout)[0];assert.deepEqual(report.errors,[]);assert.equal(report.eval.evalError,undefined,JSON.stringify(report.eval));
 for(const [key,value]of Object.entries(report.eval))assert.equal(value,true,key);
});
