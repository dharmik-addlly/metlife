(function () {
  'use strict';
  var A=window.AIAE, shared=A.testCasesView, R=A.requirementsModel, h=A.util.html;
  var view = {}, expanded = new Set(), featureStates = new Map(), sampleDraft = null;
  function icon(name,size) { return A.ui.icon(name,{size:size||16}); }
  function selected(ctx) {
    var cases=ctx.sys.requirements&&ctx.sys.requirements.cases||{},versions=cases.versions||[],latest=R.latestCaseVersion(ctx.sys);
    var number = view.project === ctx.sys.id ? view.version : Number(ctx.params.caseSet);
    var version=versions.find(function(v){return v.number===number;})||latest;
    if(!version&&A.preview)version={number:1,groups:R.draftCaseGroups(ctx.sys),reference:true};
    var approval=version&&cases.approvals&&cases.approvals[version.number];
    if(A.preview && sampleDraft && version && sampleDraft.version === version.number && sampleDraft.latest === (latest && latest.number)) {
      return {version:version,latest:latest,versions:versions,groups:sampleDraft.groups,approval:null};
    }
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
  function row(item, editable) {
    var id = item.testId, open = expanded.has(id);
    return h`<div class="cases-entry"><div class="cases-entry-head">
      <button type="button" class="cases-row" data-action="cases-open-view" data-case="${id}" aria-expanded="${String(open)}" aria-controls="case-panel-${id}">
        <span class="cases-row-main"><span class="cases-row-id">${id}</span><strong>${item.scenarioTitle}</strong><span class="cases-row-scenario">${item.title}</span></span>
        <span class="cases-row-requirement" title="${item.reqTitle}">${item.reqId}</span><span class="cases-type" data-type="${item.caseType}">${item.caseLabel||item.caseType}</span>${icon('chevron-right',16)}
      </button>
      <div class="cases-row-actions">${A.ui.button({label:'View details', action:'cases-detail-open', data:{case:id}, ariaLabel:'View details for '+id, variant:'secondary', size:'sm'})}
        ${A.ui.button({label:'Delete', action:'cases-delete-open', data:{case:id}, ariaLabel:'Delete '+id, variant:'tertiary', size:'sm', disabled:!editable, disabledReason:'Select the current version to delete this case.'})}</div></div>
      <div id="case-panel-${id}" class="cases-panel"${A.util.raw(open?'':' inert')}><div class="cases-panel-inner">${open?caseDetails(item):''}</div></div></div>`;
  }
  function featureExpanded(id) {
    return featureStates.has(id) ? featureStates.get(id) : !!(view.search.trim() || view.requirement || view.type);
  }
  function setFeatureExpanded(heading, open) {
    featureStates.set(heading.dataset.feature,open);
    heading.setAttribute('aria-expanded',String(open));
    document.getElementById(heading.getAttribute('aria-controls')).hidden=!open;
  }
  function results(ctx) {
    var data=selected(ctx), items=filtered(rowsOf(data)), editable=!data.latest||data.version.number===data.latest.number;
    var features=new Map();
    items.forEach(function(item){
      if(!features.has(item.reqId))features.set(item.reqId,[]);
      features.get(item.reqId).push(item);
    });
    var all=items.length>0 && items.every(function(item){return featureExpanded(item.reqId)&&expanded.has(item.testId);});
    return h`<div class="cases-list" data-tour="cases-list" aria-label="Test cases">
      <div class="cases-expand-bar"><span role="status">${items.length} ${items.length===1?'case':'cases'}</span>
        ${items.length?A.ui.button({label:all?'Collapse all':'Expand all',action:'cases-toggle-all',variant:'secondary',size:'sm'}):''}</div>
      <div class="cases-entry-head cases-columns" aria-hidden="true"><div class="cases-list-heading"><span>Test case</span><span>Requirement</span><span>Type</span><span></span></div><span>Actions</span></div>
      ${Array.from(features,function(entry){
        var id=entry[0], cases=entry[1], titleId='cases-feature-'+id, panelId='cases-feature-panel-'+id;
        var open=featureExpanded(id);
        return h`<section class="cases-feature" data-feature="${id}" aria-labelledby="${titleId}">
          <h3 class="cases-feature-heading"><button type="button" id="${titleId}" data-action="cases-toggle-feature" data-feature="${id}"
            aria-expanded="${String(open)}" aria-controls="${panelId}">
            <span class="cases-feature-title">${cases[0].reqTitle || id}</span>
            <span class="cases-feature-count">${A.util.plural(cases.length,'case')}</span>
            ${icon('chevron-right')}
          </button></h3>
          <div id="${panelId}"${A.util.raw(open?'':' hidden')}>
            ${cases.map(function(item){return row(item,editable);})}
          </div>
        </section>`;
      })}
      ${!items.length?h`<div class="cases-empty">${icon('search',26)}<h3>No matching test cases</h3><p>Try another search or clear your filters.</p>${A.ui.button({label:'Clear filters',action:'cases-clear-filter',variant:'secondary',size:'sm'})}</div>`:''}
    </div>`;
  }
  function updateResults(ctx) {
    var host=document.querySelector('[data-cases-results]');
    if(!host)return;
    host.innerHTML=String(results(ctx));
  }
  function setExpanded(item,open) {
    var panel=document.getElementById('case-panel-'+item.testId);
    if(!panel || expanded.has(item.testId)===open)return;
    var body=panel.firstElementChild;
    if(open){
      expanded.add(item.testId);
      if(!body.firstElementChild)body.innerHTML=String(caseDetails(item));
    }else expanded.delete(item.testId);
    panel.closest('.cases-entry').querySelector('.cases-row').setAttribute('aria-expanded',String(open));
    panel.inert=!open;
  }
  function updateExpandAll() {
    var host=document.querySelector('[data-cases-results]');
    var label=host.querySelector('[data-action=cases-toggle-all] .c-btn__label');
    if(label)label.textContent=host.querySelector('.cases-row[aria-expanded="false"],[data-action="cases-toggle-feature"][aria-expanded="false"]')?'Expand all':'Collapse all';
  }
  function loading(ctx) {
    var job=A.jobs.get(ctx.sys,'requirements.testdesign'),blocked=R.readiness(ctx.sys);
    if(job.status==='failed'||job.status==='cancelled'||blocked.length)return A.ui.errorState({title:'Test cases are not ready',body:blocked[0]||job.error||'Generation was stopped. Retry to prepare the case set.',actions:blocked.length?[]:[A.ui.button({label:'Retry generation',action:'req-cases-retry',variant:'primary'})]});
    var percent=Math.max(0,Math.min(100,Number(job.progress)||0));
    return h`<section class="cases-loading" role="status" aria-live="polite" aria-busy="true"><span class="c-spinner c-spinner--ai" aria-hidden="true"></span><div><h2>Preparing test cases</h2><p>${(job.steps&&job.steps[job.stepIndex]||{}).label||'Reading approved requirements and architecture.'}</p><progress max="100" value="${percent}" aria-label="Test case generation">${percent}%</progress></div></section>`;
  }
  function render(ctx) {
    if(view.project!==ctx.sys.id){expanded.clear();featureStates.clear();sampleDraft=null;view={project:ctx.sys.id,search:'',requirement:'',type:'',version:Number(ctx.params.caseSet)||null,routeReq:null};}
    if(view.routeReq!==(ctx.params.req||null)){view.routeReq=ctx.params.req||null;view.requirement=view.routeReq||'';featureStates.clear();}
    if(!A.preview&&!A.design.currentSignoff(ctx.sys))return A.ui.emptyState({boxed:true,illustration:'documents',title:'Approve Solution Design first',body:'Test Cases follow the approved Infrastructure and AI architecture.',actions:[{label:'Review Solution Design',href:ctx.nav.href('design',{sys:ctx.sys.id,view:'architecture'}),variant:'primary'}]});
    if(ctx.sim==='loading')return A.ui.skeleton({kind:'card',count:2});
    if(ctx.sim==='empty')return A.ui.emptyState({boxed:true,illustration:'documents',title:'No test cases yet',body:'Test cases are prepared from the approved requirements and architecture.'});
    if(ctx.sim==='error')return A.ui.errorState({title:'Test cases did not load',body:'Your saved case set is unchanged.',retryAction:'req-cases-retry'});
    var data=selected(ctx);
    if(!data.version)return loading(ctx);
    var items=rowsOf(data),historical=data.latest&&data.version.number!==data.latest.number,approved=R.currentCasesApproval(ctx.sys),state=A.preview?{ok:true,reasons:[]}:R.caseApprovalState(ctx.sys,null,null);
    var scenarios=data.groups.reduce(function(n,req){return n+(req.scenarios||[]).length;},0);
    return h`<section class="cases-workspace" aria-label="Test case review" data-tour="cases-page-intro">
      <header class="cases-summary"><div class="cases-totals"><span>${icon('list-check',17)}<strong>${items.length}</strong> test cases</span><span><strong>${scenarios}</strong> scenarios</span><span><strong>${data.groups.length}</strong> requirements</span></div><div class="cases-version"><span class="cases-status${data.approval?' is-approved':''}">${historical?'Historical':data.approval?'Approved':'Draft'}</span></div></header>
      <div class="cases-browser"><div class="cases-toolbar"><label class="cases-search">${icon('search',18)}<span class="sr-only">Search test cases</span><input type="search" placeholder="e.g. withdrawn consent" value="${view.search}" data-cases-search></label><label class="cases-select"><span class="sr-only">Filter by requirement</span><select class="c-select" data-action="cases-filter-view" data-filter="requirement"><option value="">All requirements</option>${data.groups.map(function(req){return h`<option value="${req.reqId}"${view.requirement===req.reqId?A.util.raw(' selected'):''}>${req.reqId} · ${req.reqTitle}</option>`;})}</select></label><label class="cases-select"><span class="sr-only">Filter by case type</span><select class="c-select" data-action="cases-filter-view" data-filter="type"><option value="">All types</option>${R.CASE_TYPES.map(function(type){return h`<option value="${type.key}"${view.type===type.key?A.util.raw(' selected'):''}>${type.label} (${items.filter(function(item){return item.caseType===type.key;}).length})</option>`;})}</select></label></div><div data-cases-results>${results(ctx)}</div></div>
      ${!approved&&!historical?h`<footer class="cases-approval c-review-footer" data-tour="cases-decision">${A.ui.button({label:'Request changes',action:'cases-request-changes',variant:'secondary'})}${A.ui.button({label:'Approve',action:'cases-approve-version',variant:'approve',data:{version:data.version.number},disabled:!ctx.user||!state.ok,disabledReason:!ctx.user?'Sign in to approve.':state.reasons[0]})}</footer>`:''}
    </section>`;
  }
  function caseDetails(item,drawer) {
    var requirement = h`<button type="button" class="cases-requirement-link" data-action="cases-requirement-open"
      data-case="${item.testId}" aria-haspopup="dialog">${item.reqId} · ${item.reqTitle}</button>`;
    var type = h`<span class="cases-type" data-type="${item.caseType}">${item.caseLabel||item.caseType}</span>`;
    var meta = drawer
      ? h`<header><h3>${item.scenarioTitle}</h3><p>${item.testId} &middot; ${item.title}</p></header>
        <dl class="c-review-detail__meta"><div><dt>Requirement</dt><dd>${requirement}</dd></div><div><dt>Type</dt><dd>${type}</dd></div></dl>`
      : h`<div class="test-case-detail-meta">${requirement}${type}</div>`;
    return h`<article class="test-case-detail${drawer?' c-review-detail':''}">${meta}<section><h3>Preconditions</h3><p>${item.preconditions||'Not specified in this version.'}</p></section><section><h3>Inputs</h3><p>${item.inputs||'Not specified in this version.'}</p></section><section><h3>Test steps</h3>${item.steps&&item.steps.length?h`<ol class="${drawer?'c-review-detail__list':''}">${item.steps.map(function(step){return h`<li>${step}</li>`;})}</ol>`:h`<p>No action steps recorded for this version.</p>`}</section><section class="test-case-expected"><h3>${drawer?'':icon('check-circle',17)} Expected result</h3><p>${item.expected||'Not specified in this version.'}</p></section>${(item.sourceRefs||[]).length||(item.testDataRefs||[]).length||(item.uatRefs||[]).length?h`<section class="test-case-references"><h3>References</h3><dl>${(item.sourceRefs||[]).length?h`<div><dt>Sources</dt><dd>${item.sourceRefs.join(', ')}</dd></div>`:''}${(item.testDataRefs||[]).length?h`<div><dt>Test data</dt><dd>${item.testDataRefs.join(', ')}</dd></div>`:''}${(item.uatRefs||[]).length?h`<div><dt>UAT references</dt><dd>${item.uatRefs.join(', ')}</dd></div>`:''}</dl></section>`:''}</article>`;
  }
  function openRequirement(ctx,id) {
    var data = selected(ctx);
    var testCase = rowsOf(data).find(function (row) { return row.testId === id; });
    if (!testCase) return;
    var allowed = A.workspaceAccess.canView(ctx,A.stage('requirements'),'review');
    var basis = data.approval?.basis || data.version?.basis;
    var latest = R.latestVersion(ctx.sys);
    var number = basis?.requirementsVersion || latest?.number;
    var snapshot = ctx.sys.requirements?.versions?.find(function (version) { return version.number === number; });
    var items = basis?.requirementsItems || snapshot?.items || (number === latest?.number ? R.active(ctx.sys) : []);
    var requirement = allowed && items.find(function (item) { return !item.removed && item.id === testCase.reqId; });
    var body;
    if (requirement) {
      var assumptions = R.assumptions(ctx.sys,requirement,number !== latest?.number);
      var lists = [
        {title:'Assumptions',items:assumptions.items,hint:assumptions.reference ? 'From the reference requirement.' : ''},
        {title:'Acceptance criteria',items:R.acceptanceCriteria(requirement)},
        {title:'Out of scope',items:requirement.exclusions},
        {title:'Dependencies',items:requirement.dependencies},
        {title:'Confirmed details',items:(requirement.notes || []).map(note=>note.text)}
      ];
      body = h`<div class="cases-requirement-preview">
        ${A.ui.dl([{label:'Type',value:requirement.type || 'Functional'},{label:'Priority',value:R.priorityLabel(requirement.priority)}])}
        <section><h3>Description</h3><p>${requirement.statement}</p>${requirement.businessReason?h`<p>${requirement.businessReason}</p>`:''}</section>
        ${lists.filter(list=>list.items?.length).map(list=>h`<section><h3>${list.title}</h3>${list.hint?h`<p>${list.hint}</p>`:''}
          <ul>${list.items.map(text=>h`<li>${text}</li>`)}</ul></section>`)}
      </div>`;
    } else {
      body = h`<p>${allowed ? 'This requirement is unavailable in the version linked to this test case.' : 'Business Requirements access is required to view this requirement.'}</p>`;
    }
    A.ui.modal.open({
      title:requirement?.title || testCase.reqTitle || testCase.reqId,
      description:testCase.reqId + (number ? ' · Requirements Version ' + number : ''),
      body:body, className:'cases-requirement-dialog', form:false, secondary:'Close'
    });
  }
  function openCase(ctx,id) {
    var data = selected(ctx);
    var item = rowsOf(data).find(function (row) { return row.testId === id; });
    if (!item) return;
    A.ui.requestChangesSheet(ctx,'testCases',{
      topic:id+' · '+item.scenarioTitle, targetId:id, version:data.version.number,
      href:ctx.nav.href('cases',{sys:ctx.sys.id,view:'cases',caseSet:data.version.number,case:id}),
      detailsTitle:'Test case details',
      detailsReadOnly:!ctx.user || !!(data.latest && data.version.number!==data.latest.number),
      detailsOpener:'[data-action="cases-detail-open"][data-case="'+CSS.escape(id)+'"]',
      taskDetails:caseDetails(item,true),
      onDetailsClose:function (current) {
        if (current.pageKey === 'cases' && current.sys?.id === ctx.sys.id && current.params.case === id) current.nav.setView(null,{case:null});
      }
    });
  }
  function deleteCase(ctx,id) {
    var data=selected(ctx), version=data.version, item=rowsOf(data).find(function(row){return row.testId===id;});
    if(!item || (data.latest && version.number!==data.latest.number))return;
    var baseBasis=R.caseBasis(ctx.sys), preview=A.preview, priorSample=sampleDraft;
    function save() {
      var current=A.ctx(), latest=current.sys && R.latestCaseVersion(current.sys);
      if(current.pageKey!=='cases'||!current.sys||current.sys.id!==ctx.sys.id||A.preview!==preview||
          (latest && latest.number)!==(data.latest && data.latest.number)||sampleDraft!==priorSample||
          !!selected(current).approval!==!!data.approval) {
        A.ui.toast({tone:'warning',text:'The case set changed. Reopen the case to continue.'});return false;
      }
      var groups=A.util.clone(data.groups);
      var group=groups.find(function(g){return g.reqId===item.reqId;});
      var scenario=group.scenarios.find(function(sc){return sc.cases.some(function(c){return c.testId===id;});});
      var index=scenario.cases.findIndex(function(c){return c.testId===id;});
      scenario.cases.splice(index,1);
      if(preview){
        sampleDraft={latest:latest && latest.number,version:version.number,groups:groups};
      }else{
        var result=current.store.commit('Delete '+id,function(st){
          return R.saveCaseVersion(st.systems[current.sys.id],groups,current.user&&current.user.id,version.number,baseBasis,
            {newDraft:!!data.approval,reason:'Deleted '+id});
        });
        if(!result.ok){A.ui.toast({tone:'warning',text:result.reason});return false;}
        view.version=null;
      }
      expanded.delete(id);
      current.rerender();
      A.ui.toast({tone:'success',text:id+' deleted.'});
      return true;
    }
    return A.ui.confirm({title:'Delete '+id+'?',body:'Delete "'+item.scenarioTitle+' — '+item.title+'" from the current case set?',
      confirmLabel:'Delete case',cancelLabel:'Cancel',tone:'danger',onConfirm:save});
  }
  function mount(ctx,el) {
    if (ctx.params.case && A.shell.detailsTarget() !== ctx.params.case) {
      setTimeout(function () {
        var current = A.ctx();
        if (current.pageKey === 'cases' && current.sys?.id === ctx.sys.id && current.params.case === ctx.params.case && A.shell.detailsTarget() !== ctx.params.case) openCase(current,ctx.params.case);
      },0);
    }
    var hadVersion=!!R.latestCaseVersion(ctx.sys);
    shared.mount(Object.assign({},ctx,{params:Object.assign({},ctx.params,{req:null})}),el);
    // An instant job can finish during boot, while store-driven redraws are suppressed.
    if(!hadVersion&&R.latestCaseVersion(ctx.sys))setTimeout(function(){if(A.ctx().pageKey==='cases'&&A.ctx().sys.id===ctx.sys.id)A.rerender();},0);
    var search=el.querySelector('[data-cases-search]');
    if(search)search.oninput=function(){view.search=search.value;featureStates.clear();updateResults(A.ctx());};
  }
  var actions=Object.assign({},shared.actions,{
    'cases-open-view':function(ctx,el){
      var item=rowsOf(selected(ctx)).find(function(row){return row.testId===el.dataset.case;});
      if(item)setExpanded(item,!expanded.has(item.testId));
      updateExpandAll();
    },
    'cases-toggle-feature':function(ctx,el){
      setFeatureExpanded(el,el.getAttribute('aria-expanded')==='false');
      updateExpandAll();
    },
    'cases-toggle-all':function(ctx){
      var items=filtered(rowsOf(selected(ctx)));
      var open=items.some(function(item){return !featureExpanded(item.reqId)||!expanded.has(item.testId);});
      document.querySelectorAll('[data-action="cases-toggle-feature"]').forEach(function(heading){setFeatureExpanded(heading,open);});
      items.forEach(function(item){setExpanded(item,open);});
      updateExpandAll();
    },
    'cases-detail-open':function(ctx,el){openCase(ctx,el.dataset.case);},
    'cases-requirement-open':function(ctx,el){openRequirement(ctx,el.dataset.case);},
    'cases-delete-open':function(ctx,el){deleteCase(ctx,el.dataset.case);},
    'cases-filter-view':function(ctx,el){view[el.dataset.filter]=el.value;featureStates.clear();updateResults(ctx);},
    'cases-clear-filter':function(ctx){
      view.search='';view.requirement='';view.type='';featureStates.clear();
      var search=document.querySelector('[data-cases-search]');
      search.value='';
      document.querySelectorAll('[data-action="cases-filter-view"]').forEach(function(select){select.value='';});
      updateResults(ctx);search.focus();
    },
    'cases-version-view':function(ctx,el){view.version=Number(el.value);expanded.clear();if(A.shell.detailsTarget())A.shell.openAsk(false);ctx.rerender();},
    'cases-request-changes':function(ctx){var data=selected(ctx);A.ui.requestChangesSheet(ctx,'testCases',{topic:'Test cases',version:data.version&&data.version.number,href:ctx.nav.href('cases',{sys:ctx.sys.id,view:'cases',caseSet:data.version&&data.version.number})});},
    'cases-approve-version':function(ctx,el){var data=selected(ctx);if(A.preview){A.ui.advanceAfterApproval(ctx,'cases');return;}if(data.latest&&data.version.number===data.latest.number&&Number(el.dataset.version)===data.latest.number)return A.ui.approveVersion(ctx,'testCases',data.latest.number);}
  });
  A.page('cases',{stage:'cases',requiresSystem:true,coach:false,versionSelection:function(ctx){return selected(ctx).version?.number;},views:{cases:{title:function(){return 'Test cases';},subtitle:function(){return 'Review the scenarios, test steps and expected results.';},status:shared.status,render:render,mount:mount,update:mount}},defaultView:function(){return 'cases';},actions:actions,forms:shared.forms,onLeave:function(){shared.onLeave();view.project=null;}});
})();
