/* Final prototype regression, inspectable execution evidence and artifact previews. */
(function () {
  'use strict';
  var A=window.AIAE,h=A.util.html,B=A.deliveryBuild,E=A.deliveryArtifacts,scheduled=null;
  function sampleNote(){return A.preview?h`<p class="delivery-demo-note" role="note">Sample tour state · Results and decisions are illustrative and are not saved execution evidence.</p>`:'';}
  function guard(ctx){return B.complete(ctx.sys)?'':h`<section class="delivery-empty"><h2>Complete all Build tasks first</h2><p>Every task must pass its checks before application testing.</p></section>`;}
  function record(sys){var demo=B.sample(sys);if(demo)return demo.final;var r=B.current(sys),f=sys.deliveryFinal;return r&&f&&f.buildId===r.id&&f.sourceHash===r.sourceHash&&f.basis===r.basis?f:null;}
  function status(ctx,value){return h`<span class="delivery-status" data-status="${value==='passed'?'completed':value==='failed'?'failed':value==='in-progress'?'in-progress':'not-started'}">${ctx.ui.icon(value==='passed'?'check-circle':value==='failed'?'x-circle':'clock',{size:14})}${value==='passed'?'Passed':value==='failed'?'Failed':value==='in-progress'?'In progress':value==='blocked'?'Blocked':'Not run'}</span>`;}
  function duration(ms){return typeof ms==='number'?(ms<1?'<1 ms':Math.round(ms)+' ms'):'—';}
  function rows(sys,suite){
    var r=B.current(sys),f=record(sys),items=[];
    if(suite==='cases'){
      var recorded=A.uatResponses.recorded(sys);
      return A.workflow.businessUat(sys).map(function(c,i){var outcome=recorded.get(c.testCase);return Object.assign({},c,{id:c.testCase||'CASE-'+(i+1),name:c.scenario,status:outcome?outcome.result.toLowerCase().replace(' ','-'):'not-run',reqs:[c.requirement],outcome:outcome});});
    }
    if(suite==='tasks'&&r)r.tasks.forEach(function(t){t.checks.forEach(function(c,i){items.push(Object.assign({},c,{id:t.id+'-'+String(i+1).padStart(2,'0'),reqs:t.reqs,taskTitle:t.title}));});});
    else if(f){items=f.results.map(function(c,i){var task=r.tasks.find(function(t){return t.id===c.taskId;});return Object.assign({},c,{id:'REG-'+String(i+1).padStart(3,'0'),reqs:task&&task.reqs||[],taskTitle:task&&task.title||'End-to-end regression'});});if(f.error)items.push({id:'REG-ERROR',name:'Regression execution',status:'failed',message:f.error,reqs:[]});}
    return items;
  }
  function stats(ctx,sys){var checks=rows(sys,'final'),passed=checks.filter(function(c){return c.status==='passed';}).length,failed=checks.filter(function(c){return c.status==='failed';}).length,cases=rows(sys,'cases').filter(function(c){return c.status==='not-run';}).length;return h`<div class="delivery-test-stats" aria-label="Test result totals"><div data-tone="passed">${ctx.ui.icon('check-circle',{size:19})}<strong>${passed}</strong><span>Passed checks</span></div><div data-tone="failed">${ctx.ui.icon('x-circle',{size:19})}<strong>${failed}</strong><span>Failed checks</span></div><div>${ctx.ui.icon('clock',{size:19})}<strong>${cases}</strong><span>Business cases awaiting UAT results</span></div></div>`;}
  function explorer(ctx){return h`<section class="delivery-result-explorer" data-result-explorer data-tour="evidence-toc"><header><div><h2>Test results</h2><p>Inspect each result, its requirement and any failure details.</p></div></header><div class="delivery-result-tools"><label>Test suite<select class="c-select" data-result-suite><option value="final">Final regression (${rows(ctx.sys,'final').length})</option><option value="tasks">Build task checks (${rows(ctx.sys,'tasks').length})</option><option value="cases">Approved business cases (${rows(ctx.sys,'cases').length})</option></select></label><label class="delivery-result-search">Search<input class="c-input" type="search" data-result-search placeholder="e.g. REQ-01"></label><label>Status<select class="c-select" data-result-status><option value="all">All results</option><option value="in-progress">In progress</option><option value="passed">Passed</option><option value="failed">Failed</option><option value="blocked">Blocked</option><option value="not-run">Not run</option></select></label></div><p class="delivery-suite-note" data-result-note></p><div class="c-table-wrap delivery-result-table" role="region" aria-label="Test results" tabindex="0"><table class="c-table"><caption class="sr-only">Individual test results</caption><thead><tr><th scope="col">Test / check</th><th scope="col">Requirement / task</th><th scope="col">Result</th><th scope="col">Duration</th><th scope="col"><span class="sr-only">Details</span></th></tr></thead><tbody data-result-placeholder></tbody></table></div><footer class="delivery-result-pagination"><span role="status" data-result-count></span><div>${ctx.ui.button({label:'Previous',size:'sm',variant:'secondary',data:{handled:'true','result-prev':'true'}})}${ctx.ui.button({label:'Next',size:'sm',variant:'secondary',data:{handled:'true','result-next':'true'}})}</div></footer></section>`;}
  function mountExplorer(ctx,root){
    root.querySelectorAll('[data-result-explorer]').forEach(function(el){
      if(el.dataset.bound)return;el.dataset.bound='true';var offset=0,size=15,suite=el.querySelector('[data-result-suite]'),filter=el.querySelector('[data-result-status]'),search=el.querySelector('[data-result-search]'),prev=el.querySelector('[data-result-prev]'),next=el.querySelector('[data-result-next]');
      var table=el.querySelector('table');
      if(A.preview&&B.sample(ctx.sys)&&B.sample(ctx.sys).phase==='failed')filter.value='failed';
      function paint(){var project=A.preview?ctx.sys:A.store.sys(ctx.sys.id),all=rows(project,suite.value),query=search.value.trim().toLowerCase(),filtered=all.map(function(c,index){return {c:c,index:index};}).filter(function(row){var c=row.c;return (filter.value==='all'||c.status===filter.value)&&(!query||[c.id,c.name,c.taskId,(c.reqs||[]).join(' '),c.message].join(' ').toLowerCase().includes(query));});var groups=B.featureGroups(project,filtered,function(row){return row.c.reqs;});
        var grouped=groups.flatMap(function(group){return group.items.map(function(row){return {row:row,group:group};});});
        offset=Math.min(offset,Math.max(0,Math.ceil(grouped.length/size)-1)*size);var end=Math.min(offset+size,filtered.length);
        var emptyTitle=all.length?'No matching results':'No results in this suite yet';
        var emptyHelp=all.length?'Clear the filters to see all results.':suite.value==='cases'?'Approved business cases will appear here.':'Results appear when checks have run.';
        suite.options[0].textContent='Final regression ('+(suite.value==='final'?all.length:rows(project,'final').length)+')';
        el.querySelector('[data-result-note]').textContent=A.preview&&suite.value!=='cases'?'Sample browser-prototype assertions. These tour snapshots are not saved execution or production evidence.':suite.value==='cases'?(all.some(function(c){return !!c.outcome;})?'Business UAT results are from uploaded sheets. They are separate from the automated checks.':'There are no recorded UAT results for this delivery. Open Business Sign-Off to upload the completed Business UAT sheet.'):suite.value==='tasks'?'Results from each Build task. Final regression reruns these checks together with the end-to-end checks.':'Actual browser-prototype assertions. The reference React/Python application, external services and production CI were not executed.';
        var pageGroups=new Map();
        grouped.slice(offset,end).forEach(function(item){if(!pageGroups.has(item.group))pageGroups.set(item.group,[]);pageGroups.get(item.group).push(item.row);});
        Array.from(table.tBodies).forEach(function(body){body.remove();});
        table.insertAdjacentHTML('beforeend',String(h`${pageGroups.size?Array.from(pageGroups,function(entry){var group=entry[0];return h`<tbody data-result-rows data-feature="${group.id}"><tr class="delivery-result-feature"><th colspan="5" scope="rowgroup">${group.title} <span>${A.util.plural(group.items.length,'result')}</span></th></tr>${entry[1].map(function(row){var c=row.c;return h`<tr><th scope="row"><code>${c.id}</code><strong>${c.name}</strong>${c.status==='failed'&&c.message?h`<span class="delivery-error">${c.message}</span>`:''}</th><td><span>${(c.reqs||[]).filter(Boolean).length?(c.reqs||[]).filter(Boolean).map(function(id){return h`<a href="${ctx.nav.href('requirements',{sys:project.id,view:'review',req:id})}">${id}</a> `;}):'Application journey'}</span><small>${c.taskId||'Business acceptance'}</small></td><td>${status(ctx,c.status)}</td><td>${duration(c.duration)}</td><td>${ctx.ui.button({label:'Details',ariaLabel:'Details for '+c.id,variant:'tertiary',size:'sm',action:'delivery-result-detail',data:{suite:suite.value,index:row.index}})}</td></tr>`;})}</tbody>`;}):h`<tbody data-result-rows><tr><td colspan="5"><div class="delivery-results-empty"><strong>${emptyTitle}</strong><p>${emptyHelp}</p>${all.length?ctx.ui.button({label:'Clear filters',variant:'secondary',size:'sm',data:{handled:'true','result-clear':'true'}}):''}</div></td></tr></tbody>`}`));
        el.querySelector('[data-result-count]').textContent=(filtered.length?offset+1:0)+'–'+end+' of '+filtered.length+' results';prev.disabled=offset===0;next.disabled=end>=filtered.length;
      }
      el.addEventListener('click',function(event){
        if(!event.target.closest('[data-result-clear]'))return;
        search.value='';filter.value='all';offset=0;paint();search.focus();
      });
      el.addEventListener('delivery-progress',paint);
      [suite,filter].forEach(function(control){control.addEventListener('change',function(){offset=0;paint();});});search.addEventListener('input',function(){offset=0;paint();});prev.addEventListener('click',function(){offset=Math.max(0,offset-size);paint();});next.addEventListener('click',function(){offset+=size;paint();});paint();
    });
  }
  function executionRecord(ctx,f){var r=B.current(ctx.sys);return h`<details class="delivery-run-record"><summary>Execution record · Build ${r.id}${f.finishedAt?' · '+new Date(f.finishedAt).toLocaleString():''}</summary><dl><div><dt>Plan</dt><dd>Version ${(B.sample(ctx.sys)||{}).plan?(B.sample(ctx.sys).plan.id):A.planModel.current(ctx.sys).id}</dd></div><div><dt>Dataset</dt><dd>Version ${(B.sample(ctx.sys)||{}).dataset?B.sample(ctx.sys).dataset.id:A.syntheticData.current(ctx.sys).id}</dd></div><div><dt>Execution scope</dt><dd>Browser prototype</dd></div><div><dt>Elapsed time</dt><dd>${f.finishedAt?duration(f.finishedAt-f.startedAt):'Running'}</dd></div><div class="delivery-source-hash"><dt>${A.preview?'Sample source reference':'Source SHA-256'}</dt><dd><code>${r.sourceHash}</code></dd></div></dl></details>`;}
  function progressText(checks){
    if(!checks.length)return 'Preparing the test results.';
    var completed=checks.filter(function(c){return c.status!=='in-progress';}).length;
    return completed+' of '+checks.length+' checks complete.';
  }
  function finalActions(ctx){
    var f=record(ctx.sys);
    return B.complete(ctx.sys)&&f&&f.status!=='running'?ctx.ui.button({label:B.finalPassed(ctx.sys)?'Run tests again':'Retry final tests',action:'delivery-final-run',variant:'secondary',icon:'refresh',disabled:A.preview}):'';
  }
  function evidenceActions(ctx){
    var f=record(ctx.sys);
    return h`${ctx.ui.button({label:'Back to application testing',href:ctx.nav.href('test',{sys:ctx.sys.id,view:'final'}),variant:'secondary'})}${f&&f.status!=='running'?ctx.ui.button({label:'Export evidence',action:'delivery-evidence-download',variant:'secondary',icon:'download',disabled:A.preview}):''}`;
  }
  function handoverActions(ctx){
    return E.handoverAvailable(ctx.sys)?ctx.ui.button({label:'Download complete ZIP',action:'delivery-zip-download',variant:'secondary',icon:'download',disabled:A.preview,disabledReason:A.preview?'Open saved work to export approved artifacts.':null}):'';
  }
  function final(ctx){
    var f=record(ctx.sys),ready=B.complete(ctx.sys),running=!f||f.status==='running',pass=B.finalPassed(ctx.sys);
    var title=running?'Testing in progress':pass?'Final prototype tests passed':'Tests need attention';
    var summary=running?progressText(f?f.results:[]):pass?f.results.length+' of '+f.results.length+' checks passed.':f.error||'Review the failed checks below, fix the affected task and retry.';
    var approved=pass&&!A.preview&&ctx.sys.gates.uatRelease.status==='approved';
    return h`<div class="delivery-page delivery-testing">${sampleNote()}${guard(ctx)}${ready?h`
      <section class="delivery-test-banner" data-tour="final-testing" data-state="${running?'running':pass?'passed':'failed'}" role="status">
        <span class="delivery-test-banner-icon">${running?ctx.ui.spinner():ctx.ui.icon(pass?'check-circle':'x-circle',{size:24})}</span>
        <div><h2>${title}</h2><p data-test-progress>${summary}</p></div>
        ${pass?ctx.ui.button({label:'Export evidence',action:'delivery-evidence-download',variant:'primary',icon:'download',disabled:A.preview,disabledReason:A.preview?'Open saved work to export test evidence.':null}):''}
      </section>
      ${stats(ctx,ctx.sys)}${explorer(ctx)}
      <footer class="delivery-decision c-review-footer" data-tour="test-review">${approved?h`<strong>Final test evidence approved</strong>`:ctx.ui.button({label:'Approve',action:'delivery-evidence-approve',variant:'approve',disabled:!pass||A.preview,disabledReason:!pass?'All tests must pass before approval.':A.preview?'This tour is read-only.':null})}</footer>`:''}</div>`;
  }
  A.bus.on('delivery:test-progress',function(id){
    var root=document.querySelector('.delivery-testing'),ctx=A.ctx();
    if(!root||!ctx.sys||ctx.sys.id!==id)return;
    var f=record(ctx.sys),summary=root.querySelector('[data-test-progress]');
    if(!summary||!f)return;
    summary.textContent=progressText(f.results);
    ['passed','failed'].forEach(function(state){
      root.querySelector('[data-tone="'+state+'"] strong').textContent=f.results.filter(function(c){return c.status===state;}).length;
    });
    root.querySelector('[data-result-explorer]').dispatchEvent(new Event('delivery-progress'));
  });
  function evidence(ctx){var f=record(ctx.sys),ready=A.prototypeApprovalsOpen?!!f&&f.status!=='running':B.finalPassed(ctx.sys),approved=!A.preview&&ready&&ctx.sys.gates.uatRelease.status==='approved';return h`<div class="delivery-page">${sampleNote()}${!f||f.status==='running'?guard(ctx)||h`<section class="delivery-empty"><h2>${f?'Final tests are running':'Preparing test evidence'}</h2><p>Results become available when application testing finishes.</p>${ctx.ui.button({label:'Open application testing',href:ctx.nav.href('test',{sys:ctx.sys.id,view:'final'}),variant:'primary'})}</section>`:h`${stats(ctx,ctx.sys)}${explorer(ctx)}${executionRecord(ctx,f)}<div class="delivery-execution-scope"><span>Reference application & production CI ${status(ctx,'not-run')}</span><span>Business UAT ${A.uatResponses.recorded(ctx.sys).size?ctx.ui.tag({label:'Responses recorded'}):status(ctx,'not-run')}</span></div>${!ready?h`<footer class="delivery-next">${ctx.ui.button({label:'Retry final tests',action:'delivery-final-run',variant:'primary',disabled:A.preview,disabledReason:A.preview?'Execution is illustrated in this read-only tour.':null})}</footer>`:!approved?h`<footer class="delivery-decision c-review-footer" data-tour="test-review">${ctx.ui.button({label:'Request changes',action:'delivery-evidence-changes',variant:'secondary'})}${ctx.ui.button({label:'Approve',action:'delivery-evidence-approve',variant:'approve',disabled:A.preview,disabledReason:A.preview?'This tour is read-only. Approve evidence in saved work.':null})}</footer>`:h`<p class="delivery-approved">Final test evidence approved</p>`}`}</div>`;}
  var artifacts=[
    ['code','code','Prototype code and reference application','ZIP'],
    ['documents','file-text','Project documents','ZIP'],
    ['data','database','Approved test data','Excel'],
    ['evidence','check-circle','Test evidence','Excel'],
    ['prototype','grid','Interactive prototype','ZIP']
  ];
  function handover(ctx){
    var ready=E.handoverAvailable(ctx.sys) && (A.preview || ctx.sys.gates.uatRelease.status==='approved');
    var items=artifacts.filter(function(item){return A.tour.allowsArtifact(item[0],ctx);});
    return h`<div class="delivery-page uat-responses-page">
      ${sampleNote()}
      ${!ready?h`<section class="delivery-empty"><h2>Approve application testing first</h2>
        <p>The Business UAT sheet and handover files will be available after approval.</p>
        ${ctx.ui.button({label:'Review application testing',href:ctx.nav.href('test',{sys:ctx.sys.id,view:'final'}),variant:'primary'})}</section>`:''}
      ${uat.render(ctx,ready)}
      ${ready?h`<details class="handover-files" ${A.preview?A.util.raw('open'):''}>
        <summary>Handover files</summary>
        <ul>${items.map(function(item){return h`<li data-tour="handover-${item[0]}">
          <span>${ctx.ui.icon(item[1],{size:18})}${item[2]}</span>
          <div>${ctx.ui.button({label:'Preview',ariaLabel:'Preview '+item[2],icon:'eye',action:'delivery-artifact-preview',data:{kind:item[0]},variant:'secondary',size:'sm'})}
          ${ctx.ui.button({label:(A.preview?'Download sample ':'Download ')+item[3],ariaLabel:'Download '+item[2],action:'delivery-artifact-download',data:{kind:item[0]},variant:'tertiary',size:'sm',icon:'download'})}</div>
        </li>`;})}</ul>
        ${handoverActions(ctx)}
      </details>`:''}
      ${ready?uat.decision(ctx):''}
    </div>`;
  }
  function mount(ctx,root){
    mountExplorer(ctx,root);
    var f=record(ctx.sys);if(ctx.view!=='final'||A.preview||!ctx.user||!B.complete(ctx.sys)||B.active(ctx.sys)||f&&f.status!=='running'||scheduled===ctx.sys.id)return;
    scheduled=ctx.sys.id;setTimeout(function(){scheduled=null;var live=A.ctx(),current=record(live.sys);if(live.pageKey==='test'&&live.view==='final'&&live.sys.id===ctx.sys.id&&!B.active(live.sys)&&B.complete(live.sys)&&(!current||current.status==='running'))runFinal(live);},0);
  }
  async function runFinal(ctx){if(A.preview)return;var result=await B.final(ctx.sys);if(!result.ok)ctx.ui.toast({tone:'warning',text:result.reason});}
  function detail(ctx,el){var c=rows(ctx.sys,el.dataset.suite)[Number(el.dataset.index)];if(!c)return;ctx.ui.modal.open({title:c.name,description:c.id+' · '+(el.dataset.suite==='cases'?'Approved business case':'Prototype check'),size:'lg',secondary:'Close',body:h`<div class="delivery-result-detail" tabindex="0" role="region" aria-label="Test result details">${status(ctx,c.status)}<dl><div><dt>Requirement</dt><dd>${(c.reqs||[]).join(', ')||'Application journey'}</dd></div>${c.taskId?h`<div><dt>Task</dt><dd>${c.taskId} · ${c.taskTitle}</dd></div>`:''}<div><dt>Duration</dt><dd>${duration(c.duration)}</dd></div></dl>${el.dataset.suite==='cases'?h`<p>${c.outcome?'This result was recorded in an uploaded Business UAT sheet.':'No UAT result is recorded for this case.'}</p>${[['Preconditions',c.preconditions],['Steps',c.steps],['Inputs',c.inputs],['Expected result',c.expected]].concat(c.outcome?[['Actual result',c.outcome.actual],['Notes',c.outcome.notes],['Tester',c.outcome.tester],['Test date',c.outcome.testedAt]]:[]).map(function(item){return h`<section><h3>${item[0]}</h3><p>${item[1]||'—'}</p></section>`;})}`:h`<section><h3>${c.status==='failed'?'Failure details':'Result'}</h3><p class="${c.status==='failed'?'delivery-error':''}">${c.message||(c.status==='passed'?'The executable assertion completed successfully.':c.status==='in-progress'?'This check is in progress.':'No result was recorded.')}</p></section><p class="delivery-suite-note">Executed against the browser-prototype runtime. This result does not attest to production CI or business UAT.</p>`}</div>`});}
  function preview(ctx,kind){
    if(!A.tour.allowsArtifact(kind,ctx))return;
    if(!E.handoverAvailable(ctx.sys))return;
    if(kind==='code')return A.deliveryCode.open(ctx);
    if(kind==='evidence')return ctx.ui.modal.open({title:'Test evidence',size:'lg',width:1100,secondary:'Close',className:A.preview?'delivery-preview-modal is-tour-preview':'delivery-preview-modal',body:h`${stats(ctx,ctx.sys)}${explorer(ctx)}${executionRecord(ctx,record(ctx.sys))}`,onOpen:function(el){mountExplorer(ctx,el);}});
    if(kind==='prototype'){var version=ctx.sys.interactivePrototype&&ctx.sys.interactivePrototype.version||A.design.latest(ctx.sys)||1,source=ctx.nav.href('prototype',{sys:ctx.sys.id,v:version,embed:'1',tour:null,tourId:null,track:A.tour.audience(ctx),demo:null,experience:'template'});return ctx.ui.modal.open({title:'Interactive prototype',description:ctx.sys.name+' · Approved prototype v'+version,size:'lg',width:1250,className:'delivery-preview-modal delivery-prototype-preview'+(A.preview?' is-tour-preview':''),secondary:'Close',footer:h`<a class="c-btn c-btn--secondary" href="${source}" target="_blank" rel="noopener">Open in new tab</a>`,body:h`<iframe src="${source}" title="Handover interactive prototype"></iframe>`});}
    if(kind==='documents'){
      var files=E.documents(ctx.sys),paths=Object.keys(files);
      return ctx.ui.modal.open({
        title:'Project documents',size:'lg',width:1050,secondary:'Close',className:A.preview?'delivery-preview-modal is-tour-preview':'delivery-preview-modal',
        body:h`<label class="delivery-preview-picker">Document<select class="c-select" data-preview-document>${paths.map(function(path){return h`<option value="${path}">${files[path].title}</option>`;})}</select></label><pre class="delivery-document-preview" tabindex="0" role="region" aria-label="Document content" data-preview-content></pre><img data-preview-diagram alt="" hidden>`,
        footer:ctx.ui.button({label:A.preview?'Download sample document':'Download document',icon:'download',variant:'secondary',data:{handled:'true','download-document':'true'}}),
        onOpen:function(el){
          var picker=el.querySelector('[data-preview-document]'),content=el.querySelector('[data-preview-content]');
          picker.value='documents/requirements.md';
          var diagram=el.querySelector('[data-preview-diagram]');
          function show(){
            var file=files[picker.value],svg=file.type==='image/svg+xml';
            content.hidden=svg;diagram.hidden=!svg;
            if(svg){diagram.alt=file.title;diagram.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(file.content);}
            else content.textContent=file.content;
          }
          picker.addEventListener('change',show);show();
          el.querySelector('[data-download-document]').addEventListener('click',function(){
            var path=picker.value;
            E.download((A.preview?'sample-':'')+path.split('/').pop(),files[path].content,files[path].type);
          });
        }
      });
    }
    var uat=kind==='uat',v=A.preview?B.sample(ctx.sys).dataset:A.syntheticData.current(ctx.sys),schema=A.syntheticData.schema(ctx.sys),tables=uat?[{id:'uat',label:'Business UAT',fields:['testCase','requirement','scenario','preconditions','steps','inputs','expected','actual','result','tester','testedAt','notes'].map(function(id){return {id:id};})}]:schema.tables,values=uat?{uat:A.workflow.businessUat(ctx.sys)}:v.tables;
    return ctx.ui.modal.open({title:uat?'Business UAT sheet':'Approved test data',description:uat?'Download the sheet and enter your results for each test case.':'Dataset v'+v.id+' · Exact records used by the prototype checks.',size:'lg',width:1200,className:A.preview?'delivery-preview-modal is-tour-preview':'delivery-preview-modal',secondary:'Close',body:h`<label class="delivery-preview-picker">${uat?'Sheet':'ER table'}<select class="c-select" data-preview-table>${tables.map(function(t){return h`<option value="${t.id}">${t.label} (${(values[t.id]||[]).length} records)</option>`;})}</select></label><div class="c-table-wrap delivery-preview-table" tabindex="0" role="region" aria-label="${uat?'Business UAT sheet':'Approved dataset'}"><table class="c-table" data-preview-grid></table></div><footer class="delivery-result-pagination"><span role="status" data-preview-count></span><div><button type="button" class="c-btn c-btn--secondary c-btn--sm" data-handled="true" data-preview-prev>Previous</button><button type="button" class="c-btn c-btn--secondary c-btn--sm" data-handled="true" data-preview-next>Next</button></div></footer>`,onOpen:function(el){var picker=el.querySelector('[data-preview-table]'),offset=0;function paint(){var t=tables.find(function(t){return t.id===picker.value;}),data=values[t.id]||[],end=Math.min(offset+10,data.length);el.querySelector('[data-preview-grid]').innerHTML=String(h`<caption class="sr-only">${t.label}</caption><thead><tr><th scope="col">Row</th>${t.fields.map(function(f){return h`<th scope="col">${f.id}</th>`;})}</tr></thead><tbody>${data.slice(offset,end).map(function(row,i){return h`<tr><th scope="row">${offset+i+1}</th>${t.fields.map(function(f){var value=row[f.id];return h`<td>${value==null||value===''?'—':typeof value==='object'?JSON.stringify(value):String(value)}</td>`;})}</tr>`;})}</tbody>`);el.querySelector('[data-preview-count]').textContent=(data.length?offset+1:0)+'–'+end+' of '+data.length+' records';el.querySelector('[data-preview-prev]').disabled=offset===0;el.querySelector('[data-preview-next]').disabled=end>=data.length;}picker.addEventListener('change',function(){offset=0;paint();});el.querySelector('[data-preview-prev]').addEventListener('click',function(){offset=Math.max(0,offset-10);paint();});el.querySelector('[data-preview-next]').addEventListener('click',function(){offset+=10;paint();});paint();}});
  }
  async function downloadArtifact(ctx,el){
    var kind=el.dataset.kind,sys=ctx.sys;
    if(!(kind==='uat'||artifacts.some(function(item){return item[0]===kind;}))||!A.tour.allowsArtifact(kind,ctx)||!E.handoverAvailable(sys))return;
    var demo=B.sample(sys),prefix=demo?'sample-':'';
    try{
      if(kind==='code'||kind==='prototype'){
        ctx.ui.toast({tone:'info',text:'Preparing the ZIP file...'});
        E.download(prefix+sys.id+'-'+kind+'.zip',await E.zip(sys,kind));
      }else if(kind==='uat'){
        E.download(prefix+'business-uat.csv',E.uatCSV(A.workflow.businessUat(sys)),'text/csv;charset=utf-8');
      }else if(kind==='evidence'){
        downloadEvidence(ctx);
      }else if(kind==='data'){
        var dataset=demo?demo.dataset:A.syntheticData.current(sys);
        E.download(prefix+'test-data.xlsx',E.dataWorkbook(sys,dataset),E.excelType);
      }else{
        E.download(prefix+'project-documents.zip',await E.documentZip(sys));
      }
    }catch(error){ctx.ui.toast({tone:'warning',text:error.message});}
  }
  function downloadEvidence(ctx){
    var f=record(ctx.sys);if(!f||f.status==='running')return;
    try{E.download((A.preview?'sample-':'')+'test-evidence.xlsx',E.evidenceWorkbook(ctx.sys),E.excelType);}
    catch(error){ctx.ui.toast({tone:'warning',text:error.message});}
  }
  var actions={
    'delivery-final-run':runFinal,
    'delivery-result-detail':detail,
    'delivery-artifact-preview':function(ctx,el){return preview(ctx,el.dataset.kind);},
    'delivery-evidence-changes':function(ctx){ctx.ui.requestChangesSheet(ctx,'uatRelease',{stage:'test',topic:'Final application test evidence',version:(B.current(ctx.sys)||{}).id});},
    'delivery-evidence-approve':function(ctx){
      if(A.preview||!ctx.user)return;
      var result;
      A.store.commit('Approve actual prototype evidence',function(st){result=B.approveEvidence(st.systems[ctx.sys.id],ctx.user.id);});
      ctx.ui.toast({tone:result.ok?'success':'warning',text:result.ok?'Evidence approved.':result.reason});
      if(result.ok)ctx.ui.finishApproval(ctx,'uatRelease');else ctx.rerender();
    },
    'delivery-code-open':function(ctx){return A.deliveryCode.open(ctx);},
    'delivery-evidence-download':function(ctx){if(!A.preview)downloadEvidence(ctx);},
    'delivery-artifact-download':downloadArtifact,
    'delivery-zip-download':async function(ctx){if(A.preview)return;ctx.ui.toast({tone:'info',text:'Preparing the complete artifact ZIP…'});try{var blob=await E.zip(ctx.sys);E.download(ctx.sys.id+'-handover.zip',blob);}catch(error){ctx.ui.toast({tone:'warning',text:error.message});}}
  };
  var uat=A.uatResponsesView;
  A.page('test',{
    // Application testing and Business Sign-Off belong to separate lifecycle groups.
    stage:'test',requiresSystem:true,tabs:false,header:false,compactHead:false,coach:false,
    views:{
      final:{
        stageDescription:function(){return 'Once Build passes, AIAE runs automated checks on the lead workflows in the prototype. Review the results before handover.';},
        stageIntroTour:'test-page-intro',headerActions:finalActions,render:final,mount:mount,update:mount,
        status:function(ctx){return B.finalPassed(ctx.sys)?'done':'current';}
      },
      evidence:{
        tab:false,tabParent:'final',
        stageDescription:function(){return 'See exactly what passed, what failed and what has not been run.';},
        stageIntroTour:'test-page-intro',headerActions:evidenceActions,render:evidence,mount:mount,update:mount,
        status:function(ctx){return B.finalPassed(ctx.sys)&&ctx.sys.gates.uatRelease.status==='approved'?'done':'available';}
      },
      handover:{
        stageDescription:function(){return 'Complete business acceptance testing, review the results and sign off on this delivery.';},
        stageIntroTour:'test-page-intro',render:handover,stageLock:false,
        status:function(ctx){return A.workflow.currentHandoverApproval(ctx.sys)?'done':'available';}
      }
    },
    defaultView:function(){return 'final';},actions:Object.assign(actions,uat.actions),forms:uat.forms
  });
})();
