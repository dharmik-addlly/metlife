(function () {
  'use strict';
  var A=window.AIAE, shared=A.testCasesView, R=A.requirementsModel, h=A.util.html;
  var view={project:null,search:'',requirement:'',type:'',page:1,version:null,routeReq:null}, pageSize=12;
  function icon(name,size) { return A.ui.icon(name,{size:size||16}); }
  function selected(ctx) {
    var cases=ctx.sys.requirements&&ctx.sys.requirements.cases||{},versions=cases.versions||[],latest=R.latestCaseVersion(ctx.sys);
    var version=versions.find(function(v){return v.number===view.version;})||latest;
    if(!version&&A.preview)version={number:1,groups:R.draftCaseGroups(ctx.sys),reference:true};
    var approval=version&&cases.approvals&&cases.approvals[version.number];
    return {version:version,latest:latest,versions:versions,groups:approval?approval.groups:version&&version.groups||[],approval:approval};
  }
  function rowsOf(data) {
    var rows=[];
    data.groups.forEach(function(req){(req.scenarios||[]).forEach(function(scenario){(scenario.cases||[]).forEach(function(item){rows.push(Object.assign({},item,{reqId:req.reqId,reqTitle:req.reqTitle,scenarioTitle:scenario.title}));});});});
    return rows;
  }
  function filtered(rows) {
    var query=view.search.trim().toLowerCase();
    return rows.filter(function(item){return (!view.requirement||item.reqId===view.requirement)&&(!view.type||item.caseType===view.type)&&(!query||[item.testId,item.title,item.reqId,item.reqTitle,item.scenarioTitle,item.inputs,item.expected].join(' ').toLowerCase().includes(query));});
  }
  function results(ctx) {
    var items=filtered(rowsOf(selected(ctx))),pages=Math.max(1,Math.ceil(items.length/pageSize));
    view.page=Math.max(1,Math.min(view.page,pages));
    var start=(view.page-1)*pageSize,visible=items.slice(start,start+pageSize);
    return h`<div class="cases-list" data-tour="cases-list" aria-label="Test cases">
      <div class="cases-list-heading" aria-hidden="true"><span>Test case</span><span>Requirement</span><span>Type</span><span></span></div>
      ${visible.map(function(item){return h`<button type="button" class="cases-row" data-action="cases-open-view" data-case="${item.testId}" aria-label="${item.testId}: ${item.scenarioTitle} — ${item.title}"><span class="cases-row-main"><span class="cases-row-id">${item.testId}</span><strong>${item.scenarioTitle}</strong><span class="cases-row-scenario">${item.title}</span></span><span class="cases-row-requirement" title="${item.reqTitle}">${item.reqId}</span><span class="cases-type" data-type="${item.caseType}">${item.caseLabel||item.caseType}</span>${icon('chevron-right',16)}</button>`;})}
      ${!visible.length?h`<div class="cases-empty">${icon('search',26)}<h3>No matching test cases</h3><p>Try another search or clear your filters.</p>${A.ui.button({label:'Clear filters',action:'cases-clear-filter',variant:'secondary',size:'sm'})}</div>`:''}
    </div><footer class="cases-pagination"><span role="status" aria-live="polite">${items.length?start+1:0}–${Math.min(start+pageSize,items.length)} of ${items.length} cases</span><div>${A.ui.button({label:'Previous',action:'cases-page-view',data:{page:view.page-1},variant:'tertiary',size:'sm',disabled:view.page===1,disabledReason:'First page'})}<span>Page ${view.page} of ${pages}</span>${A.ui.button({label:'Next',action:'cases-page-view',data:{page:view.page+1},variant:'tertiary',size:'sm',disabled:view.page===pages,disabledReason:'Last page'})}</div></footer>`;
  }
  function updateResults(ctx) {
    var host=document.querySelector('[data-cases-results]');
    if(host)host.innerHTML=String(results(ctx));
  }
  function loading(ctx) {
    var job=A.jobs.get(ctx.sys,'requirements.testdesign'),blocked=R.readiness(ctx.sys);
    if(job.status==='failed'||job.status==='cancelled'||blocked.length)return A.ui.errorState({title:'Test cases are not ready',body:blocked[0]||job.error||'Generation was stopped. Retry to prepare the case set.',actions:blocked.length?[]:[A.ui.button({label:'Retry generation',action:'req-cases-retry',variant:'primary'})]});
    var percent=Math.max(0,Math.min(100,Number(job.progress)||0));
    return h`<section class="cases-loading" role="status" aria-live="polite" aria-busy="true"><span class="c-spinner c-spinner--ai" aria-hidden="true"></span><div><h2>Preparing test cases</h2><p>${(job.steps&&job.steps[job.stepIndex]||{}).label||'Reading approved requirements and architecture.'}</p><progress max="100" value="${percent}" aria-label="Test case generation">${percent}%</progress></div></section>`;
  }
  function render(ctx) {
    if(view.project!==ctx.sys.id){view={project:ctx.sys.id,search:'',requirement:'',type:'',page:1,version:Number(ctx.params.caseSet)||null,routeReq:null};}
    if(view.routeReq!==(ctx.params.req||null)){view.routeReq=ctx.params.req||null;view.requirement=view.routeReq||'';view.page=1;}
    if(!A.preview&&!A.design.currentSignoff(ctx.sys))return A.ui.emptyState({boxed:true,illustration:'documents',title:'Approve Solution Design first',body:'Test Cases follow the approved Infrastructure and AI architecture.',actions:[{label:'Review Solution Design',href:ctx.nav.href('design',{sys:ctx.sys.id,view:'architecture'}),variant:'primary'}]});
    if(ctx.sim==='loading')return A.ui.skeleton({kind:'card',count:2});
    if(ctx.sim==='empty')return A.ui.emptyState({boxed:true,illustration:'documents',title:'No test cases yet',body:'Test cases are prepared from the approved requirements and architecture.'});
    if(ctx.sim==='error')return A.ui.errorState({title:'Test cases did not load',body:'Your saved case set is unchanged.',retryAction:'req-cases-retry'});
    var data=selected(ctx);
    if(!data.version)return loading(ctx);
    var items=rowsOf(data),historical=data.latest&&data.version.number!==data.latest.number,approved=R.currentCasesApproval(ctx.sys),state=A.preview?{ok:true,reasons:[]}:R.caseApprovalState(ctx.sys,null,null);
    var scenarios=data.groups.reduce(function(n,req){return n+(req.scenarios||[]).length;},0);
    return h`<section class="cases-workspace" aria-label="Test case review" data-tour="cases-page-intro">
      <header class="cases-summary"><div class="cases-totals"><span>${icon('list-check',17)}<strong>${items.length}</strong> test cases</span><span><strong>${scenarios}</strong> scenarios</span><span><strong>${data.groups.length}</strong> requirements</span></div><div class="cases-version">${data.versions.length>1?h`<label><span class="sr-only">Case-set version</span><select class="c-select" data-action="cases-version-view">${data.versions.map(function(v){return h`<option value="${v.number}"${v.number===data.version.number?A.util.raw(' selected'):''}>Version ${v.number}${v.number===data.latest.number?' · Current':''}</option>`;})}</select></label>`:h`<span>Version ${data.version.number}</span>`}<span class="cases-status${data.approval?' is-approved':''}">${historical?'Historical':data.approval?'Approved':'Draft'}</span></div></header>
      <div class="cases-browser"><div class="cases-toolbar"><label class="cases-search">${icon('search',18)}<span class="sr-only">Search test cases</span><input type="search" placeholder="Search cases, scenarios or expected results…" value="${view.search}" data-cases-search></label><label class="cases-select"><span class="sr-only">Filter by requirement</span><select class="c-select" data-action="cases-filter-view" data-filter="requirement"><option value="">All requirements</option>${data.groups.map(function(req){return h`<option value="${req.reqId}"${view.requirement===req.reqId?A.util.raw(' selected'):''}>${req.reqId} · ${req.reqTitle}</option>`;})}</select></label><label class="cases-select"><span class="sr-only">Filter by case type</span><select class="c-select" data-action="cases-filter-view" data-filter="type"><option value="">All types</option>${R.CASE_TYPES.map(function(type){return h`<option value="${type.key}"${view.type===type.key?A.util.raw(' selected'):''}>${type.label} (${items.filter(function(item){return item.caseType===type.key;}).length})</option>`;})}</select></label></div><div data-cases-results>${results(ctx)}</div></div>
      ${!approved||historical?h`<footer class="cases-approval" data-tour="cases-decision">${A.ui.button({label:'Request changes',action:'cases-request-changes',variant:'secondary'})}${A.ui.button({label:'Approve',action:'cases-approve-version',variant:'approve',data:{version:data.version.number},disabled:!ctx.user||!!historical||!state.ok,disabledReason:!ctx.user?'Sign in to approve.':historical?'Select the current version to approve.':state.reasons[0]})}</footer>`:''}
    </section>`;
  }
  function openCase(ctx,id) {
    var data=selected(ctx),item=rowsOf(data).find(function(row){return row.testId===id;});if(!item)return;
    A.ui.sheet.open({title:item.scenarioTitle+' — '+item.title,description:item.testId+' · Version '+data.version.number,width:760,primary:'Close',body:h`<article class="test-case-detail"><div class="test-case-detail-meta"><a href="${ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:item.reqId})}">${item.reqId} · ${item.reqTitle}</a><span class="cases-type" data-type="${item.caseType}">${item.caseLabel||item.caseType}</span></div><section><h3>Preconditions</h3><p>${item.preconditions||'Not specified in this version.'}</p></section><section><h3>Inputs</h3><p>${item.inputs||'Not specified in this version.'}</p></section><section><h3>Test steps</h3>${item.steps&&item.steps.length?h`<ol>${item.steps.map(function(step){return h`<li>${step}</li>`;})}</ol>`:h`<p>No action steps recorded for this version.</p>`}</section><section class="test-case-expected"><h3>${icon('check-circle',17)} Expected result</h3><p>${item.expected||'Not specified in this version.'}</p></section>${(item.sourceRefs||[]).length||(item.testDataRefs||[]).length||(item.uatRefs||[]).length?h`<details class="test-case-references"><summary>References</summary><dl>${(item.sourceRefs||[]).length?h`<div><dt>Sources</dt><dd>${item.sourceRefs.join(', ')}</dd></div>`:''}${(item.testDataRefs||[]).length?h`<div><dt>Test data</dt><dd>${item.testDataRefs.join(', ')}</dd></div>`:''}${(item.uatRefs||[]).length?h`<div><dt>UAT references</dt><dd>${item.uatRefs.join(', ')}</dd></div>`:''}</dl></details>`:''}</article>`});
  }
  function mount(ctx,el) {
    var hadVersion=!!R.latestCaseVersion(ctx.sys);
    shared.mount(Object.assign({},ctx,{params:Object.assign({},ctx.params,{req:null})}),el);
    // An instant job can finish during boot, while store-driven redraws are suppressed.
    if(!hadVersion&&R.latestCaseVersion(ctx.sys))setTimeout(function(){if(A.ctx().pageKey==='cases'&&A.ctx().sys.id===ctx.sys.id)A.rerender();},0);
    var search=el.querySelector('[data-cases-search]');
    if(search)search.oninput=function(){view.search=search.value;view.page=1;updateResults(A.ctx());};
  }
  var actions=Object.assign({},shared.actions,{
    'cases-open-view':function(ctx,el){openCase(ctx,el.dataset.case);},
    'cases-filter-view':function(ctx,el){view[el.dataset.filter]=el.value;view.page=1;updateResults(ctx);},
    'cases-page-view':function(ctx,el){view.page=Number(el.dataset.page);updateResults(ctx);},
    'cases-clear-filter':function(ctx){view.search='';view.requirement='';view.type='';view.page=1;ctx.rerender();},
    'cases-version-view':function(ctx,el){view.version=Number(el.value);view.page=1;ctx.rerender();},
    'cases-request-changes':function(ctx){var data=selected(ctx);A.ui.requestChangesSheet(ctx,'testCases',{topic:'Test cases',version:data.version&&data.version.number,href:ctx.nav.href('cases',{sys:ctx.sys.id,view:'cases',caseSet:data.version&&data.version.number})});},
    'cases-approve-version':function(ctx,el){var data=selected(ctx);if(A.preview){A.ui.advanceAfterApproval(ctx,'cases');return;}if(data.latest&&data.version.number===data.latest.number&&Number(el.dataset.version)===data.latest.number)return A.ui.approveVersion(ctx,'testCases',data.latest.number);}
  });
  A.page('cases',{stage:'cases',requiresSystem:true,coach:false,views:{cases:{title:function(){return 'Test cases';},subtitle:function(){return 'Review the scenarios, test steps and expected results.';},status:shared.status,render:render,mount:mount,update:mount}},defaultView:function(){return 'cases';},actions:actions,forms:shared.forms,onLeave:function(){shared.onLeave();view.project=null;}});
})();
