/* Saved lifecycle versions and explicit selection of a previous version for review. */
(function () {
  'use strict';
  var A = window.AIAE, h = A.util.html;
  var walkthroughVersions = new Map();
  function list(value) { return Array.isArray(value) ? value : []; }
  function withCurrent(history, current) { return list(history).concat(current ? [current] : []); }
  function section(title, text) { return {title:title, text:text}; }
  function rows(items, title, detail) {
    return list(items).map(function (item) { return section(title(item),detail(item)); });
  }
  function collection(ctx) {
    var sys = ctx.sys, page = ctx.pageKey, view = ctx.view;
    if (page === 'context') {
      var c = sys.context || {};
      if (view === 'conversation') return ['clarifications','Clarification questions',list(c.clarificationVersions).length ? c.clarificationVersions : list(c.clarifications).length ? [{number:1}] : []];
      return ['package','Context Review',list(c.packageVersions).length ? c.packageVersions : list(c.package).length ? [{number:1}] : []];
    }
    if (page === 'requirements') return ['requirements','Business requirements',sys.requirements?.versions];
    if (page === 'data') {
      if (view === 'mapping') return ['mapping','Field mapping',sys.data?.mapping?.versions || sampleArtifact(sys,'art-data-mapping')];
      if (view === 'flow') return ['flow','Business flow',sys.data?.flowContracts?.versions || sampleArtifact(sys,'art-data-flow')];
      if (view === 'model') return ['schema','ER diagram',sys.data?.modelContracts?.versions || sampleArtifact(sys,'art-database-design')];
    }
    if (page === 'design') {
      var versions = sys.design?.contracts?.versions;
      return ['architecture','Solution design',list(versions).length ? versions :
        A.lifecycle.artifact(sys,'art-architecture') ? [{number:A.lifecycle.artifact(sys,'art-architecture').version}] : []];
    }
    if (page === 'cases') {
      var cases = list(sys.requirements?.cases?.versions);
      return ['cases','Test cases',cases.length ? cases : A.preview ? [{number:1}] : []];
    }
    if (page === 'interactive-prototype') {
      var previews = A.design.versions(sys);
      return ['prototype','Interactive preview',previews.length ? previews : A.preview ? ctx.content('design').prototype?.versions : []];
    }
    if (page === 'synthetic-data') return ['dataset','Synthetic Test Data',sys.syntheticData?.versions?.length ? sys.syntheticData.versions : A.preview ? [A.syntheticData.preview(sys)].filter(Boolean) : []];
    if (page === 'plan') return ['plan','Implementation Plan',sys.plan?.versions?.length ? sys.plan.versions : A.preview ? [A.planModel.preview(sys)].filter(Boolean) : []];
    if (page === 'build') return ['build','Build',withCurrent(sys.build?.localHistory,sys.build?.localRun || A.deliveryBuild.sample(sys)?.run)];
    if (page === 'test') {
      if (view === 'uat-responses') return null; // Upload history has its own report selector.
      if (view === 'handover') {
        var approvals = list(sys.handover?.approvals);
        var draft = !sys.handover?.approval && (sys.deliveryFinal?.finishedAt || A.deliveryBuild.sample(sys)?.final?.finishedAt);
        return ['handover','Handover pack',withCurrent(approvals,draft ? {} : null)];
      }
      return ['test','Application testing',withCurrent(sys.deliveryFinalHistory,sys.deliveryFinal || A.deliveryBuild.sample(sys)?.final)];
    }
    return null;
  }
  function sampleArtifact(sys,id) {
    var artifact = A.preview && A.lifecycle.artifact(sys,id);
    return artifact ? [{number:artifact.version || 1}] : [];
  }
  var nativeActions = {cases:'cases-version-view',requirements:'req-version',mapping:'data-mapping-history',flow:'data-flow-history',schema:'data-model-history'};
  function state(ctx) {
    if (!ctx.sys || !A.aiaeStages().some(function (stage) { return stage.page === ctx.pageKey; })) return null;
    var group = collection(ctx);
    if (!group) return null;
    var [key, title, history] = group;
    var versions = list(history).map(function (record,index) {
      var id = ['build','test','handover'].includes(key) ? index + 1 : record.number ?? record.v ?? record.id;
      var number = Number.isInteger(id) && id > 0 ? id : index + 1;
      return {number:number, id:id === 0 || record.legacy && record.number === 0 ? 'legacy' : String(number), record:record};
    });
    var latest = versions.at(-1);
    var native = ctx.page?.versionSelection && nativeActions[key];
    var active = versions.find(function (v) {
      return native ? v.id === String(ctx.page.versionSelection(ctx)) : ctx.params.stageVersion === key + ':' + v.id;
    }) || latest;
    return {key:key,title:title,versions:versions,latest:latest,active:active,native:native};
  }
  function picker(data) {
    if (!data) return '';
    var versions = data.versions.slice().reverse();
    return h`<select class="c-select s-stage-version" data-action="${data.native || 'shell-stage-version'}"
      aria-label="${data.title} version" title="${data.title} version" ${A.util.raw(!versions.length ? 'disabled' : '')}>
      ${versions.length ? versions.map(function (v) {
        var label = v.id === 'legacy' ? 'Previous saved answers' : 'Version ' + v.number + (v === data.latest ? ' (latest)' : '');
        return h`<option value="${data.native ? v.id : data.key + ':' + v.id}" ${A.util.raw(v === data.active ? 'selected' : '')}>${label}</option>`;
      }) : h`<option>No saved version</option>`}
    </select>`;
  }
  function contents(ctx,key, record) {
    if (key === 'clarifications') return rows(record.questions,q=>q.text,q=>q.answerLabel || q.answer || '');
    if (key === 'package') return rows(record.areas,a=>a.title,a=>a.text);
    if (key === 'requirements') return rows(list(record.items).filter(r=>!r.removed),r=>[r.id,r.title].filter(Boolean).join(' · '),r=>r.description);
    if (key === 'mapping') return rows(record.maps,m=>m.from+' → '+m.to,m=>m.rationale || m.status);
    if (key === 'flow') return rows(record.stages,s=>s.title,s=>s.description || s.mode);
    if (key === 'schema') return Object.keys(record.fields || {}).map(function (ref) { return section(ref,record.fields[ref].mode); });
    if (key === 'architecture' && record.content) {
      var stage = A.stage('design'), permitted = A.workspaceAccess.visible(ctx,stage);
      var kind = permitted.find(v=>v.key === ctx.params.kind)?.key || permitted[0]?.key;
      if (!kind) return [];
      var graph = A.widgets.architecture.layout(kind,record.content,ctx.sys,true);
      return rows(graph.nodes,n=>n.title,n=>n.sub || n.what);
    }
    if (key === 'prototype') return [section(record.title,list(record.features).join('\n') || record.summary || record.note || '')];
    if (key === 'plan') return rows(record.tasks,t=>[t.id,t.title].filter(Boolean).join(' · '),t=>t.implementation?.scope || t.description);
    if (key === 'build') return rows(record.tasks,t=>[t.id,t.title].filter(Boolean).join(' · '),t=>[t.status,list(t.checks).map(c=>c.name+' · '+c.status).join('\n')].filter(Boolean).join('\n'));
    if (key === 'test') return rows(record.results,t=>t.name,t=>[t.status,t.message].filter(Boolean).join(' · '));
    if (key === 'handover') return [section('Handover approval',record.by ? 'Approved by ' + (A.person(record.by)?.name || record.by) : '')];
    return [];
  }
  function historical(data) { return !!(data && !data.native && data.active && data.active !== data.latest); }
  function alternate(data) { return !!(data?.active && data.active !== data.latest); }
  function decision(ctx,data) {
    if (!alternate(data)) return '';
    var sampleSelected = A.preview && walkthroughVersions.get(ctx.sys.id + ':' + data.key) === data.active.id;
    return h`<footer class="s-stage-version-choice c-review-footer" data-tour="decision-bar">
      <p>${sampleSelected ? 'Version selected for this walkthrough' : data.active.id === 'legacy' ? 'Previous saved answers' : 'Reviewing Version ' + data.active.number}</p>
      ${sampleSelected ? '' : A.ui.button({label:'Use this Version',variant:'primary',action:'shell-use-stage-version',disabled:!ctx.user,disabledReason:'Sign in to use a version.'})}
    </footer>`;
  }
  var gates = {clarifications:'context',package:'context',requirements:'requirements',mapping:'data',flow:'data',schema:'data',
    architecture:'design',cases:'testCases',prototype:'preview',dataset:'synthetic',plan:'plan',build:'code',test:'uatRelease',handover:'golive'};
  function same(a,b) { return JSON.stringify(a) === JSON.stringify(b); }
  function incompatible() { return {ok:false,reason:'This version uses different inputs. Review the latest version or request changes to it.'}; }
  function restore(sys,key,record,by,reason) {
    var H = A.contextKit, R = A.requirementsModel, copy = A.util.clone;
    var reopen = function () { A.lifecycle.invalidate(sys,gates[key],reason); };
    var now = Date.now();
    if (key === 'clarifications') {
      var questions = sys.context.clarifications;
      if (!list(record.questions).length || !record.questions.every(q=>questions.some(current=>current.id===q.id && current.text===q.text))) return incompatible();
      reopen();
      sys.context.clarifications = questions.map(q=>copy(record.questions.find(prior=>prior.id===q.id) || q));
      sys.context.clarificationVersions.push({number:sys.context.clarificationVersions.at(-1).number+1,
        by:by,at:now,questions:copy(sys.context.clarifications)});
      H.syncMilestones(sys);
      return {ok:true};
    }
    if (key === 'package') {
      if (!list(record.areas).length || !same(record.basis,H.packageBasis(sys))) return incompatible();
      reopen();
      return {ok:!!H.savePackageVersion(sys,Object.assign({},record,{at:now,by:by,reason:reason}))};
    }
    if (key === 'requirements') {
      if (!list(record.items).some(item=>!item.removed) || !same(record.basis,R.inputBasis(sys))) return incompatible();
      reopen();
      var requirements = R.ensure(sys);
      requirements.items = copy(record.items);
      requirements.questions = copy(record.questions || []);
      requirements.revision = copy(record.revision || null);
      R.saveVersion(sys,by,reason,{refresh:true});
      return {ok:true};
    }
    if (key === 'cases') {
      var caseBasis = R.caseBasis(sys);
      if (!same(record.basis,caseBasis)) return incompatible();
      reopen();
      var signedGroups = sys.requirements.cases.approvals?.[record.number]?.groups;
      return R.saveCaseVersion(sys,signedGroups || record.groups,by,R.latestCaseVersion(sys).number,caseBasis,{newDraft:true,refresh:true,force:true,reason:reason});
    }
    if (['mapping','flow','schema'].includes(key)) {
      reopen();
      return A.dataDesignModel.useVersion(sys,key,record,by);
    }
    if (key === 'architecture') {
      if (!record.content || !A.design.inputReady(sys) || JSON.stringify(record.inputBasis) !== A.design.options(sys).basis) return incompatible();
      reopen();
      var design = sys.design.contracts;
      var architecture = Object.assign(copy(record),{id:design.versions.length+1,by:by,at:now});
      design.versions.push(architecture);
      design.currentId = architecture.id;
      sys.design.derivedArchitecture = architecture.content;
      sys.design.approvedVersion = null;
      ['art-architecture','art-ai-architecture'].forEach(function (id) {
        var artifact = A.lifecycle.artifact(sys,id);
        if (artifact) Object.assign(artifact,{version:architecture.id,status:'draft',approvedBy:null,approvedAt:null});
      });
      A.design.syncMilestones(sys,architecture.content);
      return {ok:true};
    }
    if (key === 'prototype') {
      var current = A.design.current(sys);
      if (!A.workflow.prototypeReady(sys) || record.designVersion !== current?.id || !same(record.inputBasis,current?.inputBasis)) return incompatible();
      reopen();
      var definition = Object.assign(copy(record),{v:A.design.latest(sys)+1});
      var preview = A.design.addVersion(sys,A.content(sys,'design'),definition,now);
      sys.interactivePrototype = {version:preview.v,basis:A.workflow.prototypeBasis(sys),at:now,by:by,approval:null,
        approvals:sys.interactivePrototype?.approvals || []};
      sys.gates.preview.status = 'ready';
      return {ok:true};
    }
    if (key === 'dataset') return A.syntheticData.useVersion(sys,record);
    if (key === 'plan') {
      reopen();
      return A.planModel.useVersion(sys,record);
    }
    if (key === 'build') {
      var build = sys.build;
      if (record.basis !== A.deliveryBuild.basis(sys) || !record.tasks?.length || !record.tasks.every(task=>A.deliveryBuild.passed(task,record)) ||
          A.deliveryBuild.active(sys)) return incompatible();
      reopen();
      if (build.localRun) (build.localHistory ||= []).push(copy(build.localRun));
      build.localRun = copy(record);
      if (sys.deliveryFinal) (sys.deliveryFinalHistory ||= []).push(copy(sys.deliveryFinal));
      sys.deliveryFinal = null;
      sys.test.final = {status:'not-started'};
      sys.test.evidence = {status:'not-started'};
      if (sys.handover) sys.handover.approval = null;
      ['sandboxReady','built','checksPassed'].forEach(id=>A.lifecycle.setMilestone(sys,'build',id,1));
      return {ok:true};
    }
    if (key === 'test') {
      var run = A.deliveryBuild.current(sys);
      if (!run || record.buildId!==run.id || record.sourceHash!==run.sourceHash || record.basis!==run.basis || !record.finishedAt || A.deliveryBuild.active(sys)) return incompatible();
      reopen();
      if (sys.deliveryFinal) (sys.deliveryFinalHistory ||= []).push(copy(sys.deliveryFinal));
      sys.deliveryFinal = copy(record);
      delete sys.deliveryFinal.approval;
      if (sys.handover) sys.handover.approval = null;
      sys.test.final = {status:record.status,at:record.finishedAt,scope:record.scope,sourceHash:record.sourceHash};
      var passed = A.deliveryBuild.finalPassed(sys);
      sys.test.evidence = passed ? {status:'ready',at:record.finishedAt,scope:record.scope,sourceHash:record.sourceHash,productionChecks:'not-run'} : {status:'not-started'};
      ['scenariosRun','scenariosPassed','issuesResolved','finalChecks'].forEach(id=>A.lifecycle.setMilestone(sys,'test',id,passed?1:0));
      return {ok:true};
    }
    if (key === 'handover' && A.workflow.handoverReady(sys) && record.basis === A.workflow.handoverBasis(sys) &&
        record.sourceBundleRevision === (window.AIAE_DELIVERY_SOURCES?.revision || null)) {
      reopen();
      sys.handover.approval = null;
      return {ok:true};
    }
    return incompatible();
  }
  async function use(ctx) {
    var initial = state(ctx);
    if (!alternate(initial) || !ctx.user) return;
    if (A.preview) {
      walkthroughVersions.set(ctx.sys.id + ':' + initial.key,initial.active.id);
      ctx.rerender();
      return;
    }
    var by = ctx.user.id, project = ctx.sys.id;
    var roles = A.person(by)?.roles?.[ctx.sys.workspaceId] || [];
    if (!A.person(by) || (!A.prototypeApprovalsOpen && !roles.some(role=>role !== 'viewer'))) return;
    var choice = initial.active.id === 'legacy' ? 'the previous saved answers' : 'Version ' + initial.active.number;
    var proceed = await A.ui.confirm({title:'Use ' + choice + '?',
      body:'This makes the selected content current for review. Any affected approvals will need to be recorded again.',
      confirmLabel:'Use this Version'});
    if (!proceed) return;
    var current = A.ctx(), selected = state(current);
    if (current.sys?.id !== project || current.user?.id !== by || selected?.key !== initial.key ||
        selected.active?.id !== initial.active.id || selected.latest?.id !== initial.latest.id ||
        !same(selected.active.record,initial.active.record)) {
      A.ui.toast({tone:'warning',text:'The stage version changed. Review the current selection and try again.'});
      return;
    }
    var reason = 'Use ' + choice + ' for ' + selected.title;
    var result = current.store.commit(reason,function (store) {
      var sys = A.util.clone(store.systems[project]);
      var restored = restore(sys,selected.key,selected.active.record,by,reason);
      if (restored.ok) store.systems[project] = sys;
      return restored;
    });
    if (!result.ok) {
      A.ui.toast({tone:'warning',text:result.reason || 'The selected version could not be used.'});
      return;
    }
    if (A.shell.detailsTarget()) A.shell.openAsk(false,{restoreFocus:false});
    current.nav.setView(null,{stageVersion:null,caseSet:null,req:null,case:null});
    var updated = state(A.ctx());
    if (updated?.native) current.page.actions[updated.native](A.ctx(),{value:updated.latest.id});
    A.ui.toast({tone:'success',text:'The selected content is now current for review.'});
  }
  function datasetTables(record) {
    return Object.entries(record.tables || {}).map(function ([table, saved]) {
      var records = list(saved), preview = records.slice(0,10);
      var fields = Array.from(new Set(preview.flatMap(function (row) { return Object.keys(row); })));
      return h`<section><details><summary>${table} · ${A.util.plural(records.length,'record')}</summary>
        ${preview.length ? h`<div class="c-table-wrap" tabindex="0" role="region" aria-label="${table} saved records">
          <table class="c-table"><caption>${preview.length < records.length ? 'First 10 saved records' : 'Saved records'}</caption>
            <thead><tr>${fields.map(field=>h`<th scope="col">${field}</th>`)}</tr></thead>
            <tbody>${preview.map(row=>h`<tr>${fields.map(field=>h`<td>${row[field] ?? ''}</td>`)}</tr>`)}</tbody>
          </table></div>` : ''}</details></section>`;
    });
  }
  function render(ctx,data) {
    var v = data.active, record = v.record;
    var name = v.id === 'legacy' ? 'Previous saved answers' : 'Version ' + v.number;
    var details = contents(ctx,data.key,record).filter(function (item) { return item.title; });
    return h`<article class="s-stage-snapshot" aria-labelledby="s-page-title">
      <header><h1 id="s-page-title">${data.title} · ${name}</h1>
        <p>Saved version · Read-only${record.at || record.finishedAt || record.createdAt ? ' · ' + A.util.fmtDate(record.at || record.finishedAt || record.createdAt,ctx.sys.market) : ''}</p>
      </header>
      ${data.key === 'dataset' ? datasetTables(record) : details.length ? details.map(item=>h`<section><h2>${item.title}</h2>${typeof item.text === 'string' && item.text ? h`<p>${item.text}</p>` : ''}</section>`) : h`<p>No additional details were saved for this version.</p>`}
    </article>`;
  }
  A.stageVersions = {state:state,picker:picker,historical:historical,render:render,decision:decision,use:use};
})();
