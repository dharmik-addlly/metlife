/* AIAE Lead Management — pages/data.js. Owner: package B3.
 * S16–S19 data design: sources (source grid + data discovery) · mapping (canvas, inspector, "Not mapped yet" tray) ·
 * flow (one lead end to end, flow-lanes) · model (ERD + data protection). Gate 'data'.
 * Params: ?item=MAP-CONSENT (or a field ref) opens the mapping inspector. Content/helpers: data/data-design.js
 * (AIAE.dataDesignModel). Widgets: widgets/mapping-canvas.js, widgets/erd.js, widgets/flow-lanes.js. Styles: css/pages/data.css (p-data-*). */
(function () {
  'use strict';
  function dataReviewer(sys) { var roles = sys.approvers || {}; return sys.stageApprovers && sys.stageApprovers.data || roles.dataOwner; }
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var DM = AIAE.dataDesignModel;
  var GATE = 'data';

  /* page-load UI state (not persisted) */
  var ui$ = { sel: null, selFromParam: null, erdView: 'business', erdSel: null, collapsed: {}, modelVersion: null, mappingTab: 'diagram', flowTab: 'diagram' };

  function ui() { return AIAE.ui; }
  function presentationFor(ctx) {
    var route = ctx.sys.id + '|' + ctx.view + '|' + (ctx.params.panel || 'diagram');
    if (ui$.presentationRoute === route) return;
    ui$.presentationRoute = route;
    if (ui$.presentationSystem !== ctx.sys.id) { ui$.presentationSystem = ctx.sys.id; ui$.mappingTab = 'diagram'; ui$.flowTab = 'diagram'; }
    if (ctx.view === 'mapping') ui$.mappingTab = ctx.params.panel === 'excel' ? 'excel' : !AIAE.prototypeApprovalsOpen && ctx.params.panel === 'list' ? 'list' : 'diagram';
    if (ctx.view === 'flow') ui$.flowTab = ctx.params.panel === 'stages' ? 'stages' : 'diagram';
  }
  function icon(n, o) { return ui().icon(n, o); }
  function lib(ctx) { return ctx.view==='mapping' ? DM.mappingContent(ctx.sys,ui$.mappingVersion) : DM.lib(ctx.sys); }
  function slice(ctx) { return DM.state(ctx.sys); }
  function gate(ctx) { return (ctx.sys.gates && ctx.sys.gates[GATE]) || { status: 'not-ready' }; }
  function approved(ctx) { return gate(ctx).status === 'approved'; }
  function arr(x) { return x === undefined || x === null ? [] : (Array.isArray(x) ? x : [x]); }
  function person(id) { var p = AIAE.person(id); return p ? p.name : ''; }
  function commit(ctx, label, fn) {
    ctx.store.commit(label, function (state) {
      var sys = state.systems[ctx.sys.id];
      fn(sys, DM.lib(sys));
      DM.sync(sys);
    });
  }
  function matchJob(ctx) { return AIAE.jobs && AIAE.jobs.get(ctx.sys, 'data.match'); }
  function matchRunning(ctx) { var j = matchJob(ctx); return !!(j && j.status === 'running'); }
  function flowJob(ctx) { return AIAE.jobs && AIAE.jobs.get(ctx.sys, 'data.flow'); }
  function flowRunning(ctx) { var j = flowJob(ctx); return !!(j && j.status === 'running'); }
  function modelJob(ctx) { return AIAE.jobs && AIAE.jobs.get(ctx.sys, 'data.model'); }
  function modelRunning(ctx) { var j = modelJob(ctx); return !!(j && j.status === 'running'); }

  function stepLoaderView(ctx, opts) {
    var j = (AIAE.jobs && AIAE.jobs.get(ctx.sys, opts.jobKey)) || {};
    var isFailed = j.status === 'failed';
    if (isFailed) {
      return ui().errorState({
        title: opts.title + ' stopped',
        body: j.error || 'The run stopped before it completed. Try again.',
        actions: [ui().button({ label: 'Try again', icon: 'refresh', variant: 'primary', action: 'data-retry-job', data: { job: opts.jobKey } })]
      });
    }
    var pct = Math.max(12, Math.min(95, Number(j.progress || (j.steps && j.steps.length ? Math.round(((j.stepIndex || 0) / j.steps.length) * 100) : 25))));
    var steps = j.steps || [];
    var stepIdx = typeof j.stepIndex === 'number' ? j.stepIndex : 0;
    var stepList = steps.length ? h`<ol class="p-data-steps-list">${steps.map(function (s, idx) {
      var st = (j.status === 'done' || idx < stepIdx) ? 'done' : (idx === stepIdx && j.status === 'running') ? 'running' : 'todo';
      return h`<li data-status="${st}">
        <span class="p-data-step-mark" aria-hidden="true">${st === 'done' ? icon('check', { size: 12 }) : st === 'running' ? raw('<span class="c-spinner c-spinner--ai"></span>') : ''}</span>
        <span>${s.label}</span>
      </li>`;
    })}</ol>` : '';

    return h`<div class="p-data-step-loader">
      <div data-tour="${opts.tourKey || ''}" hidden></div>
      <section class="p-data-preparation" aria-live="polite" aria-busy="true">
        <span class="p-data-preparation__spinner" aria-hidden="true"></span>
        <div class="p-data-preparation__copy">
          <h2 class="p-data-preparation__title">${opts.title}</h2>
          <p>${opts.subtitle}</p>
        </div>
        <strong class="p-data-preparation__percent">${pct}%</strong>
      </section>
      <div class="p-data-gap"></div>
      <div class="p-data-loader-agent">
        ${ui().agentCard({ job: j, jobKey: opts.jobKey, agent: opts.agent || 'data-mapping', title: opts.agentTitle || opts.title, description: opts.agentDesc || opts.subtitle, cancelAction: 'cancel-job' })}
        ${stepList}
      </div>
    </div>`;
  }
  function preparationJob(ctx) { return AIAE.jobs.get(ctx.sys, 'data.prepare'); }
  function preparationPending(ctx) {
    var job = preparationJob(ctx);
    if (ctx.sys.dataPreparationHold) return true;
    if (job.status === 'running' || job.status === 'failed') return true;
    var current = AIAE.CHECKPOINTS.indexOf(ctx.sys.checkpoint);
    return current >= AIAE.CHECKPOINTS.indexOf('requirements.approved') && current < AIAE.CHECKPOINTS.indexOf('data.sources') && job.status !== 'done';
  }
  function preparationView(ctx) {
    var job = preparationJob(ctx);
    if (ctx.sys.dataPreparationHold) return ui().errorState({title:'Data source preparation needs current approvals',body:ctx.sys.dataPreparationHold.reason || 'The approved inputs changed during preparation.',actions:[ui().button({label:'Try preparing again',variant:'primary',action:'data-retry-preparation'})]});
    if (job.status === 'failed') return ui().errorState({
      title: 'Data design could not be prepared',
      body: job.error || 'Your approved requirements are safe. Try preparing the Data stage again.',
      actions: [ui().button({ label: 'Try again', icon: 'refresh', variant: 'primary', action: 'retry-job', data: { job: 'data.prepare' } })]
    });
    var pct = Math.max(0, Math.min(100, Number(job.progress || 0)));
    return h`<section class="p-data-preparation" aria-live="polite" aria-busy="true">
      <span class="p-data-preparation__spinner" aria-hidden="true"></span>
      <div class="p-data-preparation__copy"><h2 class="p-data-preparation__title">Preparing data design</h2><p>${job.steps.length ? Math.min(job.stepIndex + 1, job.steps.length) + ' of ' + job.steps.length + ' steps' : 'Starting from the approved requirements'}</p></div>
      <strong class="p-data-preparation__percent">${pct}%</strong>
    </section>`;
  }
  function startPreparation(ctx) {
    if (!AIAE.preview && !upstreamReady(ctx)) return false;
    if (!preparationPending(ctx)) return false;
    if (ctx.sys.dataPreparationHold) return true;
    var job = preparationJob(ctx);
    if (job.status === 'idle') AIAE.jobs.start(ctx.sys.id, 'data.prepare');
    return true;
  }
  function mountWithPreparation(fn) {
    return function (ctx, el) {
      if (ctx.sim) return;
      if (startPreparation(ctx)) return;
      if (fn) fn(ctx, el);
    };
  }

  /* ------------------------------------------------------------ shared states */
  function simState(ctx, title) {
    if (ctx.sim === 'loading') return h`<div class="p-data-skel" aria-busy="true">${ui().skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'sources', boxed: true, title: 'No data sources yet', body: 'Add the systems your leads come from. AIAE reads their field lists and matches them to the lead management data model.', actions: [ui().button({ label: 'Back to requirements', variant: 'primary', href: ctx.nav.href('requirements', { sys: ctx.sys.id }) })] });
    if (ctx.sim === 'error') return ui().errorState({ title: title + ' didn’t load', body: 'Something went wrong while loading this page. Your decisions are saved. Try again.', retryAction: 'data-retry' });
    return null;
  }

  /* ------------------------------------------------------------ gate bar */
  function gateBar(ctx) {
    var n = DM.counts(ctx.sys);
    var ready = n.sourcesConfirmed === n.sourcesTotal && n.done && n.protectionChecked === n.protectionTotal;
    var summary = ready ? 'Ready for approval · approving unlocks design'
      : n.mapped + ' of ' + n.total + ' fields mapped' + (n.conflicts ? ' · ' + U.plural(n.conflicts, 'conflict') : '') + (n.unmapped ? ' · ' + n.unmapped + ' not mapped yet' : '');
    return ui().gateBar(ctx, GATE, {
      summary: summary,
      readiness: [
        { label: n.sourcesConfirmed + ' of ' + n.sourcesTotal + ' sources confirmed', ok: n.sourcesConfirmed === n.sourcesTotal },
        { label: n.unmapped === 0 && n.requiredOpen === 0 ? 'Every field mapped or decided' : (n.unmapped + n.requiredOpen) + ' fields still need a decision', ok: n.matched && n.unmapped === 0 && n.requiredOpen === 0 },
        { label: n.conflicts === 0 ? 'No conflicts' : U.plural(n.conflicts, 'conflict') + ' to resolve', ok: n.matched && n.conflicts === 0 },
        { label: n.protectionChecked + ' of ' + n.protectionTotal + ' data protection items checked', ok: n.protectionChecked === n.protectionTotal }
      ],
      approveConfirm: {
        body: 'Check the sources, the field mapping and the data model. After you approve, any change needs a new approval.',
        startsNext: [lib(ctx).approvesUnlock || 'Design unlocks.']
      },
      tour: 'decision-bar'
    });
  }

  var demoReviews = Object.create(null);
  function displayMappingMaps(ctx) {var maps=DM.mappingMaps(ctx.sys,ui$.mappingVersion),note=AIAE.preview&&(demoReviews[ctx.sys.id+':mapping']||{})[1];return note ? maps.map(function(m){return Object.assign({},m,{status:'confirmed',decision:note});}) : maps;}
  function approvalCard(ctx, kind) {
    var specs = {
      mapping: { code: 'G3', title: 'Approve sources and mapping', approvedTitle: 'Sources and mapping approved', intro: 'The Data Owner and the Business Owner approve the source systems and the field mapping together. Approving locks both and opens Data flow.', covers: ['Source systems, each with an owner and confirmed access', 'Source fields, each with a target or a recorded reason', 'Conversion rules between source and target'], checks: [{met: false, label: 'Confirm the source systems and their access'}, {met: false, label: 'Accept each suggested match and settle open conflicts'}, {met: false, label: 'Map every field or record why it is left out'}], roles: [['dataOwner','Data Owner','Owns the source systems'],['businessOwner','Business Owner','Owns what the data means']], next: 'flow', nextLabel: 'Data flow' },
      flow: { code: 'G4', title: 'Approve the data flow', approvedTitle: 'Data flow approved', intro: 'The Data Owner and the Technical Owner approve how data moves, together. Approving locks the flow and opens the ER diagram.', covers: ['Stages, each with what it reads, what it writes and its rules', 'An owner for every stage, and what happens when it fails', 'Hold paths and their reasons from Field mapping'], checks: [{met: true, label: 'Field mapping approved'}, {met: false, label: 'Review every stage against the mapping'}], roles: [['dataOwner','Data Owner','Owns what moves and why'],['techLead','Technical Owner','Owns how it can be built']], next: 'model', nextLabel: 'ER diagram' },
      model: { code: 'G5', title: 'Approve the data model', approvedTitle: 'Data model approved', intro: 'The Data Owner and the Technical Owner approve the data structure together. Approving locks the model and opens Test cases.', covers: ['Tables, keys and relationships', 'The source of every column and how held fields are treated', 'Data protection items and their Compliance confirmation'], checks: [{met: true, label: 'Data flow approved'}, {met: false, label: 'Review every column and relationship'}, {met: false, label: 'Compliance confirms the protection items'}], roles: [['dataOwner','Data Owner','Owns what the data means'],['techLead','Technical Owner','Owns how it is stored']], next: 'cases', nextLabel: 'Test cases' }
    }, spec = specs[kind], people = ctx.sys.approvers || {};
    var key=ctx.sys.id+':'+kind, reviews=demoReviews[key] || {};
    spec.checks=spec.checks.map(function(check,index){return {met:check.met || !!reviews[index],label:check.label};});
    var controls=h`<section class="p-data-contracts" aria-label="Review approval checks"><h3>Review before approval</h3>${spec.checks.map(function(check,index){return h`<div class="u-row"><span>${check.label}</span>${check.met ? ui().statusChip({label:'Reviewed',tone:'success'}) : ui().button({label:'Review',variant:'secondary',size:'sm',action:'data-demo-review-open',data:{kind:kind,index:index}})}</div>${reviews[index] ? h`<p>${reviews[index]}</p>` : ''}`;})}</section>`;
    return h`${controls}${ui().signoffGate(ctx, {id: 'data-' + kind + '-signoff', tour: 'decision-bar', code: spec.code, title: spec.title, approvedTitle: spec.approvedTitle, intro: spec.intro, version: 1, covers: spec.covers, checks: spec.checks, signers: spec.roles.map(function(role){var id=people[role[0]];return {id:role[0],role:role[1],personId:Array.isArray(id)?id[0]:id,note:role[2]};}), requestHint: 'Not right yet? Ask for changes. AIAE revises this version and both owners approve it again.', continueHref: ctx.nav.href('data', {sys:ctx.sys.id,view:spec.next}), continueLabel: 'Continue to ' + spec.nextLabel, confirmDescription: 'Confirm the scope and checks for this exact version. After both owners approve, a change needs a new version.'})}`;
  }

  /* ------------------------------------------------------------ sources view */
  function sourceActor(ctx) {
    var id=ctx.user && ctx.user.id, p=id && AIAE.person(id), roles=p && p.roles && p.roles[ctx.sys.workspaceId] || [];
    return !AIAE.preview && p && (AIAE.prototypeApprovalsOpen || roles.length && !(roles.length===1 && roles[0]==='viewer')) ? id : null;
  }
  function sourcePeople(ctx) { return Object.keys(AIAE.registry.people || {}).map(function(id){return AIAE.registry.people[id];}).filter(function(p){var roles=p.roles && p.roles[ctx.sys.workspaceId] || [];return roles.length && !(roles.length===1 && roles[0]==='viewer');}); }
  function sourceChoices(ctx) { var RM=AIAE.requirementsModel; return RM && RM.sourceChoices ? RM.sourceChoices(ctx.sys) : []; }
  function sourceItem(ctx,id) { return DM.sourceList(ctx.sys).filter(function(x){return x.id===id;})[0] || null; }
  function upstreamReady(ctx) { var RM=AIAE.requirementsModel; return !!(RM && RM.currentRequirementsApproval && RM.currentRequirementsApproval(ctx.sys)); }
  function parseCsv(text) {
    var rows=[],row=[],cell='',quoted=false,closed=false,atStart=true;
    text=String(text || '').replace(/^\uFEFF/,'');
    for (var i=0;i<text.length;i++) {
      var ch=text[i];
      if (quoted) { if (ch==='"' && text[i+1]==='"') {cell+='"';i++;} else if (ch==='"') {quoted=false;closed=true;} else cell+=ch; continue; }
      if (ch==='"') { if (!atStart || closed) throw Error('A quote appears outside a quoted CSV value.'); quoted=true;atStart=false;continue; }
      if (ch===',') {row.push(cell);cell='';closed=false;atStart=true;continue;}
      if (ch==='\r' || ch==='\n') {row.push(cell);if(row.some(function(v){return v!=='';}))rows.push(row);row=[];cell='';closed=false;atStart=true;if(ch==='\r' && text[i+1]==='\n')i++;continue;}
      if (closed) throw Error('Unexpected text after a quoted CSV value.');
      cell+=ch;atStart=false;
    }
    if (quoted) throw Error('Quoted CSV value is not closed.');
    row.push(cell);if(row.some(function(v){return v!=='';}))rows.push(row);
    if (!rows.length || !rows[0].length || rows[0].some(function(v){return !v.trim();})) throw Error('CSV needs a non-empty header row.');
    var names=rows.shift().map(function(v){return v.trim();});
    if (new Set(names.map(function(v){return v.toLowerCase();})).size!==names.length) throw Error('CSV header names must be unique.');
    rows.forEach(function(r){if(r.length!==names.length)throw Error('A CSV row has a different number of columns.');});
    return {fields:names.map(function(name){return {name:name,type:'text',meaning:'',evidence:'local CSV header',required:true};}),rows:rows.slice(0,3).map(function(r){var o={};names.forEach(function(name,i){o[name]=r[i];});return o;}),rowCount:rows.length};
  }
  async function parseLocalFile(file) {
    if (!file || !file.name) throw Error('Choose a file.');
    if (!file.size) throw Error('The file is empty.');
    if (file.size>2*1024*1024) throw Error('Use a file under 2 MB for local field review.');
    var ext=(file.name.split('.').pop() || '').toLowerCase();
    if (ext==='xls' || ext==='xlsx') return {kind:'received',fields:[],rows:[],rowCount:0};
    if (ext!=='csv' && ext!=='json') throw Error('Choose CSV, JSON, XLS or XLSX.');
    var text=await file.text(); if (!text.trim()) throw Error('The file is empty.');
    if (ext==='csv') return Object.assign({kind:'parsed'},parseCsv(text));
    var json; try {json=JSON.parse(text);} catch(e){throw Error('JSON could not be parsed: '+e.message);}
    var rows=Array.isArray(json) ? json : json && Array.isArray(json.rows) ? json.rows : json && typeof json==='object' && !Object.prototype.hasOwnProperty.call(json,'rows') ? [json] : null;
    if (!rows || !rows.length || rows.some(function(row){return !row || Array.isArray(row) || typeof row!=='object';})) throw Error('JSON needs an object record, a non-empty array of records, or a rows array.');
    var names=[];rows.forEach(function(row){Object.keys(row).forEach(function(name){if(name && names.indexOf(name)===-1)names.push(name);});});
    if (!names.length) throw Error('JSON records have no fields.');
    return {kind:'parsed',fields:names.map(function(name){var value=rows.map(function(row){return row[name];}).filter(function(v){return v!==null && v!==undefined;})[0];return {name:name,type:typeof value==='number' ? 'number' : typeof value==='boolean' ? 'boolean' : 'text',meaning:'',evidence:'local JSON key',required:true};}),rows:rows.slice(0,3),rowCount:rows.length};
  }
  function parseFieldLines(text, evidence) {
    var lines=String(text || '').split(/\r?\n/).map(function(line){return line.trim();}).filter(Boolean), seen={};
    return lines.map(function(line){var parts=line.split('|').map(function(part){return part.trim();});if(parts.length!==3 || !parts[0])throw Error('Use one field per line: name | type | meaning.');var key=parts[0].toLowerCase();if(seen[key])throw Error('Field names must be unique.');seen[key]=true;return {name:parts[0],type:parts[1],meaning:parts[2],evidence:evidence,required:true};});
  }
  function openSourceEditor(ctx,id) {
    if (!sourceActor(ctx) || !upstreamReady(ctx)) return;
    var projectId=ctx.sys.id, rec=DM.sourceRecord(ctx.sys,id), people=sourcePeople(ctx), choices=sourceChoices(ctx); if(!rec)return;
    ui().sheet.open({title:'Review source details',description:rec.name+' - Version '+rec.version+'; changes require a new confirmation.',width:620,
      body:h`<div class="p-data-source-editor" id="p-data-source-editor">
        <label>Source name<input class="c-input" name="name" value="${rec.name}" required></label>
        <label>System platform<input class="c-input" name="system" value="${rec.system}" required></label>
        <label>Table or API name<input class="c-input" name="table" value="${rec.table || ''}"></label>
        ${!AIAE.prototypeApprovalsOpen?h`<label>Project owner<select class="c-select" name="owner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${raw(rec.ownerId===p.id ? ' selected' : '')}>${p.name}</option>`;})}</select></label>`:''}
        <label>Approved source record<select class="c-select" name="sourceRef"><option value="">Not recorded</option><option value="manual"${raw(rec.sourceRef==='manual' ? ' selected' : '')}>Manually documented source</option>${choices.map(function(c){return h`<option value="${c.id}"${raw(rec.sourceRef===c.id ? ' selected' : '')}>${c.name} - ${c.eligible ? 'current permitted record' : 'held or permission missing'}</option>`;})}</select></label>
        <label>Source or document version<input class="c-input" name="sourceVersion" value="${rec.sourceVersion || ''}" placeholder="v1.2"></label>
        <label>Permitted use<select class="c-select" name="permittedUse"><option value="">Not recorded</option><option value="contract-only"${raw(rec.permittedUse==='contract-only' ? ' selected' : '')}>Documented contract only - no sample access</option><option value="synthetic-sample"${raw(rec.permittedUse==='synthetic-sample' ? ' selected' : '')}>Permitted synthetic/non-production sample</option></select></label>
        ${ui().input({name:'permissionNote',label:'Permission basis or restriction',value:rec.permissionNote || '',placeholder:'Data Owner approval: synthetic records for UAT only'})}
        <label>Field definitions - one per line: name | type | meaning<textarea class="c-textarea" name="fields" rows="7" placeholder="LEAD_ID | text | Unique lead identifier">${(rec.fields || []).map(function(f){return [f.name,f.type,f.meaning].join(' | ');}).join('\n')}</textarea></label>
        <p class="u-subtle">Local CSV/JSON keys still need a reviewed type and meaning. Workbooks are received but not parsed here.</p>
        ${!AIAE.prototypeApprovalsOpen?h`<label>Pending input owner<select class="c-select" name="pendingOwner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${raw(rec.pending && rec.pending.ownerId===p.id ? ' selected' : '')}>${p.name}</option>`;})}</select></label>
        ${ui().input({name:'pendingAction',label:'Next action for unknown metadata', placeholder: 'Ask the Data Owner to confirm the lead source version.',value:rec.pending && rec.pending.action || ''})}`:''}
      </div>`,primary:'Save source version',secondary:'Cancel',onPrimary:function(){
        var form=document.getElementById('p-data-source-editor');if(!form)return false;
        var value=function(name){var input=form.querySelector('[name='+name+']');return input?input.value.trim():'';};
        if(!value('name') || !value('system'))return false;
        var fields;try{fields=parseFieldLines(value('fields'),rec.file && rec.file.kind==='parsed' ? 'locally parsed; human reviewed' : rec.file && rec.file.kind==='received' ? 'workbook; manually defined' : value('sourceRef')==='manual' ? 'manually defined' : rec.provenance);}catch(e){ui().toast({tone:'warning',text:e.message});return false;}
        var ref=value('sourceRef'),choice=choices.filter(function(c){return c.id===ref;})[0],pending=AIAE.prototypeApprovalsOpen?rec.pending||null:value('pendingOwner') && value('pendingAction') ? {ownerId:value('pendingOwner'),action:value('pendingAction')} : null;
        var patch={name:value('name'),system:value('system'),table:value('table'),ownerId:AIAE.prototypeApprovalsOpen?rec.ownerId:value('owner') || null,sourceRef:ref || null,sourceVersion:choice && choice.version || value('sourceVersion') || null,permittedUse:value('permittedUse') || null,permissionNote:value('permissionNote'),provenance:ref==='manual' && !rec.file ? 'manual definition' : rec.provenance,fields:fields,pending:pending};
        if(!AIAE.ctx().sys || AIAE.ctx().sys.id!==projectId || !upstreamReady(AIAE.ctx()))return false;
        var result=null;commit(AIAE.ctx(),'Save source details',function(sys){result=DM.saveSource(sys,id,patch,sourceActor(AIAE.ctx()),rec.version,projectId);});
        if(!result || !result.ok){ui().toast({tone:'warning',text:result && result.reason || 'Source was not saved.'});return false;}
        ui().toast({tone:'success',text:'Source Version '+result.record.version+' saved. Confirm it after review.'});return true;
      }});
  }
  function sourceCard(ctx, src, ro) {
    var rec=DM.sourceRecord(ctx.sys,src.id), conf=DM.currentSourceReview(ctx.sys,src.id), reasons=DM.sourceReasons(ctx.sys,src.id);
    var dirLabel = src.direction === 'out' ? 'Destination' : (src.direction === 'ref' ? 'Reference Master' : 'Ingestion Source');
    var fCount=rec.fields.length;
    var choice=rec.sourceRef && AIAE.requirementsModel.sourceChoices(ctx.sys).filter(function(c){return c.id===rec.sourceRef;})[0];
    var reference=rec.sourceRef==='manual' ? 'Manually documented source' : choice ? choice.name+(rec.sourceVersion ? ' - version '+rec.sourceVersion : '') : 'Not recorded';
    var kind=rec.file && rec.file.kind==='parsed' ? 'locally parsed field list' : rec.file && rec.file.kind==='received' ? (fCount ? 'workbook fields manually defined; file not parsed' : 'workbook received - field review required') : rec.provenance==='documented reference' ? 'documented reference fields' : 'manually defined fields';

    return h`<details class="p-data-source-row${conf ? ' is-confirmed' : ''}" data-src="${src.id}">
      <summary><span class="p-data-source-row__identity"><span class="p-data-src__icon" data-dir="${src.direction || 'in'}">${icon(src.icon || 'database', {size:18})}</span><span><strong id="p-data-src-${src.id}">${rec.name}</strong><span>${rec.system}${rec.table ? ' · ' + rec.table : ''}</span>${!conf ? h`<em>${reasons[0] || 'Source review required'}</em>` : ''}</span></span><span>${dirLabel}</span><span>${fCount} fields</span><span>${rec.ownerId && person(rec.ownerId) || 'Not named yet'}</span><span>${ui().statusChip({label:rec.permittedUse || 'Not confirmed',tone:conf ? 'success' : 'warning'})}</span>${icon('chevron-down',{size:16})}</summary>
      <div class="p-data-source-row__detail"><div><p class="p-data-label">Where AIAE found it</p><p class="p-data-source-reference">${icon('file-text',{size:14})}${reference}</p><p class="p-data-label">Field evidence</p><p>${kind} · ${fCount} ${fCount===1 ? 'field' : 'fields'}</p>${rec.file ? h`<p>${rec.file.name}</p>` : ''}${src.gap ? h`<p class="p-data-src__gap">${icon('alert-triangle',{size:14})}${src.gap}</p>` : ''}</div>
      <div><dl class="p-data-source-row__facts"><div><dt>Owner</dt><dd>${rec.ownerId && person(rec.ownerId) || 'Not named yet'}</dd></div><div><dt>Access</dt><dd>${rec.permittedUse || 'Not confirmed'}</dd></div></dl><div class="p-data-source-row__actions">${ui().button({label:'View fields',action:'data-src-fields-view',data:{src:src.id},variant:'secondary',size:'sm'})}${!ro ? h`${ui().button({label:'Upload field sheet',action:'data-src-upload',data:{src:src.id},variant:'secondary',size:'sm'})}${ui().button({label:'Edit source details',action:'data-src-edit',data:{src:src.id},variant:'secondary',size:'sm'})}` : ''}</div>${!ro ? h`<div class="p-data-source-row__review">${conf ? ui().button({label:'Undo review',action:'data-src-unconfirm',data:{src:src.id,version:rec.version,project:ctx.sys.id},variant:'tertiary',size:'sm'}) : ui().button({label:'Confirm source',action:'data-src-confirm',data:{src:src.id,version:rec.version,project:ctx.sys.id},variant:'secondary',size:'sm'})}</div>` : ''}${reasons.length ? h`<p class="p-data-src__pending">${reasons.join(' ')}</p>` : ''}</div></div></details>`;
  }
  function sourceSelection(ctx) {
    if(ui$.sourceSelectionProject!==ctx.sys.id){ui$.sourceSelectionProject=ctx.sys.id;ui$.sourceSelection=DM.sourceList(ctx.sys).map(function(src){return src.id;});}
    return ui$.sourceSelection;
  }
  function sourcePreviewLink(id,label,version){
    return h`<button type="button" class="data-source-preview-link" data-action="data-source-preview" data-src="${id}" data-version="${version ?? ''}" aria-haspopup="dialog">${raw(U.escapeLiteral(label))}</button>`;
  }
  function sourceVersionRecord(ctx,id,version){
    var current=DM.sourceRecord(ctx.sys,id);
    if(!current||version==null||current.version===version)return current;
    return arr(current.history).find(function(entry){return entry.version===version;});
  }
  function sourceFieldDetails(rec){
    return rec.fields.length?h`<div class="data-source-fields">${rec.fields.map(function(field){return h`<div class="data-source-field"><div><strong>${raw(U.escapeLiteral(field.name))}</strong><span>${field.type||'Type not specified'}</span></div>${field.meaning?h`<p>${field.meaning}</p>`:''}</div>`;})}</div>`:h`<p class="data-source-fields-empty">No field definitions supplied for this source.</p>`;
  }
  function showSourcePreview(ctx,el){
    var id=el.dataset.src,version=el.dataset.version===''?null:Number(el.dataset.version);
    var rec=sourceVersionRecord(ctx,id,version),source,node;
    if(!rec&&ctx.view!=='sources'){
      var c=ctx.view==='mapping'?lib(ctx):DM.mappingContent(ctx.sys,selectedFlow(ctx)?.lineage?.mappingVersion);
      source=arr(c.sources).find(function(entry){return entry.id===id;});
      node=DM.nodeOf(c,id);
      if(source&&node)rec={name:source.name,system:source.system,table:source.table,fields:node.fields.map(function(f){return {name:f.label,type:f.type,meaning:f.meaning};})};
    }
    if(!rec)return ui().toast({tone:'warning',text:'This source version is no longer available.'});
    var file=rec.file?.name||rec.table;
    var sample=!rec.file&&rec.system==='Local POC workbook'&&rec.version===0&&AIAE.sourceWorkbookPreviews?.[id];
    if(sample&&sample.name!==file)sample=null;
    var columns=sample?.columns||rec.fields.map(function(field){return field.name;});
    var rows=sample?.rows||arr(rec.preview).map(function(row){return columns.map(function(column){return row[column];});});
    var input=rec.sourceRef&&arr(ctx.sys.context?.sources).find(function(item){return item.id===rec.sourceRef&&item.name===file&&item.status==='read'&&(item.version||null)===(rec.sourceVersion||null);});
    if(!rows.length&&input&&(input.text||input.sections?.length))return AIAE.widgets.docViewer.open(Object.assign({},input,{sections:input.sections?.length?input.sections:[{title:'Document text',body:input.text}]}));
    var body=rows.length?h`<p class="data-source-preview-note">${sample?'Synthetic sample workbook':'Saved file preview'} · ${rows.length} of ${sample?.total||rec.file?.rowCount||rows.length} rows${sample?' · '+sample.sheet:''}</p>
      <div class="c-table-wrap data-source-preview-table" role="region" tabindex="0" aria-label="Source file rows"><table class="c-table c-table--compact"><caption class="sr-only">${raw(U.escapeLiteral(file))} rows</caption><thead><tr>${columns.map(function(col){return h`<th scope="col">${raw(U.escapeLiteral(col))}</th>`;})}</tr></thead><tbody>${rows.map(function(row){return h`<tr>${columns.map(function(_,i){return h`<td>${raw(U.escapeLiteral(row[i]??''))}</td>`;})}</tr>`;})}</tbody></table></div>`:h`<p class="data-source-preview-note">${rec.file?'No rows are available to preview for this file.': 'This project has no preview file for this source. The saved field definitions are shown below.'}</p>${sourceFieldDetails(rec)}`;
    ui().modal.open({title:raw(U.escapeLiteral(file||rec.name)),description:[rec.name,rec.system].filter(Boolean).join(' · '),size:'lg',secondary:'Close',body:body});
  }
  function sourceRow(ctx,src,selected){
    var rec=DM.sourceRecord(ctx.sys,src.id);
    var role=src.direction==='out'?'Destination':src.direction==='ref'?'Reference':'Source';
    return h`<tr data-src="${src.id}">
      <td><label class="data-source-choice"><input type="checkbox" class="data-source-select" data-action="data-source-select" data-src="${src.id}" aria-label="Include ${rec.name}" ${raw(selected?'checked':'')}></label></td>
      <th scope="row" id="p-data-src-${src.id}">${raw(U.escapeLiteral(rec.name))}</th><td>${sourcePreviewLink(src.id,[rec.system,rec.file?.name||rec.table].filter(Boolean).join(' · ')||rec.name,rec.version)}</td>
      <td>${role}</td><td>${rec.fields.length}</td>
      <td>${ui().button({label:'View details',ariaLabel:'View details for '+rec.name,action:'data-source-view',data:{src:src.id},variant:'secondary',size:'sm'})}</td>
    </tr>`;
  }
  function showSourceDetails(ctx,el){
    var rec=DM.sourceRecord(ctx.sys,el.dataset.src);
    if(!rec)return;
    ui().modal.open({title:rec.name,description:[rec.system,rec.table].filter(Boolean).join(' · '),secondary:'Close',
      body:sourceFieldDetails(rec)});
  }
  function mountSourceTable(ctx,el){
    var all=el.querySelector('[data-action="data-source-select-all"]');
    if(all)all.indeterminate=sourceSelection(ctx).length>0&&!all.checked;
  }
  function renderPrototypeSources(ctx, srcs) {
    var ids=sourceSelection(ctx),candidate=Object.assign({},ctx.sys,{data:Object.assign({},ctx.sys.data,{selectedSourceIds:ids})});
    var reasons=AIAE.preview?[]:DM.sourceReadiness(candidate,true),basis=DM.mappingBasis(ctx.sys);
    return h`<div class="p-data-sources-page data-sources-modern"><header class="data-sources-heading" data-tour="data-page-intro"><div><h2>Source systems <span>${srcs.length}</span></h2><p>Select the sources to include in field mapping. To add or update an input, attach it in Conversation.</p></div>${ui().button({label:'Open project files',action:'shell-toggle-explorer',variant:'secondary',size:'sm',icon:'folder'})}</header>
      <div class="c-table-wrap data-source-table" data-tour="source-grid" role="region" aria-label="Source systems" tabindex="0"><table class="c-table"><caption class="sr-only">Sources for field mapping</caption>
        <thead><tr><th scope="col"><label class="data-source-select-all"><input type="checkbox" data-action="data-source-select-all" ${raw(srcs.length&&ids.length===srcs.length?'checked':'')} ${raw(!srcs.length?'disabled':'')}>Select all</label></th>
          <th scope="col">Source name</th><th scope="col">System / file</th><th scope="col">Role</th><th scope="col">Fields</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
        <tbody>${srcs.map(function(src){return sourceRow(ctx,src,ids.indexOf(src.id)!==-1);})}</tbody></table></div><div data-tour="discovery-panel" hidden></div>
      <footer class="data-source-approval" data-tour="data-source-readiness"><div><strong>Review sources</strong><span>${ids.length} of ${srcs.length} selected · Field mapping is next</span>${reasons.length?h`<p>${reasons[0]}</p>`:''}</div><div class="u-pkg-actions">${ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'})}${ui().button({label:'Approve',variant:'approve',action:'data-approve-sources',data:{project:ctx.sys.id,basis:basis},disabled:!!reasons.length||!ctx.user||!ids.length,disabledReason:reasons[0]})}</div></footer>
    </div>`;
  }
  function renderSources(ctx) {
    var s0 = simState(ctx, 'The data sources'); if (s0) return s0;
    if (!AIAE.preview && !upstreamReady(ctx)) return ui().lockedState({title:'Data sources are waiting for approved requirements',reason:'Approve the current Requirements before preparing Data sources.',href:ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review'}),hrefLabel:'Review requirements'});
    if (preparationPending(ctx)) return preparationView(ctx);
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx) || AIAE.preview;
    var srcs = DM.sourceList(ctx.sys);
    if(AIAE.prototypeApprovalsOpen)return renderPrototypeSources(ctx,DM.allSources(ctx.sys));
    var blockers=DM.sourceReadiness(ctx.sys), ready=!blockers.length;

    return h`<div class="p-data-sources-page">
      <article class="p-context-package-doc p-data-sources-doc" aria-labelledby="p-data-sources-title">
        <header class="p-context-package-doc__cover" data-tour="data-page-intro">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data · Sources and mapping</span>
            <h2 id="p-data-sources-title">Source systems</h2>
            <p class="u-pkg-cover__sub">Check that each system has an owner, a field list and permitted access before mapping. These source definitions describe the design; live systems are not connected here.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Systems</dt><dd>${srcs.length}</dd></div>
              <div><dt>Reviewed</dt><dd>${n.sourcesConfirmed}/${n.sourcesTotal}</dd></div>
              <div><dt>Need input</dt><dd>${srcs.length - n.sourcesConfirmed}</dd></div>
            </dl>
          </div>
        </header>

        <div class="p-data-sources-doc__toolbar">
          <div class="p-data-sources-doc__toolbar-title">
            <h3 id="p-data-src-h">Systems AIAE found <span class="p-data-count">${srcs.length}</span></h3>
            <p>Open a system to review its origin, field evidence, owner and permitted access before confirming it.</p>
          </div>
          <div class="p-data-sources-doc__toolbar-actions">
            ${ro ? '' : h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="data-add-source">${icon('plus', { size: 14 })}<span>Add data source</span></button>`}
          </div>
        </div>

        <div class="p-data-source-readiness-note" role="status">${icon(ready ? 'check-circle' : 'alert-triangle',{size:16})}<div><strong>${ready ? 'Sources are ready for mapping' : (srcs.length - n.sourcesConfirmed)+' systems still need review before mapping'}</strong><p>${ready ? 'The current source versions have their required review.' : 'Open each source to review its field list, owner and permitted use. Confirming a source records its review; it does not approve the Data stage.'}</p></div></div><section class="p-data-source-register" data-tour="source-grid" aria-label="Source systems"><div class="p-data-source-register__head"><span>System</span><span>Role</span><span>Fields</span><span>Owner</span><span>Access</span><span></span></div>${srcs.map(function (src) { return sourceCard(ctx, src, ro); })}</section>

        <div data-tour="discovery-panel" hidden></div>

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="data-source-readiness">
          <div>
            <strong>${ready ? 'Sources ready for mapping' : 'Source review is incomplete'}</strong>
            <span>${ready ? 'Current source versions and upstream decisions are ready.' : 'Review each source individually. This does not approve the full Data stage.'}</span>
            ${blockers.length ? h`<details class="p-data-src-blockers"><summary>${blockers.length} items need attention</summary><ul>${blockers.map(function(reason){return h`<li>${reason}</li>`;})}</ul></details>` : ''}
          </div>
          <div class="u-pkg-actions">
            ${ro ? '' : ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'})}
            ${ui().button({label:'Continue to Field mapping',iconRight:'arrow-right',variant:'primary',action:'data-continue-sources',disabled:!ready,disabledReason:blockers[0] || null})}
          </div>
        </footer>
      </article>
    </div>`;
  }

  /* ------------------------------------------------------------ mapping view */
  function mapData(ctx) {
    var c = lib(ctx), s = slice(ctx);
    var maps = displayMappingMaps(ctx);
    var v=mappingSelected(ctx), fs={};
    DM.scopeFields(c).forEach(function(ref){var mine=maps.filter(function(m){return m.from===ref;});fs[ref]={state:mine.some(function(m){return m.status==='conflict';}) ? 'conflict' : mine.length ? 'mapped' : v && v.exclusions[ref] ? 'not-needed' : 'unmapped',mapping:mine[0],all:mine};});
    var reqOpen = arr(c.map.required).filter(function(r){return !maps.some(function(m){return m.to===r.field && m.status==='confirmed';}) && !(v && v.rules[r.field] && v.rules[r.field].reviewed);});
    var reqAll = arr(c.map && c.map.required);
    var nodes = arr(c.map && c.map.nodes).map(function (n) {
      return {
        id: n.id, title: n.title, subtitle: n.subtitle, icon: n.icon, outOfScope: n.outOfScope, note: n.note, more: n.more, moreNote: n.moreNote,
        collapsed: !!ui$.collapsed[n.id],
        fields: arr(n.fields).map(function (f) {
          var ref = n.id + '.' + f.id, x = fs[ref] || {};
          return { ref: ref, id: f.id, label: f.label, type: f.type, pii: f.pii, state: x.state || 'mapped', status: x.mapping ? x.mapping.status : null, note: s.notNeeded[ref] || '' };
        })
      };
    });
    var order = (c.map && c.map.targetOrder) || arr(c.entities).map(function (e) { return e.id; });
    var targets = order.map(function (id) { return DM.entityOf(c, id); }).filter(Boolean).map(function (e) {
      var fields = arr(e.fields).filter(function (f) {
        var ref = e.id + '.' + f.id;
        return maps.some(function (m) { return m.to === ref; }) || reqAll.some(function (r) { return r.field === ref; }) || (!f.prov && !f.pk);
      }).map(function (f) {
        var ref = e.id + '.' + f.id;
        var mine = maps.filter(function (m) { return m.to === ref; });
        var open = reqOpen.some(function (r) { return r.field === ref; });
        var rule = !!(v && v.rules[ref]);
        var worst = null;
        mine.forEach(function (m) { if (!worst || ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[m.status] || 0) > ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[worst] || 0)) worst = m.status; });
        return { ref: ref, id: f.id, label: f.label, tech: e.id + '.' + f.id, type: f.type, pii: f.pii, required: f.required, state: mine.length ? 'mapped' : (open ? 'none' : (rule ? 'rule' : 'default')), status: worst };
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, fields: fields };
    }).filter(function (t) { return t.fields.length; });
    var tray = {
      sources: Object.keys(fs).filter(function (r) { return fs[r].state === 'unmapped'; }).map(function (r) {
        var sp = DM.splitRef(r), node = DM.nodeOf(c, sp.node), u = arr(c.map.unmapped).filter(function (x) { return x.field === r; })[0];
        return { ref: r, label: (DM.sourceField(c,r) || {}).label || sp.field, system: node ? node.title : sp.node, hint: u ? u.why : '' };
      }),
      targets: reqOpen.map(function (r) { var sp = DM.splitRef(r.field), e = DM.entityOf(c, sp.node), f = DM.targetField(c, r.field); return { ref: r.field, label: f ? f.label : sp.field, entity: e ? e.title : sp.node, hint: r.why }; })
    };
    return {
      nodes: nodes, transforms: arr(c.map && c.map.transforms).filter(function(t){return maps.some(function(m){return (m.via || []).indexOf(t.id)>=0;});}).map(function(t){return Object.assign({},t,{title:t.title});}), targets: targets,
      edges: maps.map(function (m) { return { id: m.id, from: m.from, via: m.via, to: m.to, status: m.status, confidence: m.confidence, origin: m.origin }; }),
      tray: tray, selected: ui$.sel
    };
  }
  function currentSel(ctx) {
    if (ctx.params.item && ui$.selFromParam !== ctx.params.item) {
      ui$.selFromParam = ctx.params.item;
      var id = ctx.params.item;
      if (DM.byId(ctx.sys, id)) ui$.sel = { kind: 'mapping', id: id };
      else if (DM.sourceField(lib(ctx), id)) ui$.sel = { kind: 'field', id: id };
      else if (DM.targetField(lib(ctx), id)) ui$.sel = { kind: 'target', id: id };
    }
    return ui$.sel;
  }
  function samplesTable(rows, a, b) {
    if (!rows || !rows.length) return '';
    return h`<table class="p-data-insp__samples"><thead><tr><th scope="col">${a}</th><th scope="col">${b}</th></tr></thead><tbody>${rows.map(function (r) { return h`<tr><td>${r[0] || '(empty)'}</td><td>${r[1] || '(empty)'}</td></tr>`; })}</tbody></table>`;
  }
  function mappingReadOnly(ctx) { var v=DM.mappingVersion(ctx.sys);return !!(AIAE.preview || (ui$.mappingVersion && (!v || ui$.mappingVersion!==v.id)) || DM.currentMappingApproval(ctx.sys)); }
  function mappingSelected(ctx) { return DM.mappingVersion(ctx.sys,ui$.mappingVersion); }
  function mappingFieldLabel(label) { return String(label || '').replace(/_/g,' ').replace(/\b(id|sms|email|e164)\b/gi,function(word){return word.toLowerCase()==='email' ? 'email' : word.toUpperCase();}).replace(/^./,function(ch){return ch.toUpperCase();}); }
  function mappingToolbar(ctx) {
    var v=mappingSelected(ctx), store=slice(ctx).mapping, ro=mappingReadOnly(ctx);
    return h`<div class="p-mapping-toolbar"><div><strong>${v ? 'Version '+v.id : 'In review'}</strong><span>${v ? (ro ? 'Approved version' : 'Editable draft')+' · '+(person(v.by) || 'Local preparation') : 'Review source-to-target decisions'}</span></div><div class="u-pkg-actions">
      ${!AIAE.preview ? ui().button({label:'Refresh inputs',action:'data-mapping-refresh',variant:'secondary',size:'sm'}) : ''}
      ${!AIAE.preview && v ? ui().button({label:'New draft',action:'data-mapping-draft',variant:'secondary',size:'sm'}) : ''}
      ${v ? ui().button({label:'Compare versions',action:'data-mapping-view-compare',variant:'tertiary',size:'sm'}) : ''}
    </div></div>`;
  }
  function mappingPanel(ctx) {
    var v=mappingSelected(ctx), c=DM.mappingContent(ctx.sys,ui$.mappingVersion), maps=v ? v.maps : displayMappingMaps(ctx), ro=mappingReadOnly(ctx), reasons=DM.mappingReasons(ctx.sys), store=slice(ctx).mapping;
    return h`<section class="p-mapping-review" aria-label="Mapping decisions">
      <div class="p-mapping-section-head"><div><span class="p-mapping-kicker">REVIEW WORKSPACE</span><h3>Field decisions</h3><p>Explore fields by source. Review contracts separately from the diagram.</p></div><span class="p-data-count">${DM.scopeFields(c).length} fields</span></div>
      ${reasons.length ? h`<details class="p-mapping-disclosure p-mapping-holds ${!v ? 'is-reference' : ''}"><summary><span>${icon(!v ? 'info' : 'alert-triangle',{size:16})}${!v ? 'Before approving' : reasons.length+' current release holds'}</span><span class="p-mapping-summary-hint">${!v ? reasons.length+' prerequisites' : 'View review items'}</span></summary><ul>${reasons.map(function(reason){return h`<li>${reason}</li>`;})}</ul></details>` : h`<p class="p-mapping-notice">All local mapping decisions reviewed. Runtime validation has not been executed.</p>`}
      <div class="p-mapping-groups">${c.map.nodes.map(function(node){return h`<details class="p-mapping-disclosure p-mapping-source"><summary><span>${icon(node.icon || 'database',{size:17})}${node.title}</span><span class="p-mapping-summary-hint">${node.fields.length} fields</span></summary><ul class="p-mapping-fields">${node.fields.map(function(f){var ref=node.id+'.'+f.id, mine=maps.filter(function(m){return m.from===ref;}), ex=v && v.exclusions[ref];return h`<li class="p-mapping-field"><div class="p-mapping-field__name"><strong>${mappingFieldLabel(f.label)}</strong><span>${f.type}${f.pii ? ' · personal data' : ''}</span></div><div class="p-mapping-field__decisions">
        ${mine.map(function(m){var target=DM.targetField(c,m.to);return h`<div class="p-mapping-route"><span class="p-mapping-route__arrow">→</span><div><strong>${target ? target.label : m.to}</strong><code>${m.to}</code></div><span class="p-mapping-state ${m.status==='conflict' ? 'is-conflict' : m.status==='confirmed' ? 'is-confirmed' : ''}">${!v ? (m.status==='conflict' ? 'Conflict' : 'Proposal') : m.status}</span></div>${v ? h`<div class="p-mapping-field__actions">${ui().button({label:ro ? 'View contract' : 'Review contract',action:'data-mapping-inspect',data:{id:m.id,from:ref,to:m.to,mode:'map'},variant:'secondary',size:'sm'})}${!ro ? ui().button({label:'Remove mapping',action:'data-mapping-remove',data:{id:m.id},variant:'tertiary',size:'sm'}) : ''}</div>` : h`<details class="p-mapping-proposal"><summary>Proposal details</summary><p>Review conversion decisions and source permissions before approval.</p><code>${m.id} · ${ref} → ${m.to}</code>${m.precedence ? h`<p>Reference precedence: ${m.precedence}</p>` : ''}</details>`}`;})}
        ${!mine.length && !ex ? h`<span class="p-mapping-muted">${v ? 'No mapping recorded' : 'No reference proposal'}</span>` : ''}
        ${ex ? h`<p>Excluded: ${ex.contract.reason}</p>${!ro ? ui().button({label:'Undo exclusion',action:'data-mapping-undo',data:{from:ref,mode:'undo-exclude'},variant:'tertiary',size:'sm'}) : ''}` : ''}
        ${!ro ? h`<div class="p-mapping-field__actions">${ui().button({label:'Connect field',action:'data-mapping-inspect',data:{from:ref,mode:'map'},variant:'secondary',size:'sm'})}${!ex ? ui().button({label:'Record exclusion',action:'data-mapping-inspect',data:{from:ref,mode:'exclude'},variant:'tertiary',size:'sm'}) : ''}</div>` : ''}
        ${v ? h`<details class="p-mapping-proposal"><summary>Source details</summary><code>${ref}</code><p>Source Version ${f.sourceVersion} · ${f.permittedUse || 'Permitted use not recorded'}</p>${mine.map(function(m){return h`<p>${m.id}${m.precedence ? ' · precedence: '+m.precedence : ''}</p>`;})}</details>` : ''}
      </div></li>`;})}</ul></details>`;})}</div>
      <details class="p-mapping-disclosure p-mapping-targets"><summary><span>${icon('shield',{size:17})}Required target decisions</span><span class="p-mapping-summary-hint">${c.map.required.length} targets</span></summary><ul class="p-mapping-fields">${c.map.required.map(function(r){var rule=v && v.rules[r.field], target=DM.targetField(c,r.field), confirmed=maps.some(function(m){return m.to===r.field && m.status==='confirmed';});return h`<li class="p-mapping-field"><div class="p-mapping-field__name"><strong>${target ? target.label : r.field}</strong><code>${r.field}</code></div><div class="p-mapping-field__decisions"><span class="p-mapping-state">${rule ? 'Safe hold recorded' : confirmed ? 'Reviewed mapping' : !v ? 'Required field' : 'Decision required'}</span><p>${rule ? rule.contract.reason : r.why}</p>${v ? h`<div class="p-mapping-field__actions">${ui().button({label:ro ? 'View hold contract' : 'Review safe hold',action:'data-mapping-inspect',data:{to:r.field,mode:'hold'},variant:'secondary',size:'sm'})}${!ro && rule ? ui().button({label:'Undo hold',action:'data-mapping-undo',data:{to:r.field,mode:'undo-hold'},variant:'tertiary',size:'sm'}) : ''}</div>` : ''}</div></li>`;})}</ul></details>
      ${store && store.reviews.length ? h`<details class="p-mapping-disclosure"><summary>Recorded reviews</summary><ul>${store.reviews.map(function(r){return h`<li>Version ${r.version} · ${person(r.by)} · ${new Date(r.at).toISOString()}</li>`;})}</ul></details>` : ''}
    </section>`;
  }
  function mappingEdit(ctx, data) {
    var v=mappingSelected(ctx);if(!v){ui().toast({tone:'warning',text:'Prepare the mapping version to record contract decisions.'});return;}
    var opts=DM.mappingOptions(ctx.sys), project=ctx.sys.id, ro=mappingReadOnly(ctx), c=v.content, mode=data.mode || 'map';
    var m=U.clone(mode==='hold' ? v.rules[data.to] || {to:data.to} : mode==='exclude' ? v.exclusions[data.from] || {from:data.from} : v.maps.filter(function(m){return m.id===data.id;})[0] || {from:data.from,to:data.to});
    var con=m.contract || {}, choices=[];
    c.entities.forEach(function(e){e.fields.forEach(function(f){choices.push({ref:e.id+'.'+f.id,type:f.type});});});
    var labels={type:'Target type (exact)',precision:'Length / precision',unit:'Unit',allowedValues:'Allowed values',required:'Required treatment',nulls:'Null treatment',empty:'Empty treatment',defaultValue:'Default (none if no approved default)',format:'Format',timezone:'Timezone',conversion:'Conversion',failure:'Failure / hold reason',reference:'Source / rule reference',reason:'Decision reason / exclusion justification'};
    ui().sheet.open({title:(ro ? 'View ' : 'Review ')+(mode==='hold' ? 'required-target safe hold' : mode==='exclude' ? 'source exclusion' : 'mapping contract'),description:'Version '+v.id+' · '+(m.id || m.from || m.to),width:680,
      body:h`<div class="c-form-stack" id="p-data-contract-editor"><p>${mode==='hold' ? 'A safe hold produces no output. Record nulls: hold; empty: hold; default: none; conversion: hold; no output. Missing owner decisions remain blocking.' : 'Record explicit decisions. For non-applicable properties enter N/A: followed by the reason. No samples are executed.'}</p>
        ${m.from ? h`<p>Source: ${DM.refLabel(c,m.from)}</p>` : ''}
        ${mode==='map' ? h`<label class="c-field"><span class="c-field__label">Target column</span><select name="target" class="c-select" ${ro ? raw('disabled') : ''}>${choices.map(function(t){return h`<option value="${t.ref}" ${t.ref===m.to ? raw('selected') : ''}>${t.ref} (${t.type})</option>`;})}</select></label>` : h`<p>${m.to || m.from}</p>`}
        ${mode==='map' ? ui().input({name:'precedence',label:'Conflict precedence (exact winning source reference)', placeholder: 'CRM.LEADS.CONSENT_STATUS',value:m.precedence || ''}) : ''}
        ${DM.CONTRACT_KEYS.map(function(key){return h`<label class="c-field"><span class="c-field__label">${labels[key]}</span><textarea class="c-input" name="${key}" rows="2" ${ro ? raw('readonly') : ''}>${con[key] || ''}</textarea></label>`;})}
        ${ui().input({name:'pendingOwner',label:'Missing-input owner (leave empty when resolved)', placeholder: 'Data Operations',value:con.pendingOwner || ''})}
        ${ui().input({name:'pendingAction',label:'Missing-input action (leave empty when resolved)', placeholder: 'Confirm the consent field mapping with the Data Owner.',value:con.pendingAction || ''})}
        <p id="p-data-contract-error" role="alert"></p>
      </div>`,primary:ro ? 'Close' : 'Save reviewed decision',secondary:ro ? null : 'Cancel',onPrimary:function(){
        if(ro)return true;
        var box=document.getElementById('p-data-contract-editor');if(!box)return false;
        var cx=AIAE.ctx();if(!cx.sys || cx.sys.id!==project){box.querySelector('[role=alert]').textContent='This editor belongs to another project.';return false;}
        var next=U.clone(m);next.contract={};DM.CONTRACT_KEYS.concat(['pendingOwner','pendingAction']).forEach(function(k){next.contract[k]=box.querySelector('[name='+k+']').value.trim();});
        if(mode==='map'){next.to=box.querySelector('[name=target]').value;next.precedence=box.querySelector('[name=precedence]').value.trim();}
        var result;commit(cx,'Save mapping decision',function(sys){result=DM.saveMappingDecision(sys,next,mode,opts);});
        if(!result || !result.ok){box.querySelector('[role=alert]').textContent=result && result.reason || 'Decision not saved.';return false;}
        ui$.mappingVersion=null;after(cx,'Reviewed decision saved in Version '+result.version.id+'.');return true;
      }});
  }
  function inspector(ctx) {
    var sel=currentSel(ctx);if(!sel)return '';
    var c=lib(ctx), maps=displayMappingMaps(ctx), m=sel.kind==='mapping' && maps.filter(function(m){return m.id===sel.id;})[0], v=mappingSelected(ctx), ro=mappingReadOnly(ctx);
    return h`<aside class="d-inspector p-data-insp" data-tour="mapping-inspector" aria-label="Mapping details"><div class="d-inspector__head"><h2>${v ? 'Field contract' : 'Mapping proposal'}</h2>${ui().button({label:'Close details',action:'data-select-clear',variant:'tertiary',size:'sm'})}</div><div class="d-inspector__body"><span class="p-mapping-state">${v ? (m ? m.status : 'Field details') : 'Pending review'}</span><dl class="p-data-insp__dl">${m ? h`<div><dt>Source field</dt><dd>${DM.refLabel(c,m.from)}<code>${m.from}</code></dd></div><div><dt>Target column</dt><dd>${DM.refLabel(c,m.to)}<code>${m.to}</code></dd></div>` : h`<div><dt>Selected field</dt><dd>${DM.refLabel(c,sel.id)}<code>${sel.id}</code></dd></div>`}</dl>${!v ? h`<p class="p-mapping-notice">This is an illustrative proposal. A saved version is needed to review conversion rules and record decisions.</p>` : sel.kind==='target' && !c.map.required.some(function(r){return r.field===sel.id;}) ? h`<p>Select a source field to connect it to this target.</p>` : ui().button({label:ro ? 'View contract' : 'Review contract',action:'data-mapping-inspect',data:m ? {id:m.id,mode:'map'} : sel.kind==='target' ? {to:sel.id,mode:'hold'} : {from:sel.id,mode:'map'},variant:'secondary',size:'sm'})}</div></aside>`;
  }
  function dataViewTabs(kind, label, active, labels) {
    var prefix = 'data-' + kind;
    return ui().tabs({
      id: prefix + '-tab', label: label, active: active, action: prefix + '-tab-view',
      items: Object.keys(labels).map(function (key) {
        return {key: key, label: labels[key], panel: prefix + '-panel-' + key, data: {tab: key}};
      })
    });
  }
  function mappingTabs() {
    return dataViewTabs('mapping', 'Mapping view', ui$.mappingTab, {diagram: 'Diagram', list: 'List by system', excel: 'Excel view'});
  }
  function mappingRules(c, m) {
    return arr(m.via).map(function (id) {
      var t = DM.transformOf(c,id);
      return t ? [t.title,t.rule,t.extra].filter(Boolean).join(' — ') : id;
    });
  }
  var mappingRowColumns = [
    {key:'source',label:'Source system'}, {key:'field',label:'Source field'}, {key:'rules',label:'Transformation'},
    {key:'target',label:'Target entity'}, {key:'column',label:'Target field'}, {key:'status',label:'Status'}
  ];
  function mappingRow(c, from, to, mapping, status) {
    var source = from && DM.nodeOf(c,DM.splitRef(from).node);
    var field = from && DM.sourceField(c,from);
    var target = to && DM.entityOf(c,DM.splitRef(to).node);
    return {
      source: source && source.title,
      sourceId: source && (source.source || source.id),
      sourceVersion: field && field.sourceVersion,
      field: field && field.label || from,
      rules: mapping && (mappingRules(c,mapping).join(' · ') || (mapping.contract || {}).conversion || 'No transformation listed'),
      target: target && target.title,
      column: to && (DM.targetField(c,to) || {}).label || to,
      status: mapping ? mappingFieldLabel(mapping.status) : status,
      kind: mapping ? 'mapping' : from ? 'field' : 'target',
      ref: mapping ? mapping.id : from || to,
      from: from
    };
  }
  function mappingRows(ctx, c, maps) {
    var version = mappingSelected(ctx), diagram = mapData(ctx);
    var rows = maps.map(function (m) { return mappingRow(c,m.from,m.to,m); });
    diagram.nodes.forEach(function (node) { node.fields.forEach(function (f) {
      if (!maps.some(function (m) { return m.from===f.ref; })) {
        rows.push(mappingRow(c,f.ref,null,null,node.outOfScope ? 'Out of scope' : f.state==='not-needed' ? 'Excluded' : 'Not mapped'));
      }
    }); });
    diagram.targets.forEach(function (entity) { entity.fields.forEach(function (f) {
      if (!maps.some(function (m) { return m.to===f.ref; })) {
        rows.push(mappingRow(c,null,f.ref,null,version && version.rules[f.ref] ? 'Recorded rule' : 'No source mapped'));
      }
    }); });
    return rows;
  }
  function mappingExcelView(ctx, c, maps) {
    var columns=mappingRowColumns.map(function(col){return col.key!=='source'?col:Object.assign({},col,{render:function(row){return row.sourceId?sourcePreviewLink(row.sourceId,row.source,row.sourceVersion):null;}});});
    return h`<section id="data-mapping-panel-excel"${raw(AIAE.prototypeApprovalsOpen ? ' aria-label="Field mapping spreadsheet"' : ' role="tabpanel" aria-labelledby="data-mapping-tab-excel"')}>${ui().table({
      className:'p-mapping-sheet',caption:'Field mappings',captionHidden:true,rows:mappingRows(ctx,c,maps),
      columns:columns.concat({label:'Details',render:function (r) {
        return ui().button({label:'View details',size:'sm',variant:'secondary',action:'data-mapping-detail-view',data:{kind:r.kind,id:r.ref}});
      }})
    })}</section>`;
  }
  function mappingSourceFile(ctx, c, node, version) {
    if (!node) return null;
    var source = arr(c.sources).find(function (entry) { return entry.id === node.source || entry.id === node.id; });
    var record = sourceVersionRecord(ctx,source ? source.id : node.source || node.id,version);
    var table = source && source.table;
    var name = record && record.file && record.file.name ||
      (table && /\.(xlsx?|xlsm|xlsb|csv|tsv|jsonl?|ndjson|parquet|txt|zip)$/i.test(table) ? table : null);
    return name ? sourcePreviewLink(source ? source.id : node.source || node.id,name,version) : null;
  }
  function mappingRowDetails(ctx, c, row) {
    var details = mappingRowColumns.map(function (col) { return {label:col.label,value:row[col.key],empty:'Not applicable'}; });
    var node = row.from && DM.nodeOf(c,DM.splitRef(row.from).node);
    var field = row.from && DM.sourceField(c,row.from);
    details.splice(1,0,{label:'Source file name',value:mappingSourceFile(ctx,c,node,field && field.sourceVersion),
      empty:row.from ? 'No file recorded' : 'No source mapped'});
    return ui().dl(details);
  }
  function showMappingDetail(ctx, kind, id) {
    var c=lib(ctx), maps=displayMappingMaps(ctx), version=mappingSelected(ctx);
    var obj, related, fields=[], decision, row;
    switch (kind) {
      case 'connections':
        related=maps.filter(function(m){return id.includes(m.id);});
        if (!related.length) return;
        obj={title:related.length===1 ? related[0].id : 'Connected mappings'};
        id=related.map(function(m){return m.id;}).join(', ');
        break;
      case 'mapping': obj=maps.find(function(m){return m.id===id;}); related=obj?[obj]:[]; break;
      case 'transform': obj=DM.transformOf(c,id); related=maps.filter(function(m){return arr(m.via).includes(id);}); break;
      case 'source': obj=DM.nodeOf(c,id); related=maps.filter(function(m){return DM.splitRef(m.from).node===id;}); break;
      case 'entity': obj=DM.entityOf(c,id); related=maps.filter(function(m){return DM.splitRef(m.to).node===id;}); break;
      case 'field': obj=DM.sourceField(c,id); related=maps.filter(function(m){return m.from===id;}); decision=version && version.exclusions[id]; break;
      case 'target': obj=DM.targetField(c,id); related=maps.filter(function(m){return m.to===id;}); decision=version && version.rules[id]; break;
      default: return;
    }
    if (!obj) return;
    function fact(label,value) { if (value) fields.push({label:label,value:value}); }
    fact('Reference',id);
    if ((kind==='field' || kind==='target') && !related.length) {
      row = mappingRows(ctx,c,maps).find(function (item) { return item.kind===kind && item.ref===id; });
    }
    if (kind==='source') fact('Source file name',mappingSourceFile(ctx,c,obj,obj.fields[0] && obj.fields[0].sourceVersion) || 'No file recorded');
    if (kind==='field' && !row && !related.length) fact('Source system',DM.nodeOf(c,DM.splitRef(id).node).title);
    if (kind==='target' && !row && !related.length) fact('Target entity',DM.entityOf(c,DM.splitRef(id).node).title);
    fact('Description',obj.subtitle || obj.meaning || obj.description || obj.desc);
    fact('Data type',obj.type); fact('Technical name',obj.tech); fact('Rule',obj.rule);
    fact('Additional information',obj.extra); fact('Notes',obj.note); fact('Other fields',obj.moreNote);
    fact('Requirement',obj.req); fact('Permitted use',obj.permittedUse);
    if(obj.required)fact('Required','Yes');
    if(obj.pii)fact('Personal data','Yes');
    if(obj.fields)fact('Fields',obj.fields.map(function(f){return f.label===f.id ? f.id : f.label+' ('+f.id+')';}).join(', '));
    function contract(record) {
      if(!record || !record.contract)return '';
      return ui().dl(Object.entries(record.contract).filter(function(pair){return pair[1];}).map(function(pair){
        return {label:mappingFieldLabel(pair[0].replace(/([a-z])([A-Z])/g,'$1 $2')),value:String(pair[1])};
      }));
    }
    var body=h`<div class="p-mapping-detail">${ui().dl(fields)}
      ${row ? mappingRowDetails(ctx,c,row) : ''}${contract(decision)}
      ${related.map(function(m){return h`<section>
        ${kind!=='mapping' ? h`<h3>${m.id}</h3>` : ''}
        ${mappingRowDetails(ctx,c,mappingRow(c,m.from,m.to,m))}
        ${ui().dl([{label:'Field references',value:m.from+' → '+m.to}])}
        ${[m.rationale,m.issue,m.precedence,m.rule].filter(Boolean).map(function(text){return h`<p>${text}</p>`;})}
        ${contract(m)}${samplesTable(m.samples,'Source example','Target example')}</section>`;})}
      ${!related.length && !row ? h`<p>No mapping recorded for this item.</p>` : ''}</div>`;
    ui().modal.open({title:obj.title || obj.label || id,description:'Field mapping',body:body,form:false,size:'lg',secondary:'Close'});
  }
  function prototypeMappingView(ctx, c, version, maps) {
    var current=DM.mappingVersion(ctx.sys),approved=DM.currentMappingApproval(ctx.sys)&&version&&current&&version.id===current.id;
    var historical=version&&current&&version.id!==current.id,fields=DM.scopeFields(c),sources=arr(c.map.nodes);
    var blockers=AIAE.preview?[]:DM.sourceReadiness(ctx.sys),stale=version&&version.basis!==DM.mappingBasis(ctx.sys);
    return h`<div class="p-data-sources-page data-mapping-modern"><header class="data-mapping-heading" data-tour="data-page-intro"><div><h2>Field mapping</h2><p>${sources.length} systems · ${fields.length} source fields · ${maps.length} mappings</p><p>Select a source name in Excel view to preview it. Use Request changes to revise a mapping or Conversation to attach an updated file.</p></div><span class="data-mapping-version">${version?'Version '+version.id:'Preview'}</span></header>
      ${ui().segmented({name: 'mapping-view', label: 'Field mapping view', className: 'data-mapping-switch',
        active: ui$.mappingTab, action: 'data-mapping-toggle-view',
        items: [{key: 'diagram', label: 'Diagram'}, {key: 'excel', label: 'Excel view'}]})}
      ${ui$.mappingTab==='excel' ? mappingExcelView(ctx,c,maps) : h`<section class="data-mapping-diagram" id="data-mapping-panel-diagram" aria-label="Field mapping diagram"><div class="p-data-map-container"><div class="p-data-map-host" data-map-host></div></div></section>`}
      <footer class="data-source-approval" data-tour="decision-bar"><div><strong>${approved?'Field mapping approved':'Review mapping'}</strong><span>${version?'Version '+version.id+' · ':''}Data flow is next</span>${blockers.length?h`<p>${blockers[0]}</p>`:''}</div><div class="u-pkg-actions">${!approved?h`${ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'})}${ui().button({label:'Approve',variant:'approve',action:'data-approve-mapping',data:{project:ctx.sys.id,version:version&&version.id,basis:DM.mappingBasis(ctx.sys)},disabled:!ctx.user||!AIAE.preview&&(!version||historical||!AIAE.prototypeApprovalsOpen&&(!!blockers.length||!!stale)),disabledReason:blockers[0]||(stale?'Review the current mapping inputs.':historical?'Select the current mapping version.':null)})}`:''}</div></footer>
    </div>`;
  }
  function renderMapping(ctx) {
    presentationFor(ctx);
    if (preparationPending(ctx)) return preparationView(ctx);
    var s0 = simState(ctx, 'The field mapping'); if (s0) return s0;
    if (matchRunning(ctx)) {
      return stepLoaderView(ctx, {
        jobKey: 'data.match',
        title: 'Matching fields & mapping schemas in progress',
        subtitle: 'Preparing reviewed field lists and applicable reference proposals for human review.',
        agent: 'data-mapping',
        agentTitle: 'Data Mapping agent',
        agentDesc: 'Prepares local reference proposals; no model or sample validation runs',
        tourKey: 'mapping-canvas'
      });
    }
    if (!slice(ctx).matched && !DM.mappingVersion(ctx.sys)) {
      return h`<div class="p-data-sources-page">
        <article class="p-context-package-doc p-data-mapping-doc" aria-labelledby="p-data-mapping-title">
          <header class="p-context-package-doc__cover" data-tour="data-page-intro">
            <div class="u-pkg-cover__left">
              <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
              <h2 id="p-data-mapping-title">Field Mapping & Transformation</h2>
              <p class="u-pkg-cover__sub">Map reviewed source fields to target columns with explicit local contract decisions.</p>
            </div>
          </header>
          <div class="p-data-match-empty">
            ${matchRunning(ctx) ? ui().agentCard({ job: AIAE.jobs.get(ctx.sys, 'data.match'), sys: ctx.sys }) : ui().emptyState({ illustration: 'sources', boxed: false, title: 'Match your fields', body: 'AIAE compares the field lists of your sources with the lead management data model and suggests a mapping for each field.', actions: [ui().button({ label: 'Match fields', icon: 'sparkles', variant: 'primary', action: 'data-match' })] })}
          </div>
        </article>
      </div>`;
    }
    var c = lib(ctx);
    var n = DM.counts(ctx.sys);
    var selected=mappingSelected(ctx);
    if(selected && selected.id!==(DM.mappingVersion(ctx.sys) || {}).id){var maps=selected.maps;n={mapped:maps.length,total:DM.scopeFields(c).length,conflicts:maps.filter(function(m){return m.status==='conflict';}).length,suggested:maps.filter(function(m){return m.status==='suggested';}).length,done:false};}
    var ro = mappingReadOnly(ctx);
    var isDone = n.done;
    var mapOk = DM.currentMappingApproval(ctx.sys) && selected && selected.id===DM.mappingVersion(ctx.sys).id;

    if(AIAE.prototypeApprovalsOpen)return prototypeMappingView(ctx,c,selected,displayMappingMaps(ctx));
    var refPreview=!selected, refMaps=displayMappingMaps(ctx);if(AIAE.preview&&(demoReviews[ctx.sys.id+':mapping']||{})[1]){n.conflicts=0;n.suggested=0;}
    return h`<div class="p-data-sources-page p-mapping-presentation">
      <article class="p-context-package-doc p-data-mapping-doc" aria-labelledby="p-data-mapping-title">
        <header class="p-mapping-cover" data-tour="data-page-intro"><div><span class="p-mapping-kicker">AIAE Data Design · Phase 3</span><h2 id="p-data-mapping-title">Field Mapping &amp; Transformation</h2><p>Map source fields to lead data entities and review the conversion rules that connect them.</p></div><dl class="p-mapping-metrics"><div><dt>${refPreview ? 'Source fields' : 'Reviewed mappings'}</dt><dd>${refPreview ? DM.scopeFields(c).length : selected.maps.filter(function(m){return m.status==='confirmed';}).length}</dd></div><div><dt>${refPreview ? 'Proposals' : 'Excluded fields'}</dt><dd>${refPreview ? refMaps.length : Object.keys(selected.exclusions).length}</dd></div><div><dt>${refPreview ? 'Conflicts' : 'Conflicts'}</dt><dd>${n.conflicts}</dd></div></dl></header>
        <section class="p-data-buildability" data-tour="mapping-buildability" aria-label="Can the data be built?"><div><span>Maps directly</span><strong>${refMaps.filter(function(m){return m.status!=='conflict' && !arr(m.via).length;}).length}</strong><p>Check the source and target meaning</p></div><div><span>Needs a conversion rule</span><strong>${refMaps.filter(function(m){return !!arr(m.via).length;}).length}</strong><p>Review the transformation contract</p></div><div><span>Needs a decision</span><strong>${refMaps.filter(function(m){return m.status==='conflict' || m.status==='suggested';}).length}</strong><p>${refPreview ? 'Review proposals before approval' : 'Resolve before approval'}</p></div></section>
        ${mappingTabs()}${mappingToolbar(ctx)}
        <section class="p-mapping-diagram" id="data-mapping-panel-diagram" role="tabpanel" aria-labelledby="data-mapping-tab-diagram"${raw(ui$.mappingTab!=='diagram' ? ' hidden' : '')} aria-label="Source to target overview"><div class="p-mapping-diagram__head"><div><h3>Source → target overview</h3><p>Select a field or connection to inspect its mapping contract.</p></div><span class="p-mapping-muted">${refPreview ? 'Source-to-target connections' : 'Local contract review'}</span></div><div class="p-data-map-container"><div class="p-data-map-host" data-map-host></div></div></section>
        <div class="p-data-mapping-list" data-tour="mapping-list" id="data-mapping-panel-list" role="tabpanel" aria-labelledby="data-mapping-tab-list"${raw(ui$.mappingTab!=='list' ? ' hidden' : '')}>${mappingPanel(ctx)}</div>
        ${ui$.mappingTab==='excel' ? mappingExcelView(ctx,c,refMaps) : ''}
        ${refPreview ? approvalCard(ctx, 'mapping') : h`        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${mapOk ? 'Field mapping approved' : (isDone ? 'Field Mapping ready to approve' : 'Review & sign off')}</strong>
            <span>${mapOk ? 'The field mapping is signed off on its own. The data-flow diagram and the ER diagram are approved separately.' : (isDone ? 'All local contracts reviewed. Runtime validation has not run. The configured Data Owner may approve.' : 'Confirm field mappings and conversion rules to unlock the Lead Data Flow view.')}</span>
          </div>
          <div class="u-pkg-actions">

            ${!ro && !mapOk ? ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'}) : ''}${!ro && !mapOk ? ui().button({label:'Approve',action:'data-approve-mapping',data:{version:DM.mappingVersion(ctx.sys) && DM.mappingVersion(ctx.sys).id,project:ctx.sys.id,basis:DM.mappingBasis(ctx.sys)},variant:'approve',disabled:!isDone || !ctx.user || !AIAE.canApproveAs(ctx.user.id,dataReviewer(ctx.sys)),disabledReason:DM.mappingReasons(ctx.sys)[0] || 'The configured Data Owner must approve.'}) : ''}
            ${mapOk ? ui().button({label:'Continue to Data Flow',action:'data-mapping-continue',variant:'primary'}) : ''}
          </div>
        </footer>
`}
      </article>
    </div>`;
  }
  function mountMapping(ctx, el) {
    var current=DM.mappingVersion(ctx.sys);
    if(AIAE.prototypeApprovalsOpen&&!AIAE.preview&&!DM.sourceReadiness(ctx.sys).length&&(!current||current.basis!==DM.mappingBasis(ctx.sys))&&!matchRunning(ctx)){
      setTimeout(function(){var latest=AIAE.ctx(),version=latest.sys&&DM.mappingVersion(latest.sys);if(latest.pageKey==='data'&&latest.view==='mapping'&&latest.sys.id===ctx.sys.id&&!DM.sourceReadiness(latest.sys).length&&(!version||version.basis!==DM.mappingBasis(latest.sys)))latest.jobs.start(latest.sys.id,'data.match');},0);return;
    }
    var host = el.querySelector('[data-map-host]');
    if (!host || !AIAE.widgets.mapping) return;
    var data = mapData(ctx);
    var insp = AIAE.prototypeApprovalsOpen?'':inspector(ctx);
    var sig = JSON.stringify(data) + '|' + String(insp) + '|' + host.clientWidth;
    if (host.__sig === sig && host.__mapping) return;
    host.__sig = sig;
    var m = AIAE.widgets.mapping.render(host, data, {
      id: 'p-data-map-' + ctx.sys.id, label: 'Field mapping: sources to the lead management data model', tour: 'mapping-canvas', trayTour: 'unmapped-tray',
      inspectorInset: insp ? 380 : 0,
      onSelectConnections: AIAE.prototypeApprovalsOpen ? function(ids){showMappingDetail(AIAE.ctx(),'connections',ids);} : null,
      compatible: function (a, b) { if(AIAE.prototypeApprovalsOpen||mappingReadOnly(AIAE.ctx()))return 'Read-only mapping review';return DM.compatible(lib(AIAE.ctx()), a, b) ? true : 'Different kind of value'; },
      onSelect: function (kind, id) { if(AIAE.prototypeApprovalsOpen)return showMappingDetail(AIAE.ctx(),kind,id);ui$.sel = { kind: kind, id: id }; AIAE.ctx().rerender(); },
      onToggleNode: function (id) { ui$.collapsed[id] = !ui$.collapsed[id]; AIAE.ctx().rerender(); },
      onConnect: function (from, to) {
        var cx = AIAE.ctx(); var made = null;
        if(!AIAE.prototypeApprovalsOpen&&!mappingReadOnly(cx))mappingEdit(cx,{from:from,to:to,mode:'map'});
        if (made) { ui$.sel = { kind: 'mapping', id: made.id }; ui().toast({ tone: 'success', text: 'Mapped ' + from.split('.').pop() + ' to ' + DM.refLabel(lib(cx), to) + '.' }); }
      }
    });
    host.__mapping = m;
    var canvas = host.querySelector('.p-data-map__canvas');
    if (insp && canvas) {
      canvas.insertAdjacentHTML('beforeend', String(insp));
      if (m && m.focus && ui$.sel) { try { m.focus(ui$.sel.kind, ui$.sel.id); } catch (e) { /* not on canvas */ } }
    }
  }

  /* ------------------------------------------------------------ flow view */
  var STAGE_LABEL = { capture: 'Capture', match: 'Match', consent: 'Consent check', routing: 'Journey', nurture: 'Lead Management', priority: 'Priority', handoff: 'Handoff' };
  function selectedFlow(ctx) {return DM.flowVersion(ctx.sys,ui$.flowVersion);}
  function flowReadOnly(ctx) {var current=DM.flowVersion(ctx.sys),v=selectedFlow(ctx);return !!(AIAE.preview || !v || !AIAE.prototypeApprovalsOpen&&(!DM.currentMappingApproval(ctx.sys) || v.basis!==DM.flowBasis(ctx.sys)) || (current && current.id!==v.id) || DM.currentFlowApproval(ctx.sys));}
  function flowSpec(ctx) {
    var v=selectedFlow(ctx), cards=[],edges=[],stages=v ? v.stages : [], sourceIds={}, targetIds={};
    stages.forEach(function(stage){
      var sid='stage-'+stage.id,held=DM.flowStageHeld(v,stage);
      cards.push({id:sid,lane:'sys',stage:stage.id,title:stage.title,body:(stage.reviewed ? 'Reviewed contract' : 'Proposal')+' · '+(stage.mode==='excluded' ? 'excluded' : held ? 'no-output hold' : stage.mode)+' · '+(stage.purpose || 'Consuming process needs owner review'),tone:stage.mode==='hold' ? 'decision' : 'data'});
      stage.mappingIds.forEach(function(id){var mapping=v.lineage.maps.filter(function(m){return m.id===id;})[0];if(!mapping)return;
        var src='source-'+stage.id+'-'+mapping.sourceRecord,node=v.lineage.nodes.filter(function(n){return n.id===mapping.sourceRecord;})[0];
        if(!sourceIds[src]){sourceIds[src]=true;cards.push({id:src,lane:'src',stage:stage.id,title:node ? node.title : mapping.sourceRecord,body:'Source Version '+mapping.sourceVersion+' · reviewed field definitions',tone:'data'});}
        edges.push({from:src,to:sid,kind:'data',label:mapping.sourceField+' · '+mapping.id});
      });
      if(stage.mode==='process' && !held)stage.outputTargets.forEach(function(ref){var tid='target-'+stage.id+'-'+ref;if(!targetIds[tid]){targetIds[tid]=true;cards.push({id:tid,lane:'dst',stage:stage.id,title:ref,body:'Intended output contract; not executed',tone:'data'});}edges.push({from:sid,to:tid,kind:'data'});});
      else if(held && stage.mode!=='excluded'){var hold='hold-'+stage.id;cards.push({id:hold,lane:'dst',stage:stage.id,title:'No output',body:stage.failure || 'Held until required inputs and rules are resolved',tone:'decision'});edges.push({from:sid,to:hold,kind:'data',label:'Hold'});}
      if(stage.mode==='process' && !held && stage.connection!=='none'){var destination='interface-'+stage.id;cards.push({id:destination,lane:'dst',stage:stage.id,title:stage.interfaceRef,body:stage.connection+' · human-recorded, not tested here',tone:'system'});edges.push({from:sid,to:destination,kind:'data',label:'Intended handoff contract'});}
      stage.dependsOn.forEach(function(id){edges.push({from:'stage-'+id,to:sid,kind:'control',label:'Depends on'});});
      stage.branches.forEach(function(branch){edges.push({from:sid,to:'stage-'+branch.to,kind:'control',label:branch.kind+': '+branch.when});});
    });
    return {cards:cards,edges:edges,stages:stages,lanes:[{id:'src',label:'Reviewed sources'},{id:'sys',label:AIAE.prototypeApprovalsOpen?'Processing':'Local stage contracts'},{id:'dst',label:'Intended outputs / holds'}]};
  }
  function flowLineageView(v) {
    if(!v)return '';
    return h`<details class="p-data-flow-contracts"><summary>Approved mapping lineage — Version ${v.lineage.mappingVersion}</summary>
      <ul class="p-data-contract-list">${v.lineage.maps.map(function(m){var contract=m.contract||{};return h`<li><strong>${m.id}</strong><span>${m.sourceRecord} / Version ${m.sourceVersion} / ${m.sourceField} → ${m.to}</span><span>Conversion: ${contract.conversion||'Not reviewed'} · failure: ${contract.failure||'No output until reviewed'} · rule reference: ${contract.reference||'Not supplied'}</span><details><summary>Recorded mapping constraints</summary><pre class="p-data-contract-json">${JSON.stringify(contract,null,2)}</pre></details></li>`;})}
      ${Object.keys(v.lineage.rules).map(function(ref){var contract=v.lineage.rules[ref].contract||{};return h`<li><strong>Required-input hold: ${ref}</strong><span>No output · ${contract.reason||'Mapping input remains unresolved'}</span><span>${contract.failure||'No output until reviewed'}</span></li>`;})}
      ${Object.keys(v.lineage.exclusions).map(function(ref){var contract=v.lineage.exclusions[ref].contract||{};return h`<li><strong>Excluded field: ${ref}</strong><span>${contract.reason||'Exclusion details not recorded'}</span></li>`;})}</ul>
    </details>`;
  }
  function flowReferenceView(ctx) {
    var reference=DM.lib(ctx.sys), definitions={
      capture:{label:'Capture',icon:'database',description:'Collect permitted lead inputs.'},
      match:{label:'Match',icon:'users',description:'Identify potential duplicates.'},
      consent:{label:'Consent',icon:'shield-check',description:'Check recorded permissions.'},
      routing:{label:'Journey',icon:'git-branch',description:'Select the intended journey.'},
      nurture:{label:'Lead Management',icon:'chat',description:'Plan approved follow-ups.'},
      priority:{label:'Score input',icon:'target',description:'Read supplied scoring input.'},
      handoff:{label:'Handoff',icon:'hand-off',description:'Route to the intended team.'}
    };
    var stages=['capture','match','consent','routing','nurture','priority','handoff'].filter(function(key){return reference.flow && reference.flow.stages && reference.flow.stages[key];});
    var sources=arr(reference.sources), systems=[],destinations=[];
    sources.forEach(function(source){var list=source.direction==='out' ? destinations : systems,label=source.system || source.name;if(list.indexOf(label)<0)list.push(label);});
    return h`<section class="p-data-flow-overview" aria-labelledby="p-data-flow-overview-title" data-tour="lead-flow">
      <div class="p-data-flow-section-head"><div><span class="p-data-flow-kicker">THE LEAD JOURNEY</span><h3 id="p-data-flow-overview-title">From first contact to the right handoff</h3><p>A visual overview of the regional reference process.</p></div><span class="p-data-flow-pill">${icon('eye',{size:14})}Illustrative flow</span></div>
      <ol class="p-data-flow-journey" aria-label="Illustrative lead journey">${stages.map(function(key,index){var step=definitions[key];return h`<li class="p-data-flow-journey__step"><span class="p-data-flow-journey__number">${String(index+1).padStart(2,'0')}</span><span class="p-data-flow-journey__icon">${icon(step.icon,{size:21})}</span><h4>${step.label}</h4><p>${step.description}</p></li>`;})}</ol>
      <div class="p-data-flow-endpoints"><div><span class="p-data-flow-endpoints__icon">${icon('database',{size:18})}</span><div><h4>Source systems</h4><p>${systems.join(' · ') || 'Defined during source review'}</p></div></div><div><span class="p-data-flow-endpoints__icon">${icon('hand-off',{size:18})}</span><div><h4>Destinations</h4><p>${destinations.join(' · ') || 'Defined during handoff review'}</p></div></div></div>
      <p class="p-data-flow-preview-note">${icon('info',{size:15})}<span>Follow the stages from source capture through the intended handoff.</span></p>
    </section>`;
  }
  function applicationFlow(ctx) {
    var emailOnly=ctx.sys.market==='JP',sources=DM.sourceList(ctx.sys),destination=sources.find(function(src){return src.direction==='out';});
    var intake=sources.filter(function(src){return src.direction!=='out'&&src.direction!=='ref';}).map(function(src){return DM.sourceRecord(ctx.sys,src.id).name;}).join(', ')||'No input source selected';
    var handoff=destination?DM.sourceRecord(ctx.sys,destination.id).name+' ('+destination.system+')':'Advisor destination to be confirmed';
    return [
      {title:'Sign in & receive leads',summary:'Enter the application and bring lead registrations into the workspace.',next:'Lead registrations enter data preparation',steps:[
        {key:'login',title:'Sign in',caption:'Email address + password',icon:'login',actor:'Application user',input:'Registered email address and password.',actions:['A new user registers and verifies their email before the first sign-in.','Enter credentials on the sign-in page.','Validate the account and password without exposing which field was incorrect.','Offer password reset when the user cannot sign in.'],output:'An authenticated session, or a sign-in error.',branch:'Invalid credentials → retry or reset password'},
        {key:'session',title:'Check access',caption:'Load session and permissions',icon:'shield-check',actor:'Application',input:'Authenticated account, session and assigned permissions.',actions:['Check that the session is valid and has not expired.','Load the user’s permitted workspace, screens and actions.','Keep protected data unavailable to unauthenticated or unauthorized users.'],output:'A permitted workspace with access controls applied.',branch:'Expired session → sign in again'},
        {key:'dashboard',title:'Open dashboard',caption:'See leads and follow-up work',icon:'grid',actor:'Application user',input:'Accessible lead records, activity and assigned follow-ups.',actions:['Show the lead work queue and available summary measures.','Let the user search, filter and open the records they are allowed to see.','Show the latest recorded status and next action for each lead.'],output:'A selected lead or an intake action to work on.'},
        {key:'capture',title:'Receive lead data',caption:'Collect registrations and requests',icon:'database',actor:'Application / permitted intake process',input:intake+'.',actions:['Receive lead registrations and consultation requests from the selected sources.','Retain the source reference, supplied contact details, survey responses and recorded consent.','Record intake failures for correction instead of silently dropping a lead.'],output:'Source-linked lead inputs ready for validation.'}
      ]},
      {title:'Prepare each lead',summary:'Create a reliable lead profile and decide whether contact is allowed.',next:'Eligible leads enter the management journey',steps:[
        {key:'validation',title:'Validate inputs',caption:'Check required fields and formats',icon:'check-circle',actor:'Application',input:'Received source records and the agreed field mapping.',actions:['Check required identifiers, field formats and allowed values.','Normalize values only through the agreed mapping rules.','Keep the original source reference and hold records that cannot be interpreted safely.'],output:'Validated values, or a record waiting for correction.',branch:'Required data missing → wait for details'},
        {key:'dedupe',title:'Match duplicates',caption:'Build one linked lead profile',icon:'users',actor:'Application',input:'Validated identifiers and existing lead profiles.',actions:['Compare the agreed identity keys, such as email or phone, where available.','Link duplicate registrations while preserving their source history.','Route ambiguous matches for review rather than merging unrelated people.'],output:'One lead profile with linked registrations.',branch:'Ambiguous match → review before merging'},
        {key:'consent',title:'Check consent',caption:emailOnly?'Confirm email permission':'Confirm permission per channel',icon:'shield-check',actor:'Application',input:'Recorded opt-in, withdrawals, contact preferences and applicable contact rules.',actions:['Check permission before every outbound contact.','Apply unsubscribe or do-not-contact instructions to the affected channel.','Preserve a consent history and keep the lead record even when contact is blocked.'],output:'Contact allowed for a permitted channel, or a contact hold.',branch:emailOnly?'Missing or withdrawn consent → no email':'No channel consent or do-not-contact → no message'},
        {key:'routing',title:'Assign journey',caption:'Use profile and survey answers',icon:'git-branch',actor:'Application',input:'Lead profile, survey responses and permitted contact channels.',actions:['Apply the agreed journey rules to profile and survey data.','Record the selected journey and rule version.','Keep missing or unclear routing inputs visible rather than inventing a customer preference.'],output:'A lead journey with the applicable next action.'}
      ]},
      {title:'Manage & qualify leads',summary:'Follow up responsibly and identify the leads ready for a consultation.',next:'Qualified or requested consultations move to the advisor',steps:[
        {key:'nurture',title:'Manage follow-ups',caption:emailOnly?'Send permitted emails':'Use permitted contact channels',icon:'mail',actor:'Application / approved messaging service',input:'Journey assignment, consent and approved content.',actions:['Select the approved content for the lead’s current journey.','Apply the agreed contact window, frequency and follow-up limits.','Recheck consent at send time and record delivery or failure events.'],output:'A recorded message attempt and its delivery status.',branch:'Outside contact window → wait until allowed'},
        {key:'engagement',title:'Record engagement',caption:'Link permitted responses to a lead',icon:'activity',actor:'Application / permitted event source',input:'Available delivery events, opens, clicks and customer responses.',actions:['Attach events to a lead only when a reliable identity link exists.','Record survey changes, consultation requests and unsubscribe events.','Keep unattributed web activity separate; do not treat it as identified lead behavior.'],output:'An updated lead activity history.'},
        {key:'priority',title:'Prioritise leads',caption:'Explain the next best action',icon:'target',actor:'Application',input:'Permitted engagement history and the agreed priority rules.',actions:['Apply only the agreed scoring or priority rules.','Preserve a supplied score where the input contract requires it to remain unchanged.','Store the rule and supporting activity behind each priority or next-action decision.'],output:'A lead priority with an explainable next action.'},
        {key:'qualification',title:'Ready for consultation?',caption:'Check readiness or an explicit request',icon:'git-branch',actor:'Application / business rules',input:'Lead profile, consultation request and qualification criteria.',actions:['Check for an explicit consultation request or the agreed qualification trigger.','Prepare eligible leads for advisor handoff.','Keep other leads in the permitted follow-up journey; an unsubscribe always overrides contact.'],output:'Advisor handoff, or continued permitted lead management.',branch:'Not ready → continue follow-ups',returnTo:'nurture'}
      ]},
      {title:'Consult, report & sign out',summary:'Complete the handoff, review recorded outcomes and close the session.',steps:[
        {key:'handoff',title:'Hand off to advisor',caption:'Share the permitted consultation summary',icon:'hand-off',actor:'Application / advisor',input:'Qualified lead, survey responses, contact details and relevant activity.',actions:['Prepare the agreed consultation summary with its source and qualification reason.','Pass it to '+handoff+'.','Record the handoff status and any delivery failure; an external connection is not assumed to exist.'],output:'A recorded consultation handoff or a visible retry action.'},
        {key:'outcome',title:'Advisor follow-up',caption:'Confirm consultation status and next action',icon:'user',actor:'Assigned advisor / permitted business user',input:'Handoff summary and the advisor’s consultation update.',actions:['The advisor reviews the lead and follows the agreed consultation process.','Record or confirm the outcome through an agreed manual process or approved return integration.',emailOnly?'For the Japan POC, no automatic Salesforce outcome sync is assumed; external updates need an explicit return path.':'Do not assume that an external advisor system sends outcomes back without an agreed return path.'],output:'A recorded outcome where supported, or an outcome awaiting confirmation.',branch:'No return integration → explicit update required'},
        {key:'reporting',title:'Review reports',caption:'Track activity and recorded results',icon:'chart-line',actor:'Permitted business user',input:'Recorded lead, contact, handoff and available outcome data.',actions:['Review lead volumes, engagement and consultation handoff measures.','Calculate outcomes only from recorded evidence; show unavailable outcomes as unknown.','Keep personal data limited to the user’s permissions and retain decision history.'],output:'An evidence-based view of lead activity and business results.'},
        {key:'signout',title:'Sign out',caption:'Close the session securely',icon:'logout',actor:'Application user / application',input:'Active authenticated session.',actions:['End the session and invalidate its access.','Return the user to sign-in and protect previously opened application routes.','Retain saved leads, activity and outcomes so work can resume after the next sign-in.'],output:'A closed session; saved lead work remains available.'}
      ]}
    ];
  }
  function leadJourneyView(ctx) {
    var v=selectedFlow(ctx),phases=applicationFlow(ctx),index=0;
    var mapping=v?.lineage?.mappingVersion&&DM.mappingVersion(ctx.sys,v.lineage.mappingVersion);
    var inputs=(mapping ? mapping.content.sources : DM.sourceList(ctx.sys)).filter(function(src){return src.direction!=='out'&&src.direction!=='ref';});
    var decisions={session:'Access allowed?',validation:'Data valid?',consent:'Contact allowed?',qualification:'Consultation ready?'};
    var branches={session:{text:'Retry sign-in / access help',label:'No',back:'login'},validation:{text:'Correct missing data',label:'No'},consent:{text:'Contact on hold',label:'No'},qualification:{text:'Continue follow-ups',label:'No',back:'nurture'}};
    return h`<section class="lead-flow" aria-label="Connected application flowchart from login to sign-out" data-tour="lead-flow">
      <header class="lead-flow-intro"><div><span class="lead-flow-eyebrow">COMPLETE APPLICATION FLOW</span><h3>From sign-in to consultation and sign-out</h3><p>Follow the arrows. Select any step for its inputs, actions and outcome.</p></div><span class="lead-flow-design">${icon('git-branch',{size:14})}Proposed flow</span></header>
      <div class="flowchart-legend" aria-label="Flowchart symbols"><span><i data-shape="terminal"></i>Start / end</span><span><i data-shape="process"></i>Process</span><span><i data-shape="decision"></i>Decision</span><span><i data-shape="branch"></i>Alternative path</span></div>
      <div class="lead-flow-sources"><span class="lead-flow-end-icon">${icon('database',{size:18})}</span><div><h4>Selected lead sources <span>${inputs.length}</span></h4><div class="lead-flow-source-list">${inputs.length?inputs.map(function(src){var node=arr(v?.lineage?.nodes).find(function(n){return n.id===src.id;});return sourcePreviewLink(src.id,node?.title||src.name,node?.fields[0]?.sourceVersion); }):h`<span>No input source selected</span>`}</div></div></div>
      <div class="application-flow-graph" data-application-flow><div class="application-flow-edges" data-application-edges aria-hidden="true"></div>${phases.map(function(phase,phaseIndex){return h`<section class="application-flow-phase" aria-labelledby="application-flow-phase-${phaseIndex}"><header><span>${String(phaseIndex+1).padStart(2,'0')}</span><div><h4 id="application-flow-phase-${phaseIndex}">${phase.title}</h4><p>${phase.summary}</p></div></header>${phaseIndex===0?h`<span class="flowchart-start" data-flow-start>Start</span>`:''}
        <ol class="lead-flow-stages" start="${index+1}" aria-label="${phase.title}">${phase.steps.map(function(step){index++;var shape=decisions[step.key]?'decision':step.key==='signout'?'terminal':'process',branch=branches[step.key];return h`<li class="lead-flow-step" data-step="${step.key}" id="flow-step-${step.key}"><div class="flowchart-node-slot"><button type="button" class="flowchart-node" data-shape="${shape}" data-action="data-flow-step-open" data-step="${step.key}" aria-label="Step ${index}: ${step.title}. View details.">${shape==='decision'?h`<svg class="flowchart-diamond" viewBox="0 0 180 116" preserveAspectRatio="none" aria-hidden="true"><polygon points="90,2 178,58 90,114 2,58"></polygon></svg>`:''}<span class="flowchart-number">${String(index).padStart(2,'0')}</span><strong>${decisions[step.key]||step.title}</strong>${shape!=='decision'?h`<span class="application-flow-caption">${step.caption}</span>`:''}</button></div>${branch?h`<div class="flowchart-branch lead-flow-branch" data-flow-branch="${step.key}" data-return-to="${branch.back||''}">${branch.text}</div>`:''}</li>`;})}</ol>
      </section>`;})}<div class="sr-only" data-flow-connections></div></div>
      <div class="lead-flow-destination"><span class="lead-flow-end-icon">${icon('check-circle',{size:21})}</span><div><span>END OF SESSION</span><h4>Session closed. Lead work preserved.</h4><p>Open leads and saved activity remain available at the next sign-in.</p></div></div>
    </section>`;
  }
  function mountApplicationFlow(el) {
    var root=el.querySelector('[data-application-flow]'),D=AIAE.widgets.diagram;if(!root||!D)return;
    if(ui$.applicationFlowObserver)ui$.applicationFlowObserver.disconnect();
    function draw(){
      if(!root.isConnected)return;
      var origin=root.getBoundingClientRect(),nodes=Array.from(root.querySelectorAll('.flowchart-node')),wide=getComputedStyle(root.querySelector('.lead-flow-stages')).gridTemplateColumns.split(' ').length===4;
      var lines=[],descriptions=[],labels={Start:'Start'},id='application-flow-arrows';
      nodes.forEach(function(node){labels[node.dataset.step]=node.querySelector('strong').textContent;});
      root.querySelectorAll('[data-flow-branch]').forEach(function(branch){labels[branch.dataset.flowBranch+'-alternative']=branch.textContent;});
      function box(element){var r=element.getBoundingClientRect();return {left:r.left-origin.left,right:r.right-origin.left,top:r.top-origin.top,bottom:r.bottom-origin.top,x:(r.left+r.right)/2-origin.left,y:(r.top+r.bottom)/2-origin.top};}
      function point(b,side){return {x:side==='left'?b.left:side==='right'?b.right:b.x,y:side==='top'?b.top:side==='bottom'?b.bottom:b.y};}
      function edge(from,to,points,label,at,alternative){
        lines.push(D.edge({id:from+'--'+to,d:D.roundedPath(points,7),status:alternative?'review':'selected',markerId:id,label:label,at:at}));
        descriptions.push(h`<li>${labels[from]||from} → ${labels[to]||to}${label?' ('+label+')':''}</li>`);
      }
      var start=box(root.querySelector('[data-flow-start]')),first=box(nodes[0]);edge('Start','login',[point(start,'bottom'),point(first,'top')]);
      nodes.forEach(function(node,index){
        var key=node.dataset.step,a=box(node),next=nodes[index+1],decision=node.dataset.shape==='decision',branch=root.querySelector('[data-flow-branch="'+key+'"]');
        if(next){var b=box(next),points,at;
          if(wide&&Math.abs(a.y-b.y)<15){var right=b.x>a.x;points=[point(a,right?'right':'left'),point(b,right?'left':'right')];at={x:(points[0].x+points[1].x)/2,y:a.y};}
          else if(wide){var side=a.x>origin.width/2?'right':'left',lane=side==='right'?origin.width-3:3;points=[point(a,side),{x:lane,y:a.y},{x:lane,y:b.y},point(b,side)];at={x:lane,y:(a.y+b.y)/2};}
          else if(node.closest('.application-flow-phase')!==next.closest('.application-flow-phase')){var lane=branch?13:3;points=[point(a,'left'),{x:lane,y:a.y},{x:lane,y:b.y},point(b,'left')];at={x:lane+14,y:a.y+22};}
          else if(branch){var lane=13,before=b.top-14;points=[point(a,'left'),{x:lane,y:a.y},{x:lane,y:before},{x:b.x,y:before},point(b,'top')];at={x:lane+14,y:a.y+22};}
          else{points=[point(a,'bottom'),point(b,'top')];at={x:a.x,y:(a.bottom+b.top)/2};}
          edge(key,next.dataset.step,points,decision?'Yes':null,at);
        }
        if(branch){var target=box(branch),path,labelAt;
          if(wide){path=[point(a,'bottom'),point(target,'top')];labelAt={x:a.x,y:(a.bottom+target.top)/2};}
          else{var outer=origin.width-4;path=[point(a,'right'),{x:outer,y:a.y},{x:outer,y:target.y},point(target,'right')];labelAt={x:outer-14,y:(a.y+target.y)/2};}
          edge(key,key+'-alternative',path,'No',labelAt,true);
          var back=branch.dataset.returnTo,backNode=back&&nodes.find(function(n){return n.dataset.step===back;});
          if(backNode){var dest=box(backNode),phase=box(branch.closest('.application-flow-phase')),lane=wide?phase.left+6:2,y=phase.bottom-10;edge(key+'-alternative',back,[point(target,'bottom'),{x:target.x,y:y},{x:lane,y:y},{x:lane,y:dest.y},point(dest,'left')],null,null,true);}
        }
      });
      var svg=D.svg(root.clientWidth,root.scrollHeight,U.raw(lines.map(String).join('')),{id:id});
      root.querySelector('[data-application-edges]').innerHTML=String(svg);
      root.querySelector('[data-flow-connections]').innerHTML=String(h`<h4>Flow connections</h4><ul>${descriptions}</ul>`);
    }
    draw();ui$.applicationFlowObserver=new ResizeObserver(draw);ui$.applicationFlowObserver.observe(root);
  }
  function prototypeFlowView(ctx) {
    var v=selectedFlow(ctx),current=DM.flowVersion(ctx.sys),ok=DM.currentFlowApproval(ctx.sys);
    var ready=AIAE.preview||v&&current&&v.id===current.id&&(AIAE.prototypeApprovalsOpen||v.basis===DM.flowBasis(ctx.sys)&&DM.currentMappingApproval(ctx.sys));
    return h`<div class="p-data-sources-page data-mapping-modern"><header class="data-mapping-heading" data-tour="data-page-intro"><div><h2>Data flow</h2><p>Select a step for details or a source name to preview its data. Use Request changes for updates.</p></div>${v?h`<span class="data-mapping-version">Version ${v.id}</span>`:''}</header>
      ${leadJourneyView(ctx)}
      <footer class="data-source-approval" data-tour="decision-bar"><div><strong>${ok?'Data flow approved':'Review data flow'}</strong><span>ER Diagram is next</span></div><div class="u-pkg-actions">${!ok?h`${ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'})}${ui().button({label:'Approve',variant:'approve',action:'data-approve-flow',data:{project:ctx.sys.id,version:v&&v.id,basis:DM.flowBasis(ctx.sys)},disabled:!ctx.user||!ready,disabledReason:!ctx.user?'Sign in to approve.':!ready?'Preparing the current data flow.':null})}`:''}</div></footer>
    </div>`;
  }
  function renderFlow(ctx) {
    presentationFor(ctx);
    if(!AIAE.preview && !DM.currentMappingApproval(ctx.sys) && !DM.flowVersion(ctx.sys))return ui().errorState({title:'Current mapping approval required',body:'Review the exact current mapping and source decisions before Data Flow.',actions:[ui().button({label:'Review Field mapping',href:ctx.nav.href('data',{sys:ctx.sys.id,view:'mapping'}),variant:'primary'})]});
    if(preparationPending(ctx))return preparationView(ctx);
    var sim=simState(ctx,'The data flow');if(sim)return sim;
    if(flowRunning(ctx))return stepLoaderView(ctx,{jobKey:'data.flow',title:'Preparing your data flow',subtitle:'Reading the approved mapping and organizing the stages for review.',agent:'data-flow',agentTitle:'Flow preparation',agentDesc:'Source lineage, stage contracts and required holds',tourKey:'lead-flow'});
    if(AIAE.prototypeApprovalsOpen)return prototypeFlowView(ctx);
    var v=selectedFlow(ctx),store=slice(ctx).flowContracts,ro=flowReadOnly(ctx),current=DM.flowVersion(ctx.sys),ok=DM.currentFlowApproval(ctx.sys) && v && v.id===current.id,reasons=DM.flowReasons(ctx.sys),sp=flowSpec(ctx);
    var preview=AIAE.preview && !v,reference=DM.lib(ctx.sys),referenceCount=['capture','match','consent','routing','nurture','priority','handoff'].filter(function(key){return reference.flow && reference.flow.stages && reference.flow.stages[key];}).length;
    var status=preview ? 'In review' : ok ? 'Approved' : v ? (v.basis!==DM.flowBasis(ctx.sys) ? 'Needs refresh' : 'In review') : 'Ready to prepare';
    return h`<div class="p-data-sources-page"><article class="p-context-package-doc p-data-flow-doc p-data-flow-presentation" aria-labelledby="p-data-flow-title">
      <header class="p-context-package-doc__cover p-data-flow-cover" data-tour="data-page-intro"><div class="u-pkg-cover__left"><span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span><h2 id="p-data-flow-title">End-to-End Data Flow</h2><p class="u-pkg-cover__sub">How a lead’s data moves from capture to handoff: what each stage reads, writes and needs before it can continue.</p></div>
      <div class="p-data-flow-cover__status"><span class="p-data-flow-pill ${ok ? 'p-data-flow-pill--approved' : preview ? '' : 'p-data-flow-pill--review'}">${icon(ok ? 'check-circle' : preview ? 'eye' : 'clock',{size:14})}${status}</span><dl class="p-data-flow-metrics">${preview ? h`<div><dd>${referenceCount}</dd><dt>Defined stages</dt></div><div><dd>${arr(reference.sources).length}</dd><dt>Source systems</dt></div>` : h`<div><dd>${sp.stages.length}</dd><dt>Defined stages</dt></div><div><dd>${sp.edges.length}</dd><dt>Flow links</dt></div>`}</dl></div></header>
      ${dataViewTabs('flow', 'Data flow view', ui$.flowTab, {diagram: 'Diagram', stages: 'Stage contracts'})}
      ${preview ? h`<div id="data-flow-panel-diagram" role="tabpanel" aria-labelledby="data-flow-tab-diagram"${raw(ui$.flowTab!=='diagram' ? ' hidden' : '')}>${flowReferenceView(ctx)}</div><section class="p-data-flow-reference-contracts" id="data-flow-panel-stages" role="tabpanel" aria-labelledby="data-flow-tab-stages" data-tour="data-flow-contracts"${raw(ui$.flowTab!=='stages' ? ' hidden' : '')}><h3>Stage contracts</h3><p>These stages explain the proposed journey. Review each stage’s inputs, outputs, ownership and failure rules before approval.</p><ol>${Object.keys(reference.flow.stages).map(function(key,index){var stage=reference.flow.stages[key];return h`<li><span>${String(index+1).padStart(2,'0')}</span><div><h4>${stage.title || stage.label || key.charAt(0).toUpperCase()+key.slice(1)}</h4><p>${stage.does || stage.purpose || stage.body || stage.description || 'Review the source inputs, output and failure behavior for this stage.'}</p><dl><div><dt>Reads</dt><dd>${arr(stage.reads).join(', ') || 'Not recorded'}</dd></div><div><dt>Writes</dt><dd>${arr(stage.writes).join(', ') || 'Not recorded'}</dd></div></dl><p></p></div><span class="p-data-flow-pill">${(demoReviews[ctx.sys.id+':flow']||{})[1] ? 'Reviewed' : 'Review pending'}</span></li>`;})}</ol></section>` : h`
      <section class="p-data-flow-tools" aria-label="Flow versions and review"><div class="p-data-flow-tools__version">${!store ? h`<div><strong>Start with your approved mapping</strong><p>Prepare a flow version to begin reviewing stages and handoffs.</p></div>` : ''}${v ? h`<span class="p-data-flow-mode">${icon(ro ? 'lock' : 'edit',{size:13})}${ro ? 'Approved version' : 'Editable draft'}<span>Mapping Version ${v.lineage.mappingVersion}</span></span>` : ''}</div><div class="u-pkg-actions">
        ${!AIAE.preview ? ui().button({label:v ? 'Refresh flow inputs' : 'Prepare flow contracts',action:'data-flow-refresh',variant:v ? 'secondary' : 'primary',size:'sm'}) : ''}
        ${!AIAE.preview && v ? ui().button({label:'New flow draft from current',action:'data-flow-draft',variant:'secondary',size:'sm'}) : ''}
        ${v ? ui().button({label:'Compare flow versions',action:'data-flow-view-compare',variant:'tertiary',size:'sm'}) : ''}
        ${!ro ? ui().button({label:'Add flow stage',action:'data-flow-inspect',data:{create:'1'},variant:'secondary',size:'sm'}) : ''}</div></section>
      ${reasons.length ? h`<details class="p-data-flow-holds"><summary><span class="p-data-flow-holds__icon">${icon('alert-triangle',{size:17})}</span><span><strong>${reasons.length} review ${reasons.length===1 ? 'item' : 'items'} before approval</strong><span>Open to see what needs attention.</span></span>${icon('chevron-down',{size:16})}</summary><ul>${reasons.map(function(reason){return h`<li>${reason}</li>`;})}</ul></details>` : v ? h`<div class="p-data-flow-reviewed">${icon('check-circle',{size:17})}<span>Stage contracts are reviewed. ${ok ? 'This version has the Data Owner’s approval.' : 'Ready for the Data Owner’s decision.'}</span></div>` : ''}
      ${v && Object.keys(v.lineage.rules).length ? h`<div class="p-data-flow-hold-note">${icon('shield',{size:16})}<p><strong>Required inputs are on hold.</strong> Affected stages remain no-output paths until the mapping resolves them.</p></div>` : ''}
      <section class="p-data-flow-saved-overview" id="data-flow-panel-diagram" role="tabpanel" aria-labelledby="data-flow-tab-diagram"${raw(ui$.flowTab!=='diagram' ? ' hidden' : '')}><div class="p-data-flow-section-head"><div><span class="p-data-flow-kicker">SOURCE TO HANDOFF</span><h3 id="p-data-flow-diagram-title">${v ? 'Your flow at a glance' : 'Ready to map the journey'}</h3><p>${v ? 'Follow the declared sources, stage dependencies and output or hold paths.' : 'Your stage diagram will appear after a flow version is prepared.'}</p></div>${v ? h`<span class="p-data-flow-pill">${icon('layers',{size:14})}Version ${v.id}</span>` : ''}</div>
      <div class="p-data-flow__host" data-flow-host data-tour="lead-flow">${sp.stages.length ? '' : h`<div class="p-data-flow-empty-state"><span>${icon('git-branch',{size:32})}</span><h4>Turn approved mappings into a reviewed flow</h4><p>Prepare your flow to connect source fields, stage decisions and intended handoffs.</p></div>`}</div><p class="p-data-flow-preview-note">${icon('info',{size:15})}<span>Design contracts only. Record processing and external connections are not executed here.</span></p></section>
      ${v ? h`<div class="p-data-flow-detail-stack"><details class="p-data-flow-stage-details" id="data-flow-panel-stages" role="tabpanel" aria-labelledby="data-flow-tab-stages" data-tour="data-flow-contracts"${raw(ui$.flowTab==='stages' ? ' open' : ' hidden')}><summary><span>${icon('list',{size:18})}<strong>Stage contracts</strong><span>${sp.stages.length} stages</span></span>${icon('chevron-down',{size:16})}</summary><section class="p-data-contracts" aria-label="Stage contracts and keyboard alternative"><p class="p-data-flow-detail-intro">Review each stage below. These controls are a keyboard alternative to the diagram.</p><ul class="p-data-contract-list p-data-flow-stage-list">${sp.stages.map(function(stage){return h`<li><div class="p-data-flow-stage-head"><div><span class="p-data-flow-stage-label">${stage.reviewed ? 'Reviewed contract' : 'Review pending'}</span><h4>${stage.title}</h4></div><span class="p-data-flow-stage-mode ${DM.flowStageHeld(v,stage) ? 'is-held' : ''}">${stage.mode==='excluded' ? 'Excluded' : DM.flowStageHeld(v,stage) ? 'No-output hold' : 'Processing'}</span></div><p>${stage.purpose || 'Purpose needs owner review'}</p>
        ${stage.pendingOwner ? h`<div class="p-data-flow-stage-pending">Pending: ${person(stage.pendingOwner)} · ${stage.pendingAction}</div>` : ''}
        <details class="p-data-flow-stage-meta"><summary>Bindings and contract details</summary><dl><div><dt>Stage ID</dt><dd>${stage.id}</dd></div><div><dt>Mapping IDs</dt><dd>${stage.mappingIds.join(', ') || 'None'}</dd></div><div><dt>Inputs</dt><dd>${stage.inputTargets.join(', ') || 'None'}</dd></div><div><dt>Outputs</dt><dd>${stage.outputTargets.join(', ') || 'None'}</dd></div><div><dt>Dependencies</dt><dd>${stage.dependsOn.join(', ') || 'None declared'}</dd></div><div><dt>Hold targets</dt><dd>${stage.holdTargets.join(', ') || 'None'}</dd></div><div><dt>Connection evidence</dt><dd>${stage.connection} · human-recorded, not tested here</dd></div>${stage.connection!=='none' ? h`<div><dt>Interface</dt><dd>${stage.interfaceRef}</dd></div><div><dt>Authorization</dt><dd>${stage.authorizationRef}</dd></div><div><dt>Evidence</dt><dd>${stage.evidence}</dd></div>` : ''}</dl></details>
        <div class="u-pkg-actions">${ui().button({label:ro ? 'View stage contract' : 'Review stage contract',action:'data-flow-inspect',data:{id:stage.id},variant:'secondary',size:'sm'})}${!ro ? ui().button({label:'Remove flow stage',action:'data-flow-remove',data:{id:stage.id},variant:'tertiary',size:'sm'}) : ''}</div></li>`;})}</ul></section></details>
        ${flowLineageView(v)}
        <details class="p-data-flow-history-details"><summary><span>${icon('clock',{size:18})}<strong>Version and review history</strong></span>${icon('chevron-down',{size:16})}</summary><div><p>Version ${v.id} · Mapping Version ${v.lineage.mappingVersion} · ${person(v.by) || 'Local preparation'} · ${new Date(v.at).toISOString()}</p>${store && store.reviews.length ? h`<ul>${store.reviews.map(function(review){return h`<li>Version ${review.version} · ${person(review.by)} · ${new Date(review.at).toISOString()}</li>`;})}</ul>` : h`<p>No Data Owner approval has been recorded for this flow.</p>`}</div></details></div>` : ''}
      ${v ? h`<footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar"><div><strong>${ok ? 'Flow approved' : 'Data Owner review'}</strong><span>${ok ? 'Continue when you are ready to review the ER diagram.' : 'Approve this exact version after the review items are resolved.'}</span></div><div class="u-pkg-actions">
        ${!ro ? ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'}) : ''}${!ro ? ui().button({label:'Approve',action:'data-approve-flow',data:{version:v.id,project:ctx.sys.id,basis:DM.flowBasis(ctx.sys)},variant:'approve',disabled:reasons.length>0 || !ctx.user || !AIAE.canApproveAs(ctx.user.id,dataReviewer(ctx.sys)),disabledReason:reasons[0] || 'The configured Data Owner must approve.'}) : ''}
        ${ok ? ui().button({label:'Continue to ER Diagram',action:'data-flow-continue',variant:'primary'}) : ''}
      </div></footer>` : ''}`}
      ${preview ? approvalCard(ctx, 'flow') : ''}
    </article></div>`;
  }

  function flowEditor(ctx,data) {
    var v=selectedFlow(ctx);if(!v)return;var ro=flowReadOnly(ctx),create=data.create==='1',opts=DM.flowOptions(ctx.sys),project=ctx.sys.id;
    var stage=create ? {id:'stage-'+Date.now(),title:'',purpose:'',constraints:'',ruleRefs:'',failure:'',reason:'',mappingIds:[],holdTargets:[],inputTargets:[],outputTargets:[],dependsOn:[],branches:[],mode:'hold',ownerId:'',connection:'none',interfaceRef:'',authorizationRef:'',evidence:'',pendingOwner:'',pendingAction:''} : U.clone(v.stages.filter(function(s){return s.id===data.id;})[0]);
    if(!stage)return;opts.create=create;
    var labels={id:'Stable stage ID',title:'Stage title',purpose:'Purpose / intended consumer',constraints:'Additional constraints (mapping rules remain binding)',ruleRefs:'Approved rule / source references',failure:'Safe failure / no-output hold route',reason:'Decision reason',ownerId:'Stage owner ID',mode:'Mode',mappingIds:'Mapping IDs',holdTargets:'Mapping safe-hold targets',inputTargets:'Input target columns',outputTargets:'Output target columns',dependsOn:'Stage dependencies',branches:'Branches JSON: [{"to":"stage-id","kind":"normal or hold","when":"condition"}]',connection:'Connection evidence state',interfaceRef:'Approved destination / interface contract reference',authorizationRef:'Named service-owner authorization reference',evidence:'Human-recorded evidence reference (not tested here)',pendingOwner:'Missing-input owner ID',pendingAction:'Missing-input action'};
    var listKeys=['mappingIds','holdTargets','inputTargets','outputTargets','dependsOn'];
    function field(key){var value=stage[key] || '';if(listKeys.indexOf(key)>=0)value=value.join('\n');if(key==='branches')value=JSON.stringify(value,null,2);
      var choices=key==='mode' ? ['process','hold','excluded'] : key==='connection' ? ['none','documented','mocked','untested','connected-reported'] : null;
      return h`<label class="c-field"><span class="c-field__label">${labels[key]}</span>${choices ? h`<select class="c-select" name="${key}" ${ro ? raw('disabled') : ''}>${choices.map(function(option){return h`<option value="${option}" ${option===value ? raw('selected') : ''}>${option}</option>`;})}</select>` : h`<textarea class="c-input" name="${key}" rows="2" ${ro || (key==='id' && !create) ? raw('readonly') : ''}>${value}</textarea>`}</label>`;
    }
    ui().sheet.open({title:ro ? 'Flow stage contract' : 'Review flow stage contract',description:'Version '+v.id+' · Mapping Version '+v.lineage.mappingVersion,width:720,
      body:h`<div class="c-form-stack" id="p-data-flow-editor"><p>Use one identifier per line for binding/dependency lists. Branches use JSON. A connected-reported status is an owner assertion, not a verified connection. Missing required mapping inputs permit only no-output holds.</p><details><summary>Available binding IDs and owners</summary><p>Mappings: ${v.lineage.maps.map(function(m){return m.id;}).join('\n')}</p><p>Hold targets: ${Object.keys(v.lineage.rules).join(', ') || 'none'}</p><p>Stages: ${v.stages.map(function(s){return s.id;}).join('\n')}</p><p>Configured Data Owner: ${dataReviewer(ctx.sys) || 'Unassigned'}</p></details>${Object.keys(labels).map(field)}<p role="alert" id="p-data-flow-editor-error"></p></div>`,primary:ro ? 'Close' : 'Save stage review',secondary:ro ? null : 'Cancel',onPrimary:function(){
        if(ro)return true;var box=document.getElementById('p-data-flow-editor'),cx=AIAE.ctx();if(!box || !cx.sys || cx.sys.id!==project)return false;
        var next={};Object.keys(labels).forEach(function(key){var value=box.querySelector('[name='+key+']').value.trim();next[key]=listKeys.indexOf(key)>=0 ? value.split(/\r?\n/).map(function(s){return s.trim();}).filter(Boolean) : value;});
        try{next.branches=JSON.parse(next.branches);}catch(e){box.querySelector('[role=alert]').textContent='Branches must be a JSON array.';return false;}
        var result;commit(cx,'Review flow stage',function(sys){result=DM.saveFlowStage(sys,next,opts);});
        if(!result || !result.ok){box.querySelector('[role=alert]').textContent=result && result.reason || 'The stage was not saved.';return false;}
        ui$.flowVersion=null;after(cx,'Flow stage saved in Version '+result.version.id+'.');return true;
      }});
  }
  function mountFlow(ctx,el) {
    var current=DM.flowVersion(ctx.sys);
    if(AIAE.prototypeApprovalsOpen&&!AIAE.preview&&DM.currentMappingApproval(ctx.sys)&&(!current||current.basis!==DM.flowBasis(ctx.sys))&&!flowRunning(ctx)){
      setTimeout(function(){var cx=AIAE.ctx(),v=cx.sys&&DM.flowVersion(cx.sys);if(cx.pageKey==='data'&&cx.view==='flow'&&cx.sys.id===ctx.sys.id&&DM.currentMappingApproval(cx.sys)&&(!v||v.basis!==DM.flowBasis(cx.sys)))cx.jobs.start(cx.sys.id,'data.flow');},0);return;
    }
    if(AIAE.prototypeApprovalsOpen){mountApplicationFlow(el);return;}
    var host=el.querySelector('[data-flow-host]');if(!host || !AIAE.widgets.flowLanes)return;
    var sp=flowSpec(ctx);if(!sp.cards.length)return;var sig=JSON.stringify([sp.cards,sp.edges])+host.clientWidth;if(host.__sig===sig)return;host.__sig=sig;
    if(host.__fl && host.__fl.destroy)host.__fl.destroy();host.__fl=AIAE.widgets.flowLanes.render(host,{lanes:sp.lanes,stages:sp.stages.map(function(s){return {id:s.id,label:s.title};}),cards:sp.cards,edges:sp.edges,orientation:'auto',breakpoint:960,label:'Local flow contract lineage; no records executed'});
  }

  /* ------------------------------------------------------------ model view */
  var PROV_TITLE = { mapped: 'From ', rule: 'Set by a rule: ', derived: 'Worked out: ', system: 'Set by the system', ref: 'Reference list: ', none: 'No source yet' };
  function selectedModel(ctx) { return DM.modelVersion(ctx.sys, ui$.modelVersion); }
  function modelReadOnly(ctx) {
    var current = DM.modelVersion(ctx.sys), v = selectedModel(ctx);
    return !!(AIAE.preview || !v || !AIAE.prototypeApprovalsOpen&&(!DM.currentFlowApproval(ctx.sys) || v.basis !== DM.modelBasis(ctx.sys)) || (current && current.id !== v.id) || DM.currentModelApproval(ctx.sys));
  }
  function modelStatusText(ctx) {
    var v = DM.modelVersion(ctx.sys);
    if (!v) return 'Not prepared';
    if (DM.currentModelApproval(ctx.sys)) return 'Approved';
    if (v.basis !== DM.modelBasis(ctx.sys)) return 'Stale';
    return DM.modelReasons(ctx.sys).length ? 'Review required' : 'Ready to approve';
  }
  /* Before a schema version exists the page shows the reference entity skeleton from the library.
     It is a proposal for review, never an approved or applied schema. */
  function referenceEntities(ctx) {
    var c = lib(ctx);
    return arr(c.entities).map(function (e) {
      var fields = arr(e.fields).map(function (f) {
        var p = DM.provenance(ctx.sys, e.id, f.id, c);
        var text = p.kind === 'mapped' ? p.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (p.note || '');
        return { id: f.id, label: f.label, type: f.type, pk: f.pk, fk: f.fk, pii: f.pii, prov: { kind: p.kind, text: text, title: (PROV_TITLE[p.kind] || '') + text }, diff: null, diffTitle: null };
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, col: e.col, fields: fields };
    });
  }
  function modelEntities(ctx) {
    var v = selectedModel(ctx), c = lib(ctx), mc = DM.mappingContent(ctx.sys);
    if (!v || !v.lineage) return referenceEntities(ctx);
    var byEntity = {};
    v.lineage.targets.forEach(function (t) { (byEntity[t.entity] || (byEntity[t.entity] = [])).push(t); });
    return Object.keys(byEntity).map(function (eid) {
      var e = (c.entities || []).filter(function (x) { return x.id === eid; })[0] || { id: eid, title: eid };
      var fields = byEntity[eid].map(function (t) {
        var f = (e.fields || []).filter(function (x) { return x.id === t.field; })[0] || {};
        var fc = (v.fields || {})[t.ref] || null;
        if (fc && fc.decision === 'not-needed') return null;
        var contract = fc && fc.reviewed ? fc : null;
        var kind = t.status === 'held' ? 'none' : (t.sources.length ? 'mapped' : (t.origin === 'system' ? 'system' : t.origin === 'derived' ? 'derived' : t.origin === 'ref' ? 'ref' : 'none'));
        var text = t.sources.length ? t.sources.map(function (ref) { return DM.refLabel(mc, ref); }).join(', ') : (t.status === 'held' ? t.holdReason : (contract && contract.source) || t.originNote || 'Contract review pending');
        return {
          id: t.field, label: t.label, type: (contract && contract.type) || t.type,
          pk: (contract && contract.key === 'pk') || t.pk, fk: (contract && contract.key === 'fk') ? (contract.references || '') : (t.fk || ''),
          pii: contract ? (contract.protectionClass !== 'standard') : t.pii,
          prov: { kind: kind, text: text, title: (PROV_TITLE[kind] || '') + text }, diff: null, diffTitle: null
        };
      }).filter(Boolean);
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, col: e.col, fields: fields };
    });
  }
  function modelFieldOf(ctx, ref) {
    var v = selectedModel(ctx);
    if (!v) return null;
    var fc = (v.fields || {})[ref] || null;
    var t = v.lineage.targets.filter(function (x) { return x.ref === ref; })[0] || null;
    return { contract: fc, target: t };
  }
  function modelProtectionList(ctx) {
    var v = selectedModel(ctx);
    if (!v) return arr(lib(ctx).protection).map(function (p) { return { item: p, review: AIAE.preview && (demoReviews[ctx.sys.id+':model']||{})[2] ? {reviewed:true,decision:'confirmed',reference:demoReviews[ctx.sys.id+':model'][2]} : null }; });
    return (v.lineage.protection || []).map(function (p) { return { item: p, review: (v.protection || {})[p.id] || null }; });
  }
  function protectionPanel(ctx) {
    var list = modelProtectionList(ctx), v = selectedModel(ctx), ro = modelReadOnly(ctx), reviewed = list.filter(function (x) { return x.review && x.review.reviewed; }).length;
    return h`<section class="p-data-panel p-data-prot" data-tour="protection" aria-labelledby="p-data-prot-h">
      <div class="p-data-panel__head"><h2 class="p-data-panel__title" id="p-data-prot-h">Data protection</h2><span class="p-data-prot__count">${reviewed} of ${list.length} reviewed</span></div>
      <p class="p-data-panel__lead">${v ? 'Each item is a reference that a named reviewer confirms. Nothing here applies a masking rule or proves a policy is in force.' : 'Review each protection item and confirm its Compliance reference before model approval.'}</p>
      <ul class="p-data-prot__list">${list.map(function (x) {
        var on = !!(x.review && x.review.reviewed);
        var held = !!(x.review && x.review.decision === 'held');
        return h`<li class="${'p-data-prot__item' + (on ? ' is-on' : '')}">
          <span class="p-data-prot__icon" aria-hidden="true">${icon(x.item.icon || 'shield', { size: 16 })}</span>
          <div class="p-data-prot__text"><p class="p-data-prot__title">${x.item.title}</p><p class="p-data-prot__detail">${x.item.detail}</p>
            ${x.review && x.review.reference ? h`<p class="p-data-prot__detail">Reference: ${x.review.reference}${x.review.by ? ' · ' + person(x.review.by) : ''}</p>` : ''}
            ${held && x.review.pendingOwner ? h`<p class="p-data-prot__detail">Held: ${person(x.review.pendingOwner)} · ${x.review.pendingAction}</p>` : ''}
          </div>
          ${v ? ui().button({ label: ro ? 'View decision' : (on ? 'Review decision' : 'Review item'), action: 'data-model-inspect', data: { kind: 'protection', id: x.item.id }, variant: on ? 'tertiary' : 'secondary', size: 'sm' }) : ''}
        </li>`;
      })}</ul>
      ${lib(ctx).complianceNote ? h`<p class="p-data-prot__note">${icon('info', { size: 14 })}<span>${lib(ctx).complianceNote}</span></p>` : ''}
    </section>`;
  }
  function erdDetail(ctx) {
    if (!ui$.erdSel) return '';
    var ref = ui$.erdSel.entity + '.' + ui$.erdSel.field, c = lib(ctx), mc = DM.mappingContent(ctx.sys);
    var found = modelFieldOf(ctx, ref);
    var e = (c.entities || []).filter(function (x) { return x.id === ui$.erdSel.entity; })[0];
    var f = (e && e.fields || []).filter(function (x) { return x.id === ui$.erdSel.field; })[0];
    if (!found || !found.target) {
      if (!e || !f) return '';
      var rp = DM.provenance(ctx.sys, e.id, f.id, c);
      var rwhere = rp.kind === 'mapped' ? rp.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (rp.note || 'Mapping proposal: no reviewed source in this view.');
      return h`<aside class="p-data-erd-detail" aria-label="Field details">
        <div class="p-data-erd-detail__head"><div><p class="p-data-erd-detail__title">${e.title} · ${f.label}</p><p class="p-data-erd-detail__sub p-data-mono">${ref}</p></div>
        <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-erd-clear" aria-label="Close field details" title="Close">${icon('x')}</button></div>
        <dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${f.type}${f.pk ? ' · key' : ''}${f.pii ? ' · personal data' : ''}</dd></div><div><dt>Gets its value from</dt><dd>${rwhere}</dd></div><div><dt>Contract</dt><dd>Mapping proposal — not a reviewed schema</dd></div></dl>
      </aside>`;
    }
    var t = found.target, fc = found.contract;
    var where = t.sources.length ? t.sources.map(function (r) { return DM.refLabel(mc, r); }).join(', ') : (t.status === 'held' ? t.holdReason : (fc && fc.source) || 'Contract review pending');
    return h`<aside class="p-data-erd-detail" aria-label="Field details">
      <div class="p-data-erd-detail__head"><div><p class="p-data-erd-detail__title">${(e && e.title) || t.entity} · ${(f && f.label) || t.label}</p><p class="p-data-erd-detail__sub p-data-mono">${ref}</p></div>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-erd-clear" aria-label="Close field details" title="Close">${icon('x')}</button></div>
      <dl class="p-data-insp__dl">
        <div><dt>Type</dt><dd>${fc && fc.reviewed ? fc.type : t.type}${fc && fc.reviewed && fc.key === 'pk' ? ' · key' : ''}${fc && fc.reviewed && fc.key === 'fk' ? ' · links to ' + fc.references : ''}${fc && fc.reviewed && fc.protectionClass !== 'standard' ? ' · ' + fc.protectionClass + ' data' : ''}</dd></div>
        <div><dt>Gets its value from</dt><dd>${where}</dd></div>
        ${fc && fc.reviewed ? h`<div><dt>Decision</dt><dd>${fc.decision} · required ${fc.required} · nullable ${fc.nullable} · unique ${fc.unique}${fc.defaultValue !== 'none' ? ' · default ' + fc.defaultValue : ''}</dd></div>` : h`<div><dt>Contract</dt><dd>Not reviewed yet</dd></div>`}
        ${fc && fc.reviewed && fc.reason ? h`<div><dt>Reason</dt><dd>${fc.reason}</dd></div>` : ''}
      </dl>
      <div class="u-pkg-actions">${ui().button({ label: modelReadOnly(ctx) ? 'View column contract' : 'Review column contract', action: 'data-model-inspect', data: { kind: 'field', id: ref }, variant: 'secondary', size: 'sm' })}</div>
    </aside>`;
  }
  function modelPanel(ctx) {
    var v = selectedModel(ctx), store = slice(ctx).modelContracts, ro = modelReadOnly(ctx), reasons = DM.modelReasons(ctx.sys), current = DM.modelVersion(ctx.sys);
    var ok = DM.currentModelApproval(ctx.sys) && v && current && v.id === current.id;
    return h`<section class="p-data-contracts" aria-label="Data model versions and review">
      <p>Local schema review only. No table, migration, constraint or protection rule is created or executed here. The schema describes intent; it is not a running database.</p>
      ${AIAE.preview ? h`<p>Review schema columns, relationships and protection items before approval.</p>` : ''}
      <div class="u-pkg-actions">
        ${!AIAE.preview ? ui().button({ label: v ? 'Refresh schema inputs' : 'Prepare the schema', action: 'data-model-refresh', variant: 'secondary', size: 'sm' }) : ''}
        ${!AIAE.preview && v ? ui().button({ label: 'New draft from current', action: 'data-model-draft', variant: 'secondary', size: 'sm' }) : ''}
        ${v ? ui().button({ label: 'Compare versions', action: 'data-model-view-compare', variant: 'tertiary', size: 'sm' }) : ''}
      </div>
      ${v ? h`<p>Version ${v.id} · Mapping Version ${v.lineage.mappingVersion} · Flow Version ${v.lineage.flowVersion} · ${person(v.by) || 'Local preparation'} · ${new Date(v.at).toISOString()} · ${ro ? 'Approved version' : 'Editable'}</p>` : ''}
      ${store && store.reviews.length ? h`<p>Recorded reviews: ${store.reviews.map(function (r) { return 'Version ' + r.version + ' · ' + person(r.by) + ' · ' + new Date(r.at).toISOString(); }).join('; ')}</p>` : ''}
      ${reasons.length ? h`<details><summary>${reasons.length} current release holds</summary><ul>${reasons.map(function (reason) { return h`<li>${reason}</li>`; })}</ul></details>` : h`<p>All schema contracts are reviewed. The database itself has not been created or changed.</p>`}
      ${ok ? h`<p>Approved schema Version ${v.id}. Any later change needs a new draft and a new review.</p>` : ''}
    </section>`;
  }
  function modelContracts(ctx) {
    var v = selectedModel(ctx), ro = modelReadOnly(ctx);
    if (!v) return '';
    var fields = v.lineage.targets.map(function (t) {
      var fc = (v.fields || {})[t.ref] || null;
      var state = fc && fc.reviewed ? fc.decision : (t.status === 'held' ? 'held' : 'proposal');
      return h`<li><strong>${t.label}</strong><span>${t.ref} · ${state}${fc && fc.reviewed ? ' · ' + fc.type + ' · key ' + fc.key + ' · required ' + fc.required + ' · nullable ' + fc.nullable + ' · unique ' + fc.unique : ''}</span>
        ${fc && fc.reviewed && fc.source ? h`<span>Value source: ${fc.source}</span>` : h`<span>Value source: ${t.status === 'held' ? t.holdReason : 'Needs a recorded decision'}</span>`}
        ${fc && fc.reviewed && fc.reason ? h`<span>Reason: ${fc.reason}</span>` : ''}
        ${ui().button({ label: ro ? 'View column contract' : 'Review column contract', action: 'data-model-inspect', data: { kind: 'field', id: t.ref }, variant: 'secondary', size: 'sm' })}</li>`;
    });
    var relations = (v.lineage.relations || []).map(function (r) {
      var id = r.from + '>' + r.to, rel = (v.relations || {})[id] || null;
      return h`<li><strong>${id}</strong><span>${rel && rel.reviewed ? rel.cardinality + ' · referential action ' + rel.referentialAction + ' · unique ' + rel.uniqueConstraint : 'Relationship needs a reviewed decision'}</span>
        ${rel && rel.reviewed && rel.duplicatePolicy ? h`<span>Duplicate policy: ${rel.duplicatePolicy}</span>` : ''}
        ${ui().button({ label: ro ? 'View relationship contract' : 'Review relationship contract', action: 'data-model-inspect', data: { kind: 'relation', id: id }, variant: 'secondary', size: 'sm' })}</li>`;
    });
    var batch = v.lineage.targets.filter(function (t) { var fc = (v.fields || {})[t.ref]; return !fc || !fc.reviewed; });
    return h`<section class="p-data-contracts" aria-label="Schema contracts and keyboard alternative">
      <h3>Schema contracts</h3>
      <p>Use these controls as a keyboard alternative to the diagram. Every target column needs a recorded decision before the schema can be approved.</p>
      ${!ro ? ui().button({ label: 'Review the remaining columns', action: 'data-model-batch', data: { kind: 'field' }, variant: 'secondary', size: 'sm' }) : ''}
      ${!ro ? ui().button({ label: 'Review the remaining relationships', action: 'data-model-batch', data: { kind: 'relation' }, variant: 'secondary', size: 'sm' }) : ''}
      <details open><summary>Target columns (${fields.length})</summary><ul class="p-data-contract-list">${fields}</ul></details>
      <details><summary>Relationships (${relations.length})</summary><ul class="p-data-contract-list">${relations}</ul></details>
    </section>`;
  }
  function migrationPanel(ctx) {
    var v = selectedModel(ctx), ro = modelReadOnly(ctx), mig = v && v.migration;
    if (!v) return '';
    return h`<section class="p-data-contracts" aria-label="Migration record">
      <h3>Migration record</h3>
      <p>A migration is a recorded plan. No revision is applied and no recovery is executed by this prototype.</p>
      ${mig && mig.reviewed ? h`<dl class="p-data-insp__dl"><div><dt>Revision</dt><dd>${mig.revision} (parent ${mig.parentRevision})</dd></div><div><dt>Affected fields</dt><dd>${mig.affected}</dd></div><div><dt>Transformation</dt><dd>${mig.transformation}</dd></div><div><dt>Constraint checks</dt><dd>${mig.constraintChecks}</dd></div><div><dt>Recovery method</dt><dd>${mig.recoveryMethod}</dd></div><div><dt>Destructive</dt><dd>${mig.destructive}${mig.destructive === 'yes' ? ' · owner ' + person(mig.ownerDecision) : ''}</dd></div></dl>` : h`<p>The migration record is not complete yet.</p>`}
      ${ui().button({ label: ro ? 'View migration record' : 'Review migration record', action: 'data-model-inspect', data: { kind: 'migration' }, variant: 'secondary', size: 'sm' })}
    </section>`;
  }
  function prototypeModelView(ctx) {
    var v = selectedModel(ctx), relations = v ? v.lineage.relations : arr(lib(ctx).relations);
    var ok = !!(AIAE.preview && ctx.sys.gates.data.sample && ctx.sys.gates.data.status === 'approved') || DM.currentModelApproval(ctx.sys), ready = AIAE.preview || !!(v && (AIAE.prototypeApprovalsOpen || v.basis === DM.modelBasis(ctx.sys)));
    return h`<section class="data-model-modern" aria-label="Entity relationship diagram">
      <p class="u-subtle">Review tables, keys and relationships. Use Request changes to revise the model and Files to check source documents.</p>
      <div class="data-model-workspace"><div class="p-data-erd-host" data-erd-host data-tour="erd"></div>
        <ul class="sr-only" aria-label="Table relationships">${relations.map(function (r) { return h`<li>${r.from} → ${r.to}. ${r.label}</li>`; })}</ul>
      </div>
      ${!ok ? h`<footer class="data-model-approval" data-tour="decision-bar">${ui().button({label: 'Request changes', action: 'data-request-changes', variant: 'secondary'})}${ui().button({label: 'Approve', action: 'data-approve-model', data: {project: ctx.sys.id, version: v && v.id, basis: DM.modelBasis(ctx.sys)}, variant: 'approve', disabled: !ctx.user || !ready, disabledReason: !ctx.user ? 'Sign in to approve.' : !ready ? 'Preparing the current ER diagram.' : null})}</footer>` : ''}
    </section>`;
  }
  function modelFieldDetails(ctx, entity, field) {
    var e = modelEntities(ctx).find(function (item) { return item.id === entity; });
    var f = e && e.fields.find(function (item) { return item.id === field; });
    if (!f) return;
    var v = selectedModel(ctx), rels = v ? v.lineage.relations : arr(lib(ctx).relations);
    var links = rels.filter(function (r) { return r.from === entity + '.' + field || r.to === entity + '.' + field; });
    ui().sheet.open({title: f.label, description: e.title + ' · ' + e.tech + '.' + f.id, width: 580, primary: 'Close', body: h`<dl class="data-model-field-details"><div><dt>Data type</dt><dd>${f.type}</dd></div><div><dt>Key</dt><dd>${f.pk ? 'Primary key — uniquely identifies this record' : f.fk ? 'Foreign key → ' + f.fk : 'Regular field'}</dd></div><div><dt>Personal data</dt><dd>${f.pii ? 'Yes' : 'No'}</dd></div><div><dt>Value source</dt><dd>${f.prov && (f.prov.text || f.prov.title) || 'Not yet confirmed'}</dd></div>${links.length ? h`<div><dt>Relationships</dt><dd><ul>${links.map(function (r) { return h`<li>${r.label || r.from + ' → ' + r.to}</li>`; })}</ul></dd></div>` : ''}</dl>`});
  }
  function renderModel(ctx) {
    if (!AIAE.preview && !DM.currentFlowApproval(ctx.sys)) return ui().errorState({ title: 'Current Data Flow approval required', body: 'Review the current flow contract before opening the ER diagram.', actions: [ui().button({ label: 'Review Data Flow', href: ctx.nav.href('data', { sys: ctx.sys.id, view: 'flow' }), variant: 'primary' })] });
    if (preparationPending(ctx)) return preparationView(ctx);
    var s0 = simState(ctx, 'The data model'); if (s0) return s0;
    if (modelRunning(ctx)) {
      return h`<div data-tour="erd">${stepLoaderView(ctx, {
        jobKey: 'data.model',
        title: 'Preparing the Entity Relationship Diagram (ERD)',
        subtitle: 'Listing the reference entity skeleton, relationships and protection items for human review. No table, migration or record is created.',
        agent: 'data-model',
        agentTitle: 'Data Model preparation',
        agentDesc: 'A reviewable schema proposal; nothing is executed',
        tourKey: ''
      })}</div>`;
    }
    var v = selectedModel(ctx), current = DM.modelVersion(ctx.sys), reasons = DM.modelReasons(ctx.sys);
    var approved = DM.currentModelApproval(ctx.sys) && v && current && v.id === current.id;
    var gate = (ctx.sys.gates && ctx.sys.gates.data) || { status: 'not-ready' };
    var status = modelStatusText(ctx);
    if (AIAE.prototypeApprovalsOpen) return prototypeModelView(ctx);
    if (!v) {
      var refEntities = referenceEntities(ctx);
      return h`<div class="p-data-sources-page">
        <div class="u-pkg-notice">${icon('info', { size: 16 })}<div><strong>Mapping proposal — no saved schema version in this view</strong><p>Review the entities, keys, relationships and protection items. The Data Owner and Technical Owner approve the same data-model version.</p></div></div>
        <article class="p-context-package-doc p-data-model-doc" aria-labelledby="p-data-model-title">
          <header class="p-context-package-doc__cover" data-tour="data-page-intro">
            <div class="u-pkg-cover__left">
              <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
              <h2 id="p-data-model-title">Entity Relationship Diagram (ERD) &amp; Data Model</h2>
              <p class="u-pkg-cover__sub">Review the entities, keys and relationships against the approved mapping and data flow.</p>
            </div>
            <div class="u-pkg-cover__right">
              <dl class="u-pkg-stats">
                <div><dt>Tables</dt><dd>${refEntities.length}</dd></div>
                <div><dt>Relations</dt><dd>${arr(lib(ctx).relations).length}</dd></div>
                <div><dt>Protection</dt><dd>0/${modelProtectionList(ctx).length}</dd></div>
                <div><dt>Status</dt><dd><span class="u-badge u-badge--medium">Mapping proposal</span></dd></div>
              </dl>
            </div>
          </header>

          <div class="p-data-sources-doc__toolbar">
            <div class="p-data-sources-doc__toolbar-title">
              <h3 id="p-data-model-h">Entity Relationship Diagram (ERD) <span class="p-data-count">Version 1</span></h3>
              <p>Review the data structure in business or technical names.</p>
            </div>
            <div class="p-data-seg" role="group" aria-label="Names shown">
              ${ui().button({ label: 'Business names', variant: ui$.erdView === 'business' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'business' }, className: ui$.erdView === 'business' ? 'is-active' : '' })}
              ${ui().button({ label: 'Technical schema (PK/FK)', variant: ui$.erdView === 'technical' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'technical' }, className: ui$.erdView === 'technical' ? 'is-active' : '' })}
            </div>
          </div>

          <div class="p-data-model__body">
            <div class="p-data-model__grid">
              <div class="p-data-erd-host" data-erd-host data-tour="erd"></div>
              <div class="p-data-model__rail">${protectionPanel(ctx)}</div>
            </div>
          </div>

          ${AIAE.preview ? approvalCard(ctx, 'model') : h`          <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
            <div>
              <strong>Prepare the schema for review</strong>
              <span>AIAE lists the entity skeleton, relationships and protection items from the approved mapping and flow versions. A named reviewer then decides every column, relationship and the migration record.</span>
            </div>
            <div class="u-pkg-actions">
              ${AIAE.preview ? '' : ui().button({ label: 'Prepare the schema', icon: 'sparkles', variant: 'primary', action: 'data-model-refresh' })}
            </div>
          </footer>`}

        </article>
      </div>`;
    }
    return h`<div class="p-data-sources-page">
      ${approved ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>ER diagram approved · Version ${v.id}</strong><p>This is a reviewed local schema contract. No database, migration or protection rule has been applied.</p></div></div>` : ''}
      <article class="p-context-package-doc p-data-model-doc" aria-labelledby="p-data-model-title">
        <header class="p-context-package-doc__cover" data-tour="data-page-intro">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
            <h2 id="p-data-model-title">Entity Relationship Diagram (ERD) &amp; Data Model</h2>
            <p class="u-pkg-cover__sub">Reviewed schema contract: target columns, keys, relationships, protection items and the migration record.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Tables</dt><dd>${v.lineage.targets.length ? new Set(v.lineage.targets.map(function (t) { return t.entity; })).size : 0}</dd></div>
              <div><dt>Relations</dt><dd>${(v.lineage.relations || []).length}</dd></div>
              <div><dt>Protection</dt><dd>${modelProtectionList(ctx).filter(function (x) { return x.review && x.review.reviewed; }).length}/${modelProtectionList(ctx).length}</dd></div>
              <div><dt>Status</dt><dd><span class="u-badge ${approved ? 'u-badge--high' : 'u-badge--medium'}">${status}</span></dd></div>
            </dl>
          </div>
        </header>

        <div class="p-data-sources-doc__toolbar">
          <div class="p-data-sources-doc__toolbar-title">
            <h3 id="p-data-model-h">Entity Relationship Diagram (ERD) <span class="p-data-count">Version ${v.id}</span></h3>
            <p>Schema view of the reviewed target columns. The diagram shows intent, not a running database.</p>
          </div>
          <div class="p-data-seg" role="group" aria-label="Names shown">
            ${ui().button({ label: 'Business names', variant: ui$.erdView === 'business' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'business' }, className: ui$.erdView === 'business' ? 'is-active' : '' })}
            ${ui().button({ label: 'Technical schema (PK/FK)', variant: ui$.erdView === 'technical' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'technical' }, className: ui$.erdView === 'technical' ? 'is-active' : '' })}
          </div>
        </div>

        ${modelPanel(ctx)}

        <div class="p-data-model__body">
          <div class="p-data-model__grid">
            <div class="p-data-erd-host" data-erd-host data-tour="erd"></div>
            <div class="p-data-model__rail">${protectionPanel(ctx)}</div>
          </div>
        </div>

        ${modelContracts(ctx)}
        ${migrationPanel(ctx)}

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${approved ? 'ER diagram approved' : 'Review and sign off the ER diagram'}</strong>
            <span>${approved ? 'The schema contract for this version is approved. The data design sign-off is a separate decision.' : AIAE.prototypeApprovalsOpen?'Approve this ER diagram to continue to Solution Design.':'Review every column, relationship, protection item and the migration record. The configured Data Owner signs the exact current version.'}</span>
          </div>
          <div class="u-pkg-actions">
            ${!approved ? h`<button type="button" class="c-btn c-btn--secondary" data-action="data-request-changes" data-artifact="art-database-design">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
            ${!approved ? ui().button({ label: 'Approve', action: 'data-approve-model', data: { version: v.id, project: ctx.sys.id, basis: DM.modelBasis(ctx.sys) }, variant: 'approve', disabled: !ctx.user || !AIAE.prototypeApprovalsOpen && (reasons.length > 0 || !AIAE.canApproveAs(ctx.user.id,dataReviewer(ctx.sys))), disabledReason: !AIAE.prototypeApprovalsOpen ? reasons[0] || 'The configured Data Owner must approve this version.' : null }) : ''}
            ${approved && gate.status !== 'approved' ? ui().button({ label: 'Approve', action: 'data-approve-data-design', variant: 'approve', disabled: !ctx.user || !ctx.user.id, disabledReason: 'Sign in as a named Data design approver.' }) : ''}
            ${gate.status === 'approved' ? ui().button({ label: 'Continue to Solution Design', href: ctx.nav.href('design', { sys: ctx.sys.id, view: 'architecture' }), variant: 'primary' }) : ''}
          </div>
        </footer>
      </article>
    </div>`;
  }
  function mountModel(ctx, el) {
    var host = el.querySelector('[data-erd-host]');
    if (!host || !AIAE.widgets.erd) return;
    var ents = modelEntities(ctx), det = AIAE.prototypeApprovalsOpen ? '' : erdDetail(ctx);
    var sig = JSON.stringify(ents) + ui$.erdView + String(det) + host.clientWidth;
    if (host.__sig === sig) return;
    host.__sig = sig;
    var v = selectedModel(ctx);
    AIAE.widgets.erd.render(host, ents, {
      view: ui$.erdView, relations: v ? (v.lineage.relations || []) : arr(lib(ctx).relations), id: 'p-data-erd-' + ctx.sys.id, labels: false,
      selected: ui$.erdSel, detail: det || null,
      legend: !AIAE.prototypeApprovalsOpen, minScale: AIAE.prototypeApprovalsOpen ? 0.75 : 0.93,
      onSelect: function (entity, field) { if (AIAE.prototypeApprovalsOpen) { modelFieldDetails(AIAE.ctx(), entity, field); return; } ui$.erdSel = { entity: entity, field: field }; AIAE.ctx().rerender(); }
    });
  }
  var FIELD_FORM = [
    { key: 'decision', label: 'Decision for this column', type: 'select', options: ['include', 'not-needed', 'held'] },
    { key: 'type', label: 'Stored type', type: 'text' },
    { key: 'key', label: 'Key treatment', type: 'select', options: ['none', 'pk', 'fk'] },
    { key: 'references', label: 'Referenced target column (foreign key only)', type: 'text' },
    { key: 'required', label: 'Required', type: 'select', options: ['yes', 'no'] },
    { key: 'nullable', label: 'Nullable', type: 'select', options: ['yes', 'no', 'hold'] },
    { key: 'unique', label: 'Unique constraint', type: 'select', options: ['yes', 'no', 'not applicable'] },
    { key: 'defaultValue', label: 'Default value (none when no default is approved)', type: 'text' },
    { key: 'protectionClass', label: 'Protection class', type: 'select', options: ['standard', 'personal', 'sensitive'] },
    { key: 'retentionRef', label: 'Retention reference', type: 'text' },
    { key: 'source', label: 'Where the value comes from (source, rule or system)', type: 'text' },
    { key: 'reason', label: 'Decision reason', type: 'area' }
  ];
  var RELATION_FORM = [
    { key: 'cardinality', label: 'Cardinality', type: 'select', options: ['many-one', 'zero-one', 'one-one'] },
    { key: 'referentialAction', label: 'Referential action', type: 'select', options: ['no action', 'restrict', 'cascade', 'set null'] },
    { key: 'uniqueConstraint', label: 'Unique constraint (target column or none)', type: 'text' },
    { key: 'duplicatePolicy', label: 'Duplicate policy (never an automatic merge)', type: 'text' },
    { key: 'reason', label: 'Decision reason', type: 'area' }
  ];
  var PROTECTION_FORM = [
    { key: 'decision', label: 'Decision', type: 'select', options: ['confirmed', 'held', 'not applicable'] },
    { key: 'reference', label: 'Compliance or policy reference', type: 'text' },
    { key: 'note', label: 'How this item applies to the schema', type: 'area' },
    { key: 'reason', label: 'Decision reason', type: 'area' },
    { key: 'pendingOwner', label: 'Missing-input owner ID (held items only)', type: 'text' },
    { key: 'pendingAction', label: 'Missing-input action (held items only)', type: 'text' }
  ];
  var MIGRATION_FORM = [
    { key: 'revision', label: 'Revision', type: 'text' },
    { key: 'parentRevision', label: 'Parent revision', type: 'text' },
    { key: 'affected', label: 'Affected fields', type: 'text' },
    { key: 'transformation', label: 'Data transformation', type: 'area' },
    { key: 'constraintChecks', label: 'Constraint checks', type: 'area' },
    { key: 'recoveryMethod', label: 'Recovery method', type: 'area' },
    { key: 'destructive', label: 'Destructive change', type: 'select', options: ['no', 'yes'] },
    { key: 'ownerDecision', label: 'Owner decision ID (destructive changes)', type: 'text' },
    { key: 'reason', label: 'Decision reason', type: 'area' }
  ];
  function formField(f, value, ro) {
    var v = value === undefined || value === null ? '' : value;
    if (f.type === 'select') {
      return h`<label class="c-field"><span class="c-field__label">${f.label}</span><select class="c-select" name="${f.key}" ${ro ? raw('disabled') : ''}>${f.options.map(function (option) { return h`<option value="${option}" ${option === v ? raw('selected') : ''}>${option}</option>`; })}</select></label>`;
    }
    if (f.type === 'area') return h`<label class="c-field"><span class="c-field__label">${f.label}</span><textarea class="c-input" name="${f.key}" rows="2" ${ro ? raw('readonly') : ''}>${v}</textarea></label>`;
    return h`<label class="c-field"><span class="c-field__label">${f.label}</span><input class="c-input" name="${f.key}" value="${v}" ${ro ? raw('readonly') : ''} /></label>`;
  }
  function modelEditor(ctx, data) {
    var v = selectedModel(ctx);
    if (!v) { ui().toast({ tone: 'warning', text: 'Prepare a current data model version first.' }); return; }
    var ro = modelReadOnly(ctx), opts = DM.modelOptions(ctx.sys), project = ctx.sys.id, kind = data.kind || 'field';
    var form, item, title, desc, intro;
    if (kind === 'field') {
      item = (v.fields || {})[data.id] || null;
      if (!item) { ui().toast({ tone: 'warning', text: 'That column is not part of this version.' }); return; }
      form = FIELD_FORM; title = 'Target column contract'; desc = data.id;
      intro = 'Record the column decision. The approved mapping contract stays binding; a default value needs a recorded reason.';
      var target = v.lineage.targets.filter(function (t) { return t.ref === data.id; })[0];
      if (target && target.contract) intro += ' Approved mapping contract: ' + target.contract.type + ', required ' + target.contract.required + ', conversion ' + target.contract.conversion + ', failure ' + target.contract.failure + ', reference ' + target.contract.reference + '.';
    } else if (kind === 'relation') {
      item = (v.relations || {})[data.id] || null;
      if (!item) { ui().toast({ tone: 'warning', text: 'That relationship is not part of this version.' }); return; }
      form = RELATION_FORM; title = 'Relationship contract'; desc = data.id;
      intro = 'Record cardinality, referential action, unique constraint and the duplicate policy. Uncertain identities are never merged automatically.';
    } else if (kind === 'protection') {
      item = (v.protection || {})[data.id] || null;
      var p = (v.lineage.protection || []).filter(function (x) { return x.id === data.id; })[0] || null;
      if (!p) { ui().toast({ tone: 'warning', text: 'That protection item is not part of this version.' }); return; }
      item = item || { id: p.id, title: p.title, detail: p.detail, decision: 'confirmed', reference: '', note: '', reason: '', pendingOwner: '', pendingAction: '' };
      form = PROTECTION_FORM; title = 'Data protection decision'; desc = p.title;
      intro = 'Confirm the reference for this protection item and how it applies to the schema. Nothing is applied or enforced by this prototype.';
    } else {
      item = v.migration || {}; form = MIGRATION_FORM; title = 'Migration record'; desc = 'Version ' + v.id;
      intro = 'Record the revision, affected fields, transformation, constraint checks and recovery method. A destructive change needs a named owner decision.';
    }
    var payload = {};
    form.forEach(function (f) { payload[f.key] = item[f.key] === undefined ? '' : item[f.key]; });
    ui().sheet.open({
      title: ro ? 'View ' + title : title, description: desc, width: 700,
      body: h`<div class="c-form-stack" id="p-data-model-editor"><p>${intro}</p>${form.map(function (f) { return formField(f, payload[f.key], ro); })}<p role="alert" id="p-data-model-editor-error"></p></div>`,
      primary: ro ? 'Close' : 'Save reviewed contract', secondary: ro ? null : 'Cancel',
      onPrimary: function () {
        if (ro) return true;
        var box = document.getElementById('p-data-model-editor'), cx = AIAE.ctx();
        if (!box) return false;
        if (!cx.sys || cx.sys.id !== project) { box.querySelector('[role=alert]').textContent = 'This editor belongs to another saved record.'; return false; }
        var next = { id: item.id, ref: item.ref, from: item.from, to: item.to, title: item.title, detail: item.detail };
        form.forEach(function (f) { next[f.key] = box.querySelector('[name=' + f.key + ']').value.trim(); });
        var result;
        commit(cx, 'Review schema contract', function (sys) { result = DM.saveModelContract(sys, kind, next, opts); });
        if (!result || !result.ok) { box.querySelector('[role=alert]').textContent = (result && result.reason) || 'The contract was not saved.'; return false; }
        ui$.modelVersion = null; after(cx, 'Schema contract saved in Version ' + result.version.id + '.');
        return true;
      }
    });
  }
  function modelBatch(ctx, data) {
    var v = selectedModel(ctx);
    if (!v) return;
    var ro = modelReadOnly(ctx), opts = DM.modelOptions(ctx.sys), project = ctx.sys.id, kind = data.kind === 'relation' ? 'relation' : 'field';
    var items = [];
    if (kind === 'field') {
      v.lineage.targets.forEach(function (t) {
        var fc = (v.fields || {})[t.ref];
        if (fc && fc.reviewed) return;
        if (!fc || !fc.source) return;
        if (fc.key === 'fk' && !fc.references) return;
        items.push(U.clone(fc));
      });
    } else {
      (v.lineage.relations || []).forEach(function (r) {
        var id = r.from + '>' + r.to, rel = (v.relations || {})[id];
        if (rel && rel.reviewed) return;
        items.push(U.clone(rel || { id: id, from: r.from, to: r.to, cardinality: r.card || 'many-one', referentialAction: 'no action', uniqueConstraint: 'none', duplicatePolicy: 'Keep every record separately; do not merge uncertain identities.', reason: '' }));
      });
    }
    if (!items.length) { ui().toast({ tone: 'warning', text: 'Every contract in this list is already reviewed.' }); return; }
    var preview = kind === 'field'
      ? items.map(function (f) { return h`<tr><td>${f.ref}</td><td>${f.type}</td><td>${f.key}</td><td>${f.required} / ${f.nullable} / ${f.unique}</td><td>${f.decision}</td><td>${f.source}</td></tr>`; })
      : items.map(function (r) { return h`<tr><td>${r.id}</td><td>${r.cardinality}</td><td>${r.referentialAction}</td><td>${r.uniqueConstraint}</td><td>${r.duplicatePolicy}</td></tr>`; });
    ui().sheet.open({
      title: 'Batch review of ' + items.length + (kind === 'field' ? ' columns' : ' relationships'), description: 'Every included decision is listed below. Nothing is signed for you.', width: 760,
      body: h`<div class="c-form-stack" id="p-data-model-batch"><p>Each row below is recorded as a separate reviewed decision in one new version. Review every row before you confirm.</p>
        <table class="p-data-fields-table"><thead><tr>${(kind === 'field' ? ['Column', 'Type', 'Key', 'Required / nullable / unique', 'Decision', 'Value source'] : ['Relationship', 'Cardinality', 'Referential action', 'Unique constraint', 'Duplicate policy']).map(function (th) { return h`<th scope="col">${th}</th>`; })}</tr></thead><tbody>${preview}</tbody></table>
        ${ui().input({ name: 'reason', label: 'Reason for this batch review', placeholder: 'The Data Owner confirmed the source versions and consent mappings.' })}
        <p role="alert" id="p-data-model-batch-error"></p></div>`,
      primary: 'Record these decisions', secondary: 'Cancel',
      onPrimary: function () {
        if (ro) return false;
        var box = document.getElementById('p-data-model-batch'), cx = AIAE.ctx();
        if (!box) return false;
        if (!cx.sys || cx.sys.id !== project) { box.querySelector('[role=alert]').textContent = 'This review belongs to another saved record.'; return false; }
        var reason = box.querySelector('[name=reason]').value.trim();
        if (!reason) { box.querySelector('[role=alert]').textContent = 'Record why these decisions are confirmed together.'; return false; }
        var payload = items.map(function (item) { var copy = U.clone(item); copy.reason = reason; return copy; });
        var result;
        commit(cx, 'Batch review of schema contracts', function (sys) { result = DM.saveModelContracts(sys, kind, payload, opts); });
        if (!result || !result.ok) { box.querySelector('[role=alert]').textContent = (result && result.reason) || 'The batch review was not saved.'; return false; }
        ui$.modelVersion = null; after(cx, 'Reviewed ' + payload.length + ' contracts in Version ' + result.version.id + '.');
        return true;
      }
    });
  }

  /* ------------------------------------------------------------ actions */
  function after(ctx, msg) { if (msg) ui().toast({ tone: 'success', text: msg }); }
  var actions = {
    'data-demo-review-open': function(ctx,el) {
      var kind=el.dataset.kind,index=Number(el.dataset.index),key=ctx.sys.id+':'+kind,c=lib(ctx);
      var details=kind==='mapping' ? (index===0 ? DM.sourceList(ctx.sys).map(function(src){return src.title || src.name || src.id;}) : DM.mappingMaps(ctx.sys).map(function(m){return m.from+' → '+m.to+' · '+m.status;})) : kind==='flow' ? Object.keys((c.flow||{}).stages||{}).map(function(k){var stage=c.flow.stages[k];return (stage.title||k)+' · '+(stage.does||stage.purpose||'Review inputs, outputs and failure route');}) : referenceEntities(ctx).map(function(entity){return (entity.title||entity.id)+' · '+(entity.fields||[]).map(function(f){return f.label||f.id;}).join(', ');});
      ui().sheet.open({title:kind==='mapping' ? 'Review sources and mapping' : kind==='flow' ? 'Review stage contracts' : 'Review data model',description:'Review the details and record the agreed decision for this version.',width:720,body:h`<ul>${details.map(function(line){return h`<li>${line}</li>`;})}</ul><label class="c-field"><span class="c-field__label">Agreed decision, rule or Compliance reference</span><textarea class="c-input" id="data-demo-review-note" rows="3" placeholder="Match leads by enquiry ID; hold conflicting records for manual review."></textarea></label>`,primary:'Confirm review',secondary:'Cancel',onPrimary:function(){var note=document.getElementById('data-demo-review-note').value.trim();if(!note){ui().toast({tone:'warning',text:'Record the agreed decision before confirming.'});return false;}demoReviews[key]=demoReviews[key]||{};demoReviews[key][index]=note;ctx.rerender();return true;}});
    },
    'data-mapping-detail-view': function(ctx,el){showMappingDetail(ctx,el.dataset.kind,el.dataset.id);},
    'data-mapping-toggle-view': function (ctx, el) {
      if (el.dataset.value === ui$.mappingTab) return;
      ctx.nav.setView('mapping', {panel: el.dataset.value});
      var selected = document.querySelector('.data-mapping-switch [aria-checked="true"]');
      if (selected) selected.focus({preventScroll: true});
    },
    'data-mapping-tab-view': function(ctx,el){ui$.mappingTab=el.dataset.tab;ctx.nav.setView('mapping',{panel:ui$.mappingTab==='diagram'&&!AIAE.prototypeApprovalsOpen ? null : ui$.mappingTab});if(ui$.mappingTab==='list')document.querySelectorAll('.p-data-mapping-list .p-mapping-source').forEach(function(d){d.open=true;});var tab=document.getElementById('data-mapping-tab-'+ui$.mappingTab);if(tab)tab.focus();},
    'data-flow-step-open':function(ctx,el){
      var steps=applicationFlow(ctx).reduce(function(all,phase){return all.concat(phase.steps);},[]),step=steps.find(function(item){return item.key===el.dataset.step;});if(!step)return;
      ui().sheet.open({title:step.title,description:'Step '+(steps.indexOf(step)+1)+' of '+steps.length+' · Application flow',width:600,body:h`<div class="application-flow-detail"><div><span>WHO ACTS</span><p>${step.actor}</p></div><div><span>INPUTS</span><p>${step.input}</p></div><div><span>WHAT HAPPENS</span><ol>${step.actions.map(function(action){return h`<li>${action}</li>`;})}</ol></div><div><span>OUTPUT</span><p>${step.output}</p></div>${step.branch?h`<div class="lead-flow-branch">${icon('git-branch',{size:16})}<span>${step.branch}</span></div>`:''}</div>`,primary:'Close'});
    },
    'data-flow-tab-view': function(ctx,el){ui$.flowTab=el.dataset.tab==='stages'?'stages':'diagram';ctx.nav.setView('flow',{panel:ui$.flowTab==='stages'?'stages':null});var tab=document.getElementById('data-flow-tab-'+ui$.flowTab);if(tab)tab.focus();},
    'data-retry-preparation': function (ctx) { if (!upstreamReady(ctx)) {ui().toast({tone:'warning',text:'Current requirements approval is required.'});return;}ctx.store.commit('Retry Data preparation',function(st){delete st.systems[ctx.sys.id].dataPreparationHold;});ctx.jobs.start(ctx.sys.id,'data.prepare'); },
    'data-retry': function (ctx) { ctx.nav.setView(ctx.view,{sim:null}); },
    'data-src-confirm': function (ctx, el) {
      var result=null, by=sourceActor(ctx), id=el.dataset.src, version=Number(el.dataset.version), project=el.dataset.project;
      if (!by || !upstreamReady(ctx)) { ui().toast({tone:'warning',text:'Current requirements approval and a known project reviewer are required.'}); return; }
      commit(ctx,'Review source',function(sys){ result=DM.confirmSource(sys,id,{by:by,version:version,projectId:project}); });
      ui().toast(result && result.ok ? {tone:'success',text:'Source Version '+version+' confirmed.'} : {tone:'warning',text:result && result.reasons[0] || 'Source review was not recorded.'});
    },
    'data-src-unconfirm': function (ctx, el) { if (!sourceActor(ctx)) return; commit(ctx,'Undo source review',function(sys){DM.unconfirmSource(sys,el.dataset.src,{by:sourceActor(ctx),version:el.dataset.version,projectId:el.dataset.project});}); },
    'data-src-confirm-all': function (ctx) { ui().toast({tone:'warning',text:'Review each source individually.'}); },
    'data-source-view':showSourceDetails,
    'data-source-preview':showSourcePreview,
    'data-source-select': function(ctx,el){var ids=sourceSelection(ctx);ui$.sourceSelection=el.checked?ids.concat(el.dataset.src):ids.filter(function(id){return id!==el.dataset.src;});ctx.rerender();},
    'data-source-select-all': function(ctx,el){ui$.sourceSelection=el.checked?DM.allSources(ctx.sys).map(function(src){return src.id;}):[];ctx.rerender();},
    'data-approve-sources': function (ctx,el) {
      if(!AIAE.prototypeApprovalsOpen)return actions['data-continue-sources'](ctx);
      if(AIAE.preview){ctx.nav.setView('mapping');return;}
      var result;commit(ctx,'Approve current source list',function(sys){result=DM.confirmAll(sys,{projectId:el.dataset.project,basis:el.dataset.basis,by:ctx.user&&ctx.user.id,sourceIds:sourceSelection(ctx).slice()});});
      if(!result||!result.ok){ui().toast({tone:'warning',text:result&&result.reasons[0]||'Source approval was not recorded.'});return;}
      actions['data-continue-sources'](ctx);
    },
    'data-continue-sources': function (ctx) {
      var reasons=DM.sourceReadiness(ctx.sys);
      if (AIAE.preview || !sourceActor(ctx) || reasons.length) { ui().toast({tone:'warning',text:reasons[0] || 'A known project reviewer must continue.'}); return; }
      if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id,'data.match');
      ctx.nav.setView('mapping');
    },
    'data-approve-mapping': function(ctx,el) {
      if(AIAE.preview){ctx.nav.setView('flow');return;}
      if(mappingReadOnly(ctx))return;
      var opts={projectId:el.dataset.project,version:Number(el.dataset.version),basis:el.dataset.basis,by:ctx.user && ctx.user.id}, result;
      commit(ctx,'Approve exact mapping version',function(sys){result=DM.approveMapping(sys,opts);});
      ui().toast({tone:result && result.ok ? 'success' : 'warning',text:result && result.ok ? 'Mapping approved.' : result && result.reason || 'Approval not recorded.'});
      if(result&&result.ok){ctx.jobs.start(ctx.sys.id,'data.flow');ctx.nav.setView('flow');}
    },
    'data-mapping-continue':function(ctx){if(AIAE.preview || !DM.currentMappingApproval(ctx.sys)){ui().toast({tone:'warning',text:'Current mapping approval is required.'});return;}ctx.jobs.start(ctx.sys.id,'data.flow');ctx.nav.setView('flow');},
    'data-mapping-inspect':function(ctx,el){mappingEdit(ctx,el.dataset);},
    'data-mapping-history':function(ctx,el){ui$.mappingVersion=Number(el.value || el.dataset.version);ui$.sel=null;ctx.rerender();},
    'data-mapping-draft':function(ctx){var result;commit(ctx,'New mapping draft',function(sys){result=DM.newMappingDraft(sys,DM.mappingOptions(ctx.sys));});ui$.mappingVersion=null;ui().toast({tone:result && result.ok ? 'success' : 'warning',text:result && result.ok ? 'New draft created; prior review retained.' : result.reason});},
    'data-mapping-refresh':function(ctx){
      if(AIAE.preview)return;
      var opts=DM.mappingOptions(ctx.sys), preview=DM.mappingRefreshPreview(ctx.sys), project=ctx.sys.id;
      ui().sheet.open({title:'Preview mapping input refresh',description:'Your historical versions remain unchanged.',width:680,
        body:h`<p>${preview.kept} existing mappings retained for review; ${preview.removed.length} removed because their source or target no longer exists.</p><p>Removed: ${preview.removed.join(', ') || 'none'}</p><p>Changed input versions require renewed individual decisions. Apply creates a draft; it does not approve or start Data Flow.</p><pre class="p-data-contract-json">${JSON.stringify(preview.content.map.nodes.map(function(n){return {source:n.title,fields:n.fields.map(function(f){return {field:f.label,version:f.sourceVersion};})};}),null,2)}</pre>`,primary:'Apply refresh',secondary:'Cancel',onPrimary:function(){var cx=AIAE.ctx(),result;if(!cx.sys || cx.sys.id!==project)return false;commit(cx,'Refresh mapping inputs',function(sys){result=DM.refreshMapping(sys,opts,preview);});if(!result.ok){ui().toast({tone:'warning',text:result.reason});return false;}ui$.mappingVersion=null;return true;}});
    },
    'data-mapping-view-compare':function(ctx){var v=mappingSelected(ctx), store=slice(ctx).mapping, previous=store && store.versions.filter(function(p){return p.id<v.id;}).pop();if(!v)return;ui().sheet.open({title:'Compare mapping versions',description:'Previous and selected immutable contracts, including additions, removals and rule decisions.',width:760,body:h`<h3>Previous: ${previous ? previous.id : 'none'}</h3><pre class="p-data-contract-json">${JSON.stringify(previous || {},null,2)}</pre><h3>Selected: ${v.id}</h3><pre class="p-data-contract-json">${JSON.stringify(v,null,2)}</pre>`,primary:'Close'});},
    'data-mapping-remove':function(ctx,el){var result;if(mappingReadOnly(ctx))return;commit(ctx,'Remove mapping',function(sys){result=DM.saveMappingDecision(sys,{id:el.dataset.id},'remove',DM.mappingOptions(ctx.sys));});ui().toast({tone:result.ok ? 'success' : 'warning',text:result.ok ? 'Mapping removed in a new version.' : result.reason});},
    'data-mapping-undo':function(ctx,el){if(mappingReadOnly(ctx))return;commit(ctx,'Undo mapping decision',function(sys){DM.saveMappingDecision(sys,{from:el.dataset.from,to:el.dataset.to},el.dataset.mode,DM.mappingOptions(ctx.sys));});},
    'data-approve-flow':function(ctx,el){
      if(AIAE.preview){ctx.nav.setView('model');return;}
      if(flowReadOnly(ctx))return;var result,opts={projectId:el.dataset.project,version:Number(el.dataset.version),basis:el.dataset.basis,by:ctx.user && ctx.user.id};
      commit(ctx,'Approve exact Data Flow version',function(sys){result=DM.approveFlow(sys,opts);});ui().toast({tone:result && result.ok ? 'success' : 'warning',text:result && result.ok ? 'Data flow approved.' : result && result.reason || 'Approval not recorded.'});if(result&&result.ok){ctx.jobs.start(ctx.sys.id,'data.model');ctx.nav.setView('model');}
    },
    'data-flow-history':function(ctx,el){ui$.flowVersion=Number(el.value);ctx.rerender();},
    'data-flow-inspect':function(ctx,el){flowEditor(ctx,el.dataset);},
    'data-flow-refresh':function(ctx){
      if(AIAE.preview)return;var opts=DM.flowOptions(ctx.sys),preview=DM.flowRefreshPreview(ctx.sys),project=ctx.sys.id;
      ui().sheet.open({title:'Preview flow input refresh',description:'Prior versions and reviews remain unchanged.',width:680,body:h`<p>Mapping Version ${preview.lineage && preview.lineage.mappingVersion || 'not approved'}. Existing stage decisions are preserved. Changed inputs require renewed review.</p><p>New stage proposals: ${preview.added.length}. Obsolete mapping/rule bindings: ${preview.obsolete.join(', ') || 'none'}. Repair obsolete bindings explicitly.</p><pre class="p-data-contract-json">${JSON.stringify(preview.stages.map(function(s){return {id:s.id,mappings:s.mappingIds,holds:s.holdTargets,mode:s.mode};}),null,2)}</pre>`,primary:'Apply flow refresh',secondary:'Cancel',onPrimary:function(){var cx=AIAE.ctx(),result;if(!cx.sys || cx.sys.id!==project)return false;commit(cx,'Refresh flow contract inputs',function(sys){result=DM.refreshFlow(sys,opts,preview);});if(!result.ok){ui().toast({tone:'warning',text:result.reason});return false;}ui$.flowVersion=null;return true;}});
    },
    'data-flow-draft':function(ctx){var result;commit(ctx,'New flow contract draft',function(sys){result=DM.newFlowDraft(sys,DM.flowOptions(sys));});ui$.flowVersion=null;ui().toast({tone:result.ok ? 'success' : 'warning',text:result.ok ? 'New draft created; prior review retained.' : result.reason});},
    'data-flow-remove':function(ctx,el){if(flowReadOnly(ctx))return;var result;commit(ctx,'Remove flow stage',function(sys){result=DM.removeFlowStage(sys,el.dataset.id,DM.flowOptions(sys));});ui().toast({tone:result.ok ? 'success' : 'warning',text:result.ok ? 'Stage removed in a new version.' : result.reason});},
    'data-flow-view-compare':function(ctx){var v=selectedFlow(ctx);if(!v)return;var store=slice(ctx).flowContracts,prior=store.versions.filter(function(p){return p.id<v.id;}).pop();ui().sheet.open({title:'Compare flow versions',description:'Previous and selected immutable stage contracts and input basis.',width:760,body:h`<h3>Previous Version ${prior ? prior.id : 'none'}</h3><pre class="p-data-contract-json">${JSON.stringify(prior || {},null,2)}</pre><h3>Selected Version ${v.id}</h3><pre class="p-data-contract-json">${JSON.stringify(v,null,2)}</pre>`,primary:'Close'});},
    'data-flow-continue':function(ctx){if(AIAE.preview || !DM.currentFlowApproval(ctx.sys)){ui().toast({tone:'warning',text:'Current flow approval is required.'});return;}ctx.jobs.start(ctx.sys.id,'data.model');ctx.nav.setView('model');},
    'data-retry-job': function (ctx, el) {
      var jk = (el && el.dataset && el.dataset.job) || 'data.match';
      if (AIAE.jobs && AIAE.jobs.start) {
        AIAE.jobs.start(ctx.sys.id, jk);
        AIAE.ctx().rerender();
      }
    },
    'data-approve-model': function (ctx, el) {
      if (AIAE.preview) { ui().advanceAfterApproval(ctx, 'data'); return; }
      if (modelReadOnly(ctx)) return;
      var opts = { projectId: ctx.sys.id, version: Number(el.dataset.version), basis: el.dataset.basis, by: ctx.user && ctx.user.id }, result;
      commit(ctx, 'Approve exact data model version', function (sys) {result=DM.approveModel(sys,opts);if(result.ok&&AIAE.prototypeApprovalsOpen)AIAE.lifecycle.pendingRoles(sys,'data').every(function(role){result=DM.dataStageSignoff(sys,opts.by,role);return result.ok;});});
      ui().toast({ tone: result && result.ok ? 'success' : 'warning', text: result && result.ok ? AIAE.prototypeApprovalsOpen?'Data Design approved for this ER version.':'ER diagram approved. Review the Data Design decision next.' : (result && result.reason || 'Approval not recorded.') });
      if(result&&result.approved)ui().advanceAfterApproval(ctx,'data');
    },
    'data-approve-data-design': function (ctx) {
      if (AIAE.preview) return;
      var reasons = DM.modelReasons(ctx.sys), result;
      if (reasons.length&&!AIAE.prototypeApprovalsOpen) { ui().toast({ tone: 'warning', text: reasons[0] }); return false; }
      if (!DM.currentModelApproval(ctx.sys)) { ui().toast({ tone: 'warning', text: 'Current ER diagram approval is required first.' }); return false; }
      var cap = AIAE.lifecycle && AIAE.lifecycle.canApprove ? AIAE.lifecycle.canApprove(ctx.sys, 'data', ctx.user) : null;
      if (!cap || !cap.roleOk) { ui().toast({ tone: 'warning', text: 'Only a named Data design approver can record this decision.' }); return false; }
      commit(ctx, 'Sign off the data design', function (sys) {var roles=AIAE.prototypeApprovalsOpen?AIAE.lifecycle.pendingRoles(sys,'data'):[cap.role];roles.every(function(role){result=DM.dataStageSignoff(sys,ctx.user.id,role);return result.ok;});});
      if (!result || !result.ok) { ui().toast({ tone: 'warning', text: (result && result.reason) || 'The sign-off was not recorded.' }); return false; }
      ui().toast({ tone: 'success', text: result.approved ? 'Data Design approved.' : 'Sign-off recorded. Waiting for the other named approver.' });
      if(result.approved)ui().advanceAfterApproval(ctx,'data');
      return true;
    },
    'data-model-history': function (ctx, el) { ui$.modelVersion = Number(el.value); ui$.erdSel = null; ctx.rerender(); },
    'data-model-draft': function (ctx) { var result; commit(ctx, 'New data model draft', function (sys) { result = DM.newModelDraft(sys, DM.modelOptions(sys)); }); ui$.modelVersion = null; ui().toast({ tone: result && result.ok ? 'success' : 'warning', text: result && result.ok ? 'New draft created; prior review retained.' : (result && result.reason) }); },
    'data-model-refresh': function (ctx) {
      if (AIAE.preview) return;
      var opts = DM.modelOptions(ctx.sys), preview = DM.modelRefreshPreview(ctx.sys), project = ctx.sys.id;
      ui().sheet.open({ title: 'Preview schema input refresh', description: 'Prior versions and reviews remain unchanged.', width: 680,
        body: h`<p>Mapping Version ${preview.lineage && preview.lineage.mappingVersion || 'not approved'} · Flow Version ${preview.lineage && preview.lineage.flowVersion || 'not approved'}. Existing column and relationship decisions are preserved.</p><p>New target columns: ${preview.added.length}. Obsolete contracts: ${preview.obsolete.join(', ') || 'none'}. Changed inputs require renewed review.</p><pre class="p-data-contract-json">${JSON.stringify({ fields: Object.keys(preview.fields || {}), relations: Object.keys(preview.relations || {}), protection: Object.keys(preview.protection || {}) }, null, 2)}</pre>`,
        primary: 'Apply schema refresh', secondary: 'Cancel', onPrimary: function () { var cx = AIAE.ctx(), result; if (!cx.sys || cx.sys.id !== project) return false; commit(cx, 'Refresh schema inputs', function (sys) { result = DM.refreshModel(sys, opts, preview); }); if (!result || !result.ok) { ui().toast({ tone: 'warning', text: (result && result.reason) || 'The refresh was not applied.' }); return false; } ui$.modelVersion = null; return true; } });
    },
    'data-model-view-compare': function (ctx) { var v = selectedModel(ctx); if (!v) return; var store = slice(ctx).modelContracts, prior = store.versions.filter(function (p) { return p.id < v.id; }).pop(); ui().sheet.open({ title: 'Compare schema versions', description: 'Previous and selected immutable schema contracts and input basis.', width: 760, body: h`<h3>Previous Version ${prior ? prior.id : 'none'}</h3><pre class="p-data-contract-json">${JSON.stringify(prior || {}, null, 2)}</pre><h3>Selected Version ${v.id}</h3><pre class="p-data-contract-json">${JSON.stringify(v, null, 2)}</pre>`, primary: 'Close' }); },
    'data-model-inspect': function (ctx, el) { modelEditor(ctx, el.dataset); },
    'data-model-batch': function (ctx, el) { modelBatch(ctx, el.dataset); },
    'data-request-changes':function(ctx){var topic={sources:'Data sources',mapping:'Field mapping',flow:'Data flow',model:'ER diagram'}[ctx.view]||'Data design';var version=ctx.view==='flow'?selectedFlow(ctx):ctx.view==='model'?selectedModel(ctx):DM.mappingVersion(ctx.sys);ui().requestChangesSheet(ctx,'data',{topic:topic,version:version&&version.id});},
    'data-src-edit': function (ctx, el) { openSourceEditor(ctx,el.dataset.src); },
    'data-src-fields-view': function (ctx, el) {
      var src=sourceItem(ctx,el.dataset.src), rec=DM.sourceRecord(ctx.sys,el.dataset.src); if (!src || !rec) return;
      var fields=rec.fields || [];
      ui().sheet.open({
        title: rec.name + ' - Field evidence',
        description: fields.length + ' recorded fields - ' + rec.provenance + ' - source Version ' + rec.version,
        width: 620,
        body: fields.length ? h`<div class="p-data-fields-wrap">
          <p class="p-data-fields-lead">${rec.file && rec.file.kind==='parsed' ? (DM.currentSourceReview(ctx.sys,src.id) ? 'Locally parsed field names with reviewed meanings.' : 'Locally parsed field names; meanings require your review.') : rec.file && rec.file.kind==='received' ? (DM.currentSourceReview(ctx.sys,src.id) ? 'Workbook received; fields manually defined and reviewed. File not parsed.' : 'Workbook received; fields manually defined. File not parsed; source review pending.') : rec.provenance==='documented reference' ? 'Documented reference definitions, not verified sample rows.' : 'Manually entered field definitions.'}</p>
          <table class="p-data-fields-table">
            <thead><tr><th scope="col">Field name</th><th scope="col">Meaning</th><th scope="col">Type</th><th scope="col">Evidence</th></tr></thead>
            <tbody>${fields.map(function (fld) {
              return h`<tr>
                <td class="p-data-mono">${fld.name}</td><td>${fld.meaning || 'Needs definition'}</td>
                <td><span class="p-data-map-type">${fld.type || 'Not recorded'}</span></td><td>${fld.evidence || rec.provenance}</td>
              </tr>`;
            })}</tbody>
          </table>
        </div>` : h`<div class="c-empty-box">
          <p>No field definitions are recorded for this source.</p><p class="u-subtle">Upload a local CSV/JSON field file or enter documented fields manually in Edit details. XLS/XLSX files need manual field review.</p>
        </div>`,
        primary: 'Edit field definitions',
        secondary: 'Close',
        onPrimary: function () { actions['data-src-edit'](AIAE.ctx(),{dataset:{src:src.id}}); }
      });
    },
    'data-src-upload': function (ctx, el) {
      var srcId=el.dataset.src, projectId=ctx.sys.id, rec=DM.sourceRecord(ctx.sys,srcId); if (!rec || !sourceActor(ctx) || !upstreamReady(ctx)) return;
      var input = document.createElement('input');
      input.type = 'file';
      input.accept='.csv,.json,.xls,.xlsx';
      input.onchange=async function(e){
        var file=e.target.files && e.target.files[0]; if(!file)return;
        var parsed;try{parsed=await parseLocalFile(file);}catch(error){ui().sheet.open({title:'File could not be reviewed',description:file.name,body:h`<p role="alert">${error.message}</p><p>No source record changed.</p>`,primary:'Close',onPrimary:function(){return true;}});return;}
        if(!AIAE.ctx().sys || AIAE.ctx().sys.id!==projectId)return;
        var workbook=parsed.kind==='received', version=file.name+' ('+file.size+' bytes; modified '+(file.lastModified ? new Date(file.lastModified).toISOString() : 'not recorded')+')';
        ui().sheet.open({title:workbook ? 'Workbook received - field review required' : 'Review local field preview',description:file.name+' - '+file.size+' bytes - '+(workbook ? 'not parsed' : parsed.fields.length+' actual field names; '+parsed.rowCount+' rows'),width:680,
          body:h`<div class="p-data-source-upload" id="p-data-source-upload"><p>${workbook ? 'This workbook cannot be parsed locally. Accepting records only its file metadata; enter field definitions manually.' : 'These field names came from the local file. Meanings are still unknown. Only the first three local rows appear below; nothing is sent to a service.'}</p>
            ${parsed.fields.length ? h`<p><strong>Fields:</strong> ${parsed.fields.map(function(f){return f.name;}).join(', ')}</p>` : ''}
            ${parsed.rows.length ? h`<div class="p-data-source-upload__preview"><table><thead><tr>${parsed.fields.map(function(f){return h`<th>${f.name}</th>`;})}</tr></thead><tbody>${parsed.rows.map(function(row){return h`<tr>${parsed.fields.map(function(f){return h`<td>${row[f.name]===null || row[f.name]===undefined ? '' : String(row[f.name])}</td>`;})}</tr>`;})}</tbody></table></div>` : ''}
            ${workbook ? '' : h`<label class="p-data-source-upload__permission"><input type="checkbox" name="confirmed"> I confirm this is permitted synthetic or non-production test data.</label>${ui().input({name:'basis',label:'Permission basis',placeholder:'Data Owner approval: synthetic records for UAT only'})}`}
          </div>`,primary:workbook ? 'Record received workbook' : 'Accept local field list',secondary:'Cancel',onPrimary:function(){
            var box=document.getElementById('p-data-source-upload');if(!box)return false;
            var basis=workbook ? '' : box.querySelector('[name=basis]').value.trim();
            if(!workbook && (!box.querySelector('[name=confirmed]').checked || !basis)){ui().toast({tone:'warning',text:'Confirm permitted synthetic/non-production use and record its basis.'});return false;}
            if(!AIAE.ctx().sys || AIAE.ctx().sys.id!==projectId || !sourceActor(AIAE.ctx()) || !upstreamReady(AIAE.ctx()))return false;
            var result=null, patch={file:{kind:parsed.kind,name:file.name,size:file.size,lastModified:file.lastModified,format:file.name.split('.').pop().toLowerCase(),rowCount:parsed.rowCount},sourceRef:'manual',sourceVersion:version,provenance:workbook ? 'workbook received' : 'local parsed schema',fields:parsed.fields,preview:workbook ? [] : parsed.rows,permittedUse:workbook ? null : 'synthetic-sample',permissionNote:basis};
            commit(AIAE.ctx(),'Review local source file',function(sys){result=DM.saveSource(sys,srcId,patch,sourceActor(AIAE.ctx()),rec.version,projectId);});
            if(!result || !result.ok){ui().toast({tone:'warning',text:result && result.reason || 'The source changed before the file was accepted.'});return false;}
            ui().toast({tone:'success',text:workbook ? 'Workbook recorded. Define its fields before confirmation.' : 'Local field list recorded. Define field meanings before confirmation.'});return true;
          }});
      };
      input.click();
    },
    'data-add-source': function (ctx) {
      if (!sourceActor(ctx) || !upstreamReady(ctx)) return;
      var projectId=ctx.sys.id;
      ui().sheet.open({
        title: 'Add business data source',
        description: 'Describe a source or destination and its available field definitions.',
        width: 520,
        body: h`<div class="c-form-stack" id="p-data-add-form">
          <label class="c-field"><span class="c-field__label">System / Source name</span>
            <input type="text" class="c-input" name="name" required placeholder="e.g. Telephony / IVR Logs" />
          </label>
          <label class="c-field"><span class="c-field__label">System platform</span>
            <input type="text" class="c-input" name="system" required placeholder="e.g. Genesys Cloud, Oracle, PostgreSQL" />
          </label>
          <label class="c-field"><span class="c-field__label">Direction / Role</span>
            <select class="c-select" name="direction">
              <option value="in">Ingestion Source (Leads come into AIAE)</option>
              <option value="out">Destination (Leads handed off / sent out)</option>
              <option value="ref">Reference Data (Lookup / Master codes)</option>
            </select>
          </label>
          <label class="c-field"><span class="c-field__label">Table or API endpoint name</span>
            <input type="text" class="c-input" name="table" placeholder="e.g. T_CALL_LOGS or /api/v1/leads" />
          </label>
        </div>`,
        primary: 'Add source',
        secondary: 'Cancel',
        onPrimary: function () {
          var form = document.getElementById('p-data-add-form');
          if (!form || !AIAE.ctx().sys || AIAE.ctx().sys.id!==projectId || !sourceActor(AIAE.ctx()) || !upstreamReady(AIAE.ctx())) return false;
          var name = form.querySelector('[name="name"]').value.trim();
          var system = form.querySelector('[name="system"]').value.trim();
          var direction = form.querySelector('[name="direction"]').value;
          var table = form.querySelector('[name="table"]').value.trim();
          if (!name || !system) return false;
          var added=null;
          commit(ctx, 'Source added', function (sys) {
            added=DM.addSource(sys, {
              name: name, system: system, direction: direction, table: table,
              by:sourceActor(AIAE.ctx()), status: 'needs-review', fieldCount: 0, added: true,
              icon: direction === 'out' ? 'hand-off' : (direction === 'ref' ? 'table' : 'database'),
              cite: { label: 'Manually described - field and access review pending' }
            });
          });
          if (!added) return false;
          ui().toast({ tone: 'success', text: 'Source added as Needs review with no fields recorded.' });
          ctx.rerender();
          return true;
        }
      });
    },
    'data-match': function (ctx) { var reasons=DM.sourceReadiness(ctx.sys); if (reasons.length) { ui().toast({tone:'warning',text:reasons[0]}); return; } if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id,'data.match'); },
    'data-select': function (ctx, el) { ui$.sel = { kind: el.dataset.kind, id: el.dataset.id }; ctx.rerender(); },
    'data-select-clear': function (ctx) { ui$.sel = null; ctx.rerender(); },
    'data-map-accept': function(ctx,el){mappingEdit(ctx,{id:el.dataset.map,mode:'map'});},
    'data-map-remove': function(ctx,el){actions['data-mapping-remove'](ctx,{dataset:{id:el.dataset.map}});},
    'data-accept-high': function(){ui().toast({tone:'warning',text:'Review each mapping contract individually.'});},
    'data-resolve': function(ctx,el){mappingEdit(ctx,{id:el.dataset.map,mode:'map'});},
    'data-next-conflict': function(ctx){var m=DM.mappingMaps(ctx.sys).filter(function(m){return m.status==='conflict';})[0];if(m)mappingEdit(ctx,{id:m.id,mode:'map'});},
    'data-connect': function(ctx,el){mappingEdit(ctx,{from:el.dataset.from,to:el.dataset.to,mode:'map'});},
    'data-not-needed': function(ctx,el){mappingEdit(ctx,{from:el.dataset.ref,mode:'exclude'});},
    'data-undo-not-needed': function(ctx,el){actions['data-mapping-undo'](ctx,{dataset:{from:el.dataset.ref,mode:'undo-exclude'}});},
    'data-required-rule': function(ctx,el){mappingEdit(ctx,{to:el.dataset.ref,mode:'hold'});},
    'data-required-undo': function(ctx,el){actions['data-mapping-undo'](ctx,{dataset:{to:el.dataset.ref,mode:'undo-hold'}});},
    'data-erd-view': function (ctx, el) { ui$.erdView = el.dataset.v === 'technical' ? 'technical' : 'business'; ctx.rerender(); },
    'data-erd-clear': function (ctx) { ui$.erdSel = null; ctx.rerender(); }
  };

  function viewStatus(key) {
    return function (ctx) {
      var n = DM.counts(ctx.sys);
      if (key === 'sources') return DM.sourceReadiness(ctx.sys).length === 0 ? 'done' : 'current';
      if (key === 'mapping') return DM.currentMappingApproval(ctx.sys) ? 'done' : 'available';
      if(key==='flow')return DM.currentFlowApproval(ctx.sys) ? 'done' : 'available';
      if (key === 'model') return n.protectionChecked === n.protectionTotal ? 'done' : 'available';
      return 'available';
    };
  }

  /* Test cases (flow stage 6) open once the data design is approved. */
  function casesLocked(ctx) {
    if (ctx.sim || !ctx.sys || AIAE.preview) return null;
    var g = ctx.sys.gates || {};
    if (!g.data || g.data.status !== 'approved') return 'Test cases open once the data design is approved.';
    return null;
  }

  AIAE.page('data', {
    versionSelection: function (ctx) {
      if (ctx.view==='mapping') return mappingSelected(ctx)?.id;
      if (ctx.view==='flow') return selectedFlow(ctx)?.id;
      if (ctx.view==='model') return selectedModel(ctx)?.id;
    },
    stage: 'data', requiresSystem: true, layout: 'dashboard',
    title: function (ctx, view) {
      if (ctx.sys && preparationPending(ctx)) return 'Preparing data design';
      return {
        sources: 'Data sources and systems',
        mapping: 'Field Mapping & Transformation',
        flow: 'Data flow',
        model: 'Entity Relationship Diagram (ERD)',
        cases: 'Test and UAT cases'
      }[view] || 'Data Design';
    },
    subtitle: function (ctx, view) {
      if (!ctx.sys) return '';
      if (preparationPending(ctx)) return 'Setting up the Data stage from the approved requirements.';
      if (view === 'flow') return AIAE.preview && !DM.flowVersion(ctx.sys) ? 'Review the journey from source to handoff.' : 'Review the sources, decisions and handoffs behind this design.';
      if (view === 'cases') return AIAE.testCasesView.subtitle(ctx);
      if (approved(ctx)) return 'Data Design is approved. Next: Solution Design.';
      var n = DM.counts(ctx.sys);
      if (view === 'sources') return 'Review source systems, tables and field definitions.';
      if (view === 'mapping' && AIAE.preview && !DM.mappingVersion(ctx.sys)) return 'Review connections from source fields to the lead data model.';
      if (view === 'mapping') return n.confirmed+' reviewed mappings · '+n.suggested+' reference proposals · local contracts only.';
      return 'Inspect relational entity schemas, primary and foreign keys, field provenance, and data protection compliance.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      if (ctx.view === 'cases') return '';
      var art = AIAE.lifecycle.artifact(ctx.sys, 'art-data-mapping');
      if(ctx.view==='flow' && AIAE.preview && !DM.flowVersion(ctx.sys))return ui().statusChip({label:'In review',tone:'info'});
      if(ctx.view==='flow')return ui().statusChip(DM.currentFlowApproval(ctx.sys) ? {label:'Flow contract approved',tone:'success'} : {label:'Flow review required',tone:'warning'});
      if(ctx.view==='mapping' && AIAE.preview && !DM.mappingVersion(ctx.sys))return ui().statusChip({label:'In review',tone:'info'});
      if(ctx.view==='mapping')return ui().statusChip(DM.currentMappingApproval(ctx.sys) ? 'approved' : {label:'Mapping review required',tone:'warning'});
      return art ? ui().statusChip(art.status === 'approved' ? 'approved' : { label: 'Draft · Version ' + (art.version || 1), tone: 'ai' }) : '';
    },
    views: {
      sources: { label: 'Sources', layout: 'dashboard', render: renderSources, mount: mountWithPreparation(mountSourceTable), update: mountWithPreparation(mountSourceTable), status: viewStatus('sources') },
      mapping: { label: 'Field mapping', layout: 'canvas', render: renderMapping, mount: mountWithPreparation(mountMapping), update: mountWithPreparation(mountMapping), status: viewStatus('mapping') },
      flow: { label: 'Data flow', layout: 'canvas', render: renderFlow, mount: mountWithPreparation(mountFlow), update: mountWithPreparation(mountFlow), status: viewStatus('flow') },
      model: { label: 'ER Diagram', layout: 'canvas', render: renderModel, mount: mountWithPreparation(mountModel), update: mountWithPreparation(mountModel), status: viewStatus('model') },
      cases: { label: 'Test cases', layout: 'dashboard', title: AIAE.testCasesView.title, subtitle: AIAE.testCasesView.subtitle, status: AIAE.testCasesView.status, locked: casesLocked, render: AIAE.testCasesView.render, mount: AIAE.testCasesView.mount }
    },
    defaultView: function (ctx) {
      if (!ctx.sys) return 'sources';
      var gates = ctx.sys.gates || {};
      if (gates.data && gates.data.status === 'approved') return 'model';
      var n = DM.counts(ctx.sys);
      if (DM.sourceReadiness(ctx.sys).length) return 'sources';
      if (!n.done) return 'mapping';
      if(!DM.currentFlowApproval(ctx.sys))return 'flow';
      return 'model';
    },
    actions: Object.assign({}, AIAE.testCasesView.actions, actions), forms: AIAE.testCasesView.forms,
    onLeave: function () { AIAE.testCasesView.onLeave(); ui$.flowVersion=null;ui$.mappingVersion=null;ui$.modelVersion=null;ui$.sel = null; ui$.erdSel = null; }
  });
})();
