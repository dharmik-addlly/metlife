/* AIAE Lead Nurturing — pages/data.js. Owner: package B3.
 * S16–S19 data design: sources (source grid + data discovery) · mapping (canvas, inspector, "Not mapped yet" tray) ·
 * flow (one lead end to end, flow-lanes) · model (ERD + data protection). Gate 'data'.
 * Params: ?item=MAP-CONSENT (or a field ref) opens the mapping inspector. Content/helpers: data/data-design.js
 * (AIAE.dataDesignModel). Widgets: widgets/mapping-canvas.js, widgets/erd.js, widgets/flow-lanes.js. Styles: css/pages/data.css (p-data-*). */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var DM = AIAE.dataDesignModel;
  var GATE = 'data';

  /* page-load UI state (not persisted) */
  var ui$ = { sel: null, selFromParam: null, erdView: 'business', erdSel: null, collapsed: {} };

  function ui() { return AIAE.ui; }
  function icon(n, o) { return ui().icon(n, o); }
  function lib(ctx) { return DM.lib(ctx.sys); }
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
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'sources', boxed: true, title: 'No data sources yet', body: 'Add the systems your leads come from. AIAE reads their field lists and matches them to the lead nurturing data model.', actions: [ui().button({ label: 'Back to requirements', variant: 'primary', href: ctx.nav.href('requirements', { sys: ctx.sys.id }) })] });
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

  /* ------------------------------------------------------------ sources view */
  function sourceActor(ctx) {
    var id=ctx.user && ctx.user.id, p=id && AIAE.person(id), roles=p && p.roles && p.roles[ctx.sys.workspaceId] || [];
    return !AIAE.preview && p && roles.length && !(roles.length===1 && roles[0]==='viewer') ? id : null;
  }
  function sourcePeople(ctx) { return Object.keys(AIAE.registry.people || {}).map(function(id){return AIAE.registry.people[id];}).filter(function(p){var roles=p.roles && p.roles[ctx.sys.workspaceId] || [];return roles.length && !(roles.length===1 && roles[0]==='viewer');}); }
  function sourceChoices(ctx) { var RM=AIAE.requirementsModel; return RM && RM.sourceChoices ? RM.sourceChoices(ctx.sys) : []; }
  function sourceItem(ctx,id) { return DM.sourceList(ctx.sys).filter(function(x){return x.id===id;})[0] || null; }
  function upstreamReady(ctx) { var RM=AIAE.requirementsModel; return !!(RM && RM.currentCasesApproval && RM.currentCasesApproval(ctx.sys)); }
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
        <label>Project owner<select class="c-select" name="owner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${raw(rec.ownerId===p.id ? ' selected' : '')}>${p.name}</option>`;})}</select></label>
        <label>Approved source record<select class="c-select" name="sourceRef"><option value="">Not recorded</option><option value="manual"${raw(rec.sourceRef==='manual' ? ' selected' : '')}>Manually documented source</option>${choices.map(function(c){return h`<option value="${c.id}"${raw(rec.sourceRef===c.id ? ' selected' : '')}>${c.name} - ${c.eligible ? 'current permitted record' : 'held or permission missing'}</option>`;})}</select></label>
        <label>Source or document version<input class="c-input" name="sourceVersion" value="${rec.sourceVersion || ''}" placeholder="Recorded version, if known"></label>
        <label>Permitted use<select class="c-select" name="permittedUse"><option value="">Not recorded</option><option value="contract-only"${raw(rec.permittedUse==='contract-only' ? ' selected' : '')}>Documented contract only - no sample access</option><option value="synthetic-sample"${raw(rec.permittedUse==='synthetic-sample' ? ' selected' : '')}>Permitted synthetic/non-production sample</option></select></label>
        ${ui().input({name:'permissionNote',label:'Permission basis or restriction',value:rec.permissionNote || '',placeholder:'Who approved this use and what it permits'})}
        <label>Field definitions - one per line: name | type | meaning<textarea class="c-textarea" name="fields" rows="7" placeholder="LEAD_ID | text | Unique lead identifier">${(rec.fields || []).map(function(f){return [f.name,f.type,f.meaning].join(' | ');}).join('\n')}</textarea></label>
        <p class="u-subtle">Local CSV/JSON keys still need a reviewed type and meaning. Workbooks are received but not parsed here.</p>
        <label>Pending input owner<select class="c-select" name="pendingOwner"><option value="">Not recorded</option>${people.map(function(p){return h`<option value="${p.id}"${raw(rec.pending && rec.pending.ownerId===p.id ? ' selected' : '')}>${p.name}</option>`;})}</select></label>
        ${ui().input({name:'pendingAction',label:'Next action for unknown metadata',value:rec.pending && rec.pending.action || ''})}
      </div>`,primary:'Save source version',secondary:'Cancel',onPrimary:function(){
        var form=document.getElementById('p-data-source-editor');if(!form)return false;
        var value=function(name){return form.querySelector('[name='+name+']').value.trim();};
        if(!value('name') || !value('system'))return false;
        var fields;try{fields=parseFieldLines(value('fields'),rec.file && rec.file.kind==='parsed' ? 'locally parsed; human reviewed' : rec.file && rec.file.kind==='received' ? 'workbook; manually defined' : value('sourceRef')==='manual' ? 'manually defined' : rec.provenance);}catch(e){ui().toast({tone:'warning',text:e.message});return false;}
        var ref=value('sourceRef'),choice=choices.filter(function(c){return c.id===ref;})[0],pending=value('pendingOwner') && value('pendingAction') ? {ownerId:value('pendingOwner'),action:value('pendingAction')} : null;
        var patch={name:value('name'),system:value('system'),table:value('table'),ownerId:value('owner') || null,sourceRef:ref || null,sourceVersion:choice && choice.version || value('sourceVersion') || null,permittedUse:value('permittedUse') || null,permissionNote:value('permissionNote'),provenance:ref==='manual' && !rec.file ? 'manual definition' : rec.provenance,fields:fields,pending:pending};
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

    return h`<article class="${'p-data-src' + (conf ? ' is-confirmed' : '')}" data-src="${src.id}" aria-labelledby="p-data-src-${src.id}">
      <header class="p-data-src__head">
        <span class="p-data-src__icon" data-dir="${src.direction || 'in'}" aria-hidden="true">${icon(src.icon || 'database', { size: 18 })}</span>
        <div class="p-data-src__titles">
          <div class="p-data-src__eyebrow-row">
            <span class="p-data-src__dir">${dirLabel}</span>
            ${conf ? ui().statusChip({ label: 'Confirmed', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Needs review', tone: 'warning' })}
          </div>
          <h3 class="p-data-src__title" id="p-data-src-${src.id}">${rec.name}</h3>
          <span class="p-data-src__sys">${rec.system}${rec.table ? ' - ' + rec.table : ''}</span>
        </div>
      </header>

      <div class="p-data-src__body">
        <div class="p-data-src__meta-row">
          <span class="p-data-src__meta-label">${icon('file-text', { size: 13 })}<span>Reference:</span></span>
          <span class="p-data-src__prov-txt">${reference}</span>
        </div>

        <div class="p-data-src__schema-row">
          <span class="p-data-src__schema-info">${icon('table', { size: 13 })}<span><strong>${fCount} ${fCount===1 ? 'field' : 'fields'}</strong> - ${kind}</span></span>
          <div class="p-data-src__schema-btns">
            <button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="data-src-fields" data-src="${src.id}">${icon('list', { size: 13 })}<span>View fields</span></button>
            ${ro ? '' : h`<button type="button" class="c-btn c-btn--tertiary c-btn--sm" data-action="data-src-upload" data-src="${src.id}">${icon('upload', { size: 13 })}<span>Upload field file</span></button>`}
          </div>
        </div>

        ${rec.file ? h`<p class="p-data-src__file">${rec.file.name} - ${rec.file.kind==='parsed' ? 'local field list; '+rec.file.rowCount+' rows checked' : 'received; fields not parsed'}</p>` : ''}
        ${src.gap ? h`<div class="p-data-src__gap">${icon('alert-triangle', { size: 14 })}<span>${src.gap}</span></div>` : ''}
        ${reasons.length ? h`<p class="p-data-src__pending">${reasons[0]}${reasons.length>1 ? ' + '+(reasons.length-1)+' more' : ''}</p>` : ''}
      </div>

      <footer class="p-data-src__foot">
        <span class="p-data-src__owner">${rec.ownerId && person(rec.ownerId) ? 'Owner: '+person(rec.ownerId) : 'Owner: Not recorded'}</span>
        <span class="p-data-src__spacer"></span>
        ${ro ? '' : h`${ui().button({label:'Edit details',variant:'tertiary',size:'sm',action:'data-src-edit',data:{src:src.id}})}${conf ? ui().button({ label: 'Undo review', variant: 'tertiary', size: 'sm', action: 'data-src-unconfirm', data: { src: src.id, version:rec.version, project:ctx.sys.id } }) : ui().button({ label: 'Confirm source', icon: 'check', variant: 'secondary', size: 'sm', action: 'data-src-confirm', data: { src: src.id, version: rec.version, project: ctx.sys.id } })}`}
      </footer>
    </article>`;
  }
  function renderSources(ctx) {
    var s0 = simState(ctx, 'The data sources'); if (s0) return s0;
    if (!AIAE.preview && !upstreamReady(ctx)) return ui().lockedState({title:'Data sources are waiting for approved test cases',reason:'Approve the current Requirements and test cases before preparing Data sources.',href:ctx.nav.href('requirements',{sys:ctx.sys.id,view:'cases'}),hrefLabel:'Review test cases'});
    if (preparationPending(ctx)) return preparationView(ctx);
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx) || AIAE.preview;
    var srcs = DM.sourceList(ctx.sys);
    var blockers=DM.sourceReadiness(ctx.sys), ready=!blockers.length;

    return h`<div class="p-data-sources-page">
      <article class="p-context-package-doc p-data-sources-doc" aria-labelledby="p-data-sources-title">
        <header class="p-context-package-doc__cover">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data Design - Phase 3</span>
            <h2 id="p-data-sources-title">Data sources and systems</h2>
            <p class="u-pkg-cover__sub">Review source definitions, field evidence and permitted test inputs before mapping.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Systems</dt><dd>${srcs.length}</dd></div>
              <div><dt>Reviewed</dt><dd>${n.sourcesConfirmed}/${n.sourcesTotal}</dd></div>
              <div><dt>Status</dt><dd><span class="u-badge ${ready ? 'u-badge--high' : 'u-badge--medium'}">${ready ? 'Ready' : 'Needs review'}</span></dd></div>
            </dl>
          </div>
        </header>

        <div class="p-data-sources-doc__toolbar">
          <div class="p-data-sources-doc__toolbar-title">
            <h3 id="p-data-src-h">Source records <span class="p-data-count">${srcs.length}</span></h3>
            <p>Reference descriptions are documented contracts. Local CSV/JSON files under 2 MB and samples need explicit permission and review. XLS/XLSX fields are entered manually.</p>
          </div>
          <div class="p-data-sources-doc__toolbar-actions">
            ${ro ? '' : h`<button type="button" class="c-btn c-btn--secondary c-btn--sm" data-action="data-add-source">${icon('plus', { size: 14 })}<span>Add data source</span></button>`}
          </div>
        </div>

        <div class="p-data-src-grid" data-tour="source-grid">${srcs.map(function (src) { return sourceCard(ctx, src, ro); })}</div>

        <div data-tour="discovery-panel" hidden></div>

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${ready ? 'Sources ready for mapping' : 'Source review is incomplete'}</strong>
            <span>${ready ? 'Current source versions and upstream decisions are ready.' : 'Review each source individually. This does not approve the full Data stage.'}</span>
            ${blockers.length ? h`<details class="p-data-src-blockers"><summary>${blockers.length} items need attention</summary><ul>${blockers.map(function(reason){return h`<li>${reason}</li>`;})}</ul></details>` : ''}
          </div>
          <div class="u-pkg-actions">
            ${ro ? '' : ui().button({label:'Request changes',variant:'secondary',action:'data-request-changes'})}
            ${ui().button({label:'Continue to Field mapping',iconRight:'arrow-right',variant:'primary',action:'data-continue-sources',disabled:!ready || ro,disabledReason:blockers[0] || (ro ? 'Read-only preview' : null)})}
          </div>
        </footer>
      </article>
    </div>`;
  }

  /* ------------------------------------------------------------ mapping view */
  function mapData(ctx) {
    var c = lib(ctx), s = slice(ctx);
    var maps = DM.mappings(ctx.sys, c);
    var fs = DM.fieldStates(ctx.sys, c);
    var reqOpen = DM.requiredOpen(ctx.sys, c);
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
        var rule = !!s.required[ref];
        var worst = null;
        mine.forEach(function (m) { if (!worst || ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[m.status] || 0) > ({ conflict: 3, suggested: 2, review: 2, confirmed: 1 }[worst] || 0)) worst = m.status; });
        return { ref: ref, id: f.id, label: f.label, tech: e.id + '.' + f.id, type: f.type, pii: f.pii, required: f.required, state: mine.length ? 'mapped' : (open ? 'none' : (rule ? 'rule' : 'default')), status: worst };
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, fields: fields };
    }).filter(function (t) { return t.fields.length; });
    var tray = {
      sources: Object.keys(fs).filter(function (r) { return fs[r].state === 'unmapped'; }).map(function (r) {
        var sp = DM.splitRef(r), node = DM.nodeOf(c, sp.node), u = arr(c.map.unmapped).filter(function (x) { return x.field === r; })[0];
        return { ref: r, label: sp.field, system: node ? node.title : sp.node, hint: u ? u.why : '' };
      }),
      targets: reqOpen.map(function (r) { var sp = DM.splitRef(r.field), e = DM.entityOf(c, sp.node), f = DM.targetField(c, r.field); return { ref: r.field, label: f ? f.label : sp.field, entity: e ? e.title : sp.node, hint: r.why }; })
    };
    return {
      nodes: nodes, transforms: arr(c.map && c.map.transforms), targets: targets,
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
  function inspector(ctx) {
    var sel = currentSel(ctx);
    if (!sel) return '';
    var c = lib(ctx), ro = approved(ctx);
    var title = '', sub = '', body = [], foot = [];
    if (sel.kind === 'mapping') {
      var m = DM.byId(ctx.sys, sel.id);
      if (!m) return '';
      var tr = (m.via || []).map(function (t) { return DM.transformOf(c, t); }).filter(Boolean);
      title = DM.refLabel(c, m.from).split('.').pop() + ' → ' + DM.refLabel(c, m.to);
      sub = m.id;
      var chip = m.status === 'conflict' ? ui().statusChip({ label: 'Conflict', tone: 'danger', icon: 'alert-triangle' }) : (m.status === 'suggested' ? ui().statusChip({ label: 'AI suggestion · ' + m.confidence + '%', tone: 'ai', icon: 'sparkles' }) : ui().statusChip({ label: 'Confirmed', tone: 'success', icon: 'check' }));
      body.push(h`<div class="p-data-insp__row">${chip}${(m.usedIn || []).map(function (u) { return ui().tag({ label: 'Used in ' + u, tone: 'outline' }); })}</div>`);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>From</dt><dd class="p-data-mono">${DM.refLabel(c, m.from)}</dd></div><div><dt>To</dt><dd>${DM.refLabel(c, m.to)}</dd></div>${tr.length ? h`<div><dt>Conversion rule</dt><dd>${tr.map(function (t) { return h`<span class="p-data-insp__rule">${t.title}: ${t.rule}${t.req ? ' (' + t.req + ')' : ''}</span>`; })}</dd></div>` : ''}</dl>`);
      if (m.issue) body.push(h`<div class="p-data-fact" data-tone="danger"><span class="p-data-fact__icon" aria-hidden="true">${icon('alert-triangle', { size: 16 })}</span><div><p class="p-data-fact__title">Why this is a conflict</p><p class="p-data-fact__body">${m.issue}</p></div></div>`);
      else if (m.rationale) body.push(h`<p class="p-data-insp__why">${icon('sparkles', { size: 14 })}<span>${m.rationale}</span></p>`);
      if (m.codes) body.push(h`<div><p class="p-data-insp__label">How the values line up</p>${samplesTable(m.codes, 'Source value', 'Result')}</div>`);
      if (m.samples) body.push(h`<div><p class="p-data-insp__label">Sample records</p>${samplesTable(m.samples, 'Source', 'Lands as')}</div>`);
      if (m.status === 'conflict' && m.precedence && !ro) {
        body.push(h`<div class="p-data-insp__choices" role="group" aria-label="Which source wins"><p class="p-data-insp__label">Which source wins?</p>${m.precedence.map(function (p, i) {
          return h`<button type="button" class="${'p-data-choice' + (i === 0 ? ' is-recommended' : '')}" data-action="data-resolve" data-map="${m.id}" data-precedence="${p.value}"><span class="p-data-choice__label">${p.label}</span><span class="p-data-choice__help">${p.help}</span></button>`;
        })}${m.rule ? h`<p class="p-data-insp__note">${icon('shield', { size: 14 })}<span>${m.rule}</span></p>` : ''}</div>`);
      }
      if (!ro) {
        if (m.status === 'suggested') foot.push(ui().button({ label: 'Remove', variant: 'tertiary', size: 'sm', action: 'data-map-remove', data: { map: m.id } }), ui().button({ label: 'Accept', icon: 'check', variant: 'primary', size: 'sm', action: 'data-map-accept', data: { map: m.id } }));
        else if (m.status === 'confirmed') foot.push(ui().button({ label: 'Remove mapping', variant: 'tertiary', size: 'sm', action: 'data-map-remove', data: { map: m.id } }));
      }
    } else if (sel.kind === 'field') {
      var f = DM.sourceField(c, sel.id);
      if (!f) return '';
      var st = DM.fieldStates(ctx.sys, c)[sel.id] || {};
      var u = arr(c.map.unmapped).filter(function (x) { return x.field === sel.id; })[0];
      title = f.label; sub = DM.refLabel(c, sel.id);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${f.type}${f.pii ? ' · personal data' : ''}</dd></div><div><dt>Status</dt><dd>${st.state === 'unmapped' ? 'Not mapped yet' : (st.state === 'not-needed' ? 'Not needed' : (st.all || []).length + ' mapping' + ((st.all || []).length === 1 ? '' : 's'))}</dd></div></dl>`);
      if (f.samples) body.push(h`<div><p class="p-data-insp__label">Sample values</p><ul class="p-data-insp__vals">${f.samples.map(function (v) { return h`<li class="p-data-mono">${v || '(empty)'}</li>`; })}</ul></div>`);
      (st.all || []).forEach(function (mm) { body.push(h`<button type="button" class="p-data-insp__link" data-action="data-select" data-kind="mapping" data-id="${mm.id}">${icon('arrow-right', { size: 14 })}<span>${DM.refLabel(c, mm.to)}</span></button>`); });
      if (st.state === 'unmapped' && u) {
        body.push(h`<p class="p-data-insp__why">${icon('sparkles', { size: 14 })}<span>${u.why}</span></p>`);
        if (!ro) foot.push(ui().button({ label: 'Not needed', variant: 'tertiary', size: 'sm', action: 'data-not-needed', data: { ref: sel.id } }), u.suggest ? ui().button({ label: 'Map to ' + DM.refLabel(c, u.suggest) + ' (' + u.confidence + '%)', icon: 'check', variant: 'primary', size: 'sm', action: 'data-connect', data: { from: sel.id, to: u.suggest } }) : '');
      } else if (st.state === 'not-needed' && !ro) foot.push(ui().button({ label: 'Undo not needed', variant: 'tertiary', size: 'sm', action: 'data-undo-not-needed', data: { ref: sel.id } }));
    } else {
      var tf = DM.targetField(c, sel.id);
      if (!tf) return '';
      var r = arr(c.map.required).filter(function (x) { return x.field === sel.id; })[0];
      var prov = DM.provenance(ctx.sys, DM.splitRef(sel.id).node, DM.splitRef(sel.id).field, c);
      title = tf.label; sub = DM.refLabel(c, sel.id);
      body.push(h`<dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${tf.type}${tf.required ? ' · required' : ''}</dd></div><div><dt>Gets its value from</dt><dd>${prov.kind === 'mapped' ? prov.refs.map(function (x) { return DM.refLabel(c, x); }).join(', ') : (prov.note || 'No source yet')}</dd></div></dl>`);
      if (r && prov.kind === 'none') {
        body.push(h`<div class="p-data-fact" data-tone="warning"><span class="p-data-fact__icon" aria-hidden="true">${icon('alert-triangle', { size: 16 })}</span><div><p class="p-data-fact__title">Required, with no source</p><p class="p-data-fact__body">${r.why}</p></div></div>`);
        if (!ro) foot.push(ui().button({ label: r.ruleLabel || 'Apply a rule', icon: 'shield', variant: 'primary', size: 'sm', action: 'data-required-rule', data: { ref: sel.id } }));
      } else if (r && prov.kind === 'rule' && !ro) foot.push(ui().button({ label: 'Undo rule', variant: 'tertiary', size: 'sm', action: 'data-required-undo', data: { ref: sel.id } }));
    }
    return h`<aside class="d-inspector p-data-insp" data-tour="mapping-inspector" aria-label="Mapping details">
      <div class="d-inspector__head"><div class="d-inspector__titles"><h2 class="d-inspector__title">${title}</h2><span class="d-inspector__sub p-data-mono">${sub}</span></div>
        <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-select-clear" aria-label="Close details" title="Close">${icon('x')}</button></div>
      <div class="d-inspector__body">${body}</div>
      ${foot.length ? h`<div class="d-inspector__foot">${foot}</div>` : ''}
    </aside>`;
  }
  function mapToolbar(ctx) {
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx);
    return h`<div class="p-data-sources-doc__toolbar">
      <div class="p-data-stats" role="list">
        <span class="p-data-stat" role="listitem" data-tone="success">${icon('check-circle', { size: 14 })}<strong>${n.mapped}</strong><span>of ${n.total} mapped</span></span>
        <span class="p-data-stat" role="listitem" data-tone="ai">${icon('sparkles', { size: 14 })}<strong>${n.suggested}</strong><span>AI matched</span></span>
        ${n.conflicts ? h`<span class="p-data-stat" role="listitem" data-tone="danger">${icon('alert-triangle', { size: 14 })}<strong>${n.conflicts}</strong><span>${n.conflicts === 1 ? 'conflict' : 'conflicts'}</span></span>` : ''}
        ${(n.unmapped + n.requiredOpen) ? h`<span class="p-data-stat" role="listitem" data-tone="warning">${icon('inbox', { size: 14 })}<strong>${n.unmapped + n.requiredOpen}</strong><span>need decision</span></span>` : ''}
      </div>
      <span class="p-data-toolbar__spacer"></span>
      <div class="u-pkg-actions">
        ${n.conflicts ? ui().button({ label: 'Resolve conflict', icon: 'alert-triangle', variant: 'secondary', size: 'sm', action: 'data-next-conflict' }) : ''}
        ${!ro && n.highConf ? ui().button({ label: 'Accept all ≥90% (' + n.highConf + ')', icon: 'check', variant: 'secondary', size: 'sm', action: 'data-accept-high' }) : ''}
      </div>
    </div>`;
  }
  function renderMapping(ctx) {
    if (preparationPending(ctx)) return preparationView(ctx);
    var s0 = simState(ctx, 'The field mapping'); if (s0) return s0;
    if (matchRunning(ctx)) {
      return stepLoaderView(ctx, {
        jobKey: 'data.match',
        title: 'Matching fields & mapping schemas in progress',
        subtitle: 'Comparing discovered source fields with canonical lead entities and proposing transformation rules.',
        agent: 'data-mapping',
        agentTitle: 'Data Mapping agent',
        agentDesc: 'Analyzes schemas, sample values, and generates conversion rules',
        tourKey: 'mapping-canvas'
      });
    }
    if (!slice(ctx).matched) {
      return h`<div class="p-data-sources-page">
        <article class="p-context-package-doc p-data-mapping-doc" aria-labelledby="p-data-mapping-title">
          <header class="p-context-package-doc__cover">
            <div class="u-pkg-cover__left">
              <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
              <h2 id="p-data-mapping-title">Field Mapping & Transformation</h2>
              <p class="u-pkg-cover__sub">Map discovered source fields to canonical lead entities with AI assistance and transformation rules.</p>
            </div>
          </header>
          <div class="p-data-match-empty">
            ${matchRunning(ctx) ? ui().agentCard({ job: AIAE.jobs.get(ctx.sys, 'data.match'), sys: ctx.sys }) : ui().emptyState({ illustration: 'sources', boxed: false, title: 'Match your fields', body: 'AIAE compares the field lists of your sources with the lead nurturing data model and suggests a mapping for each field.', actions: [ui().button({ label: 'Match fields', icon: 'sparkles', variant: 'primary', action: 'data-match' })] })}
          </div>
        </article>
      </div>`;
    }
    var c = lib(ctx);
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx);
    var isDone = n.done || (n.unmapped === 0 && n.conflicts === 0 && n.requiredOpen === 0);
    var mapOk = DM.designApproved(ctx.sys, 'art-data-mapping');

    return h`<div class="p-data-sources-page">
      <article class="p-context-package-doc p-data-mapping-doc" aria-labelledby="p-data-mapping-title">
        <header class="p-context-package-doc__cover">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
            <h2 id="p-data-mapping-title">Field Mapping & Transformation</h2>
            <p class="u-pkg-cover__sub">Map discovered source fields to canonical lead entities with AI confidence matching and conversion rules.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Mapped</dt><dd>${n.mapped}/${n.total}</dd></div>
              <div><dt>Conflicts</dt><dd>${n.conflicts}</dd></div>
              <div><dt>Suggestions</dt><dd>${n.suggested}</dd></div>
              <div><dt>Status</dt><dd><span class="u-badge ${isDone ? 'u-badge--high' : 'u-badge--medium'}">${isDone ? 'Mapped' : 'In Review'}</span></dd></div>
            </dl>
          </div>
        </header>

        ${mapToolbar(ctx)}

        <div class="p-data-map-container">
          <div class="p-data-map-host" data-map-host></div>
        </div>

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${mapOk ? 'Field mapping approved' : (isDone ? 'Field Mapping ready to approve' : 'Review & sign off')}</strong>
            <span>${mapOk ? 'The field mapping is signed off on its own. The data-flow diagram and the ER diagram are approved separately.' : (isDone ? 'All fields mapped and validated. Approve this design to move on to the data flow.' : 'Confirm field mappings and conversion rules to unlock the Lead Data Flow view.')}</span>
          </div>
          <div class="u-pkg-actions">
            ${!ro ? h`<button type="button" class="c-btn c-btn--secondary" data-action="data-request-changes" data-artifact="art-data-mapping">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
            ${!ro && !mapOk ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="data-approve-mapping">${icon('check', { size: 16 })}<span>Approve Field Mapping</span>${icon('arrow-right', { size: 14 })}</button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.href('data', { sys: ctx.sys.id, view: 'flow' })}"><span>Continue to Data Flow</span>${icon('arrow-right', { size: 14 })}</a>`}
          </div>
        </footer>
      </article>
    </div>`;
  }
  function mountMapping(ctx, el) {
    var host = el.querySelector('[data-map-host]');
    if (!host || !AIAE.widgets.mapping) return;
    var data = mapData(ctx);
    var insp = inspector(ctx);
    var sig = JSON.stringify(data) + '|' + String(insp) + '|' + host.clientWidth;
    if (host.__sig === sig && host.__mapping) return;
    host.__sig = sig;
    var m = AIAE.widgets.mapping.render(host, data, {
      id: 'p-data-map-' + ctx.sys.id, label: 'Field mapping: sources to the lead nurturing data model', tour: 'mapping-canvas', trayTour: 'unmapped-tray',
      inspectorInset: insp ? 380 : 0,
      compatible: function (a, b) { return DM.compatible(lib(AIAE.ctx()), a, b) ? true : 'Different kind of value'; },
      onSelect: function (kind, id) { ui$.sel = { kind: kind, id: id }; AIAE.ctx().rerender(); },
      onToggleNode: function (id) { ui$.collapsed[id] = !ui$.collapsed[id]; AIAE.ctx().rerender(); },
      onConnect: function (from, to) {
        var cx = AIAE.ctx(); var made = null;
        commit(cx, 'Mapping drawn', function (sys) { made = DM.connect(sys, from, to); });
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
  var STAGE_LABEL = { capture: 'Capture', match: 'Match', consent: 'Consent check', routing: 'Journey', nurture: 'Nurture', priority: 'Priority', handoff: 'Handoff' };
  function flowSpec(ctx) {
    var fl = lib(ctx).flow || {};
    var keys = Object.keys(fl.stages || {});
    var cards = [], edges = [], prevSys = null;
    keys.forEach(function (k, si) {
      var stg = fl.stages[k];
      var ids = { src: [], sys: [], dst: [] };
      arr(stg.cards).forEach(function (cd, i) {
        var id = k + '-' + i;
        ids[cd.lane] = ids[cd.lane] || [];
        ids[cd.lane].push(id);
        cards.push({ id: id, lane: cd.lane, stage: k, title: cd.title, body: cd.body, tone: cd.tone || 'step', req: cd.req, tags: [] });
      });
      ids.src.forEach(function (a) { if (ids.sys[0]) edges.push({ from: a, to: ids.sys[0], kind: 'data' }); });
      if (ids.sys[0] && prevSys) edges.push({ from: prevSys, to: ids.sys[0], kind: 'control', label: k === 'routing' && fl.stages.consent ? (fl.stages.consent.edgeLabel || '') : '' });
      ids.dst.forEach(function (b) { if (ids.sys[0]) edges.push({ from: ids.sys[0], to: b, kind: 'data' }); });
      if (ids.sys.length) prevSys = ids.sys[ids.sys.length - 1];
      void si;
    });
    return { lanes: arr(fl.lanes), stages: keys.map(function (k, i) { return { id: k, label: STAGE_LABEL[k] || k, n: i + 1 }; }), cards: cards, edges: edges, keys: keys, fl: fl };
  }
  function renderFlow(ctx) {
    if (preparationPending(ctx)) return preparationView(ctx);
    var s0 = simState(ctx, 'The lead flow'); if (s0) return s0;
    if (flowRunning(ctx)) {
      return stepLoaderView(ctx, {
        jobKey: 'data.flow',
        title: 'Tracing lead data flow in progress',
        subtitle: 'Connecting lead ingress channels, identity checks, journey routing, and CRM handoff contracts.',
        agent: 'data-flow',
        agentTitle: 'Data Flow agent',
        agentDesc: 'Validates stage-by-stage data contracts, opt-in gates, and cadence scheduling',
        tourKey: 'lead-flow'
      });
    }
    var c = lib(ctx);
    var sp = flowSpec(ctx);
    var ro = approved(ctx);

    return h`<div class="p-data-sources-page">
      <article class="p-context-package-doc p-data-flow-doc" aria-labelledby="p-data-flow-title">
        <header class="p-context-package-doc__cover">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
            <h2 id="p-data-flow-title">End-to-End Data Flow</h2>
            <p class="u-pkg-cover__sub">Trace how customer records flow through capture, deduplication, consent checks, nurture journeys, and CRM handoff.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Stages</dt><dd>${sp.keys.length}</dd></div>
              <div><dt>Data Links</dt><dd>${sp.edges.length}</dd></div>
              <div><dt>Status</dt><dd><span class="u-badge u-badge--high">Verified</span></dd></div>
            </dl>
          </div>
        </header>

        <div class="p-data-sources-doc__toolbar">
          <div class="p-data-sources-doc__toolbar-title">
            <h3 id="p-data-flow-h">Pipeline Stages <span class="p-data-count">${sp.keys.length}</span></h3>
            <p>Visual lifecycle graph and per-stage input/output data contracts.</p>
          </div>
        </div>

        <div class="p-data-flow__body">
          <div class="p-data-flow__host-wrap">
            <div class="p-data-flow__host" data-flow-host data-tour="lead-flow"></div>
          </div>
          <div class="p-data-steps-section">
            <h4 class="p-data-steps-heading">Stage Input & Output Contracts</h4>
            <div class="p-data-steps" aria-label="Data used by each step">${sp.keys.map(function (k, i) {
              var stg = sp.fl.stages[k];
              return h`<article class="p-data-step">
                <header class="p-data-step__head"><span class="p-data-step__n">${i + 1}</span><h3 class="p-data-step__title">${STAGE_LABEL[k] || k}</h3></header>
                <p class="p-data-step__does">${stg.does}</p>
                <dl class="p-data-step__io">
                  <div><dt>Reads</dt><dd>${arr(stg.reads).map(function (r) { return h`<span class="p-data-ref">${DM.refLabel(c, r)}</span>`; })}</dd></div>
                  <div><dt>Writes</dt><dd>${arr(stg.writes).map(function (r) { return h`<span class="p-data-ref is-target">${DM.refLabel(c, r)}</span>`; })}</dd></div>
                </dl>
                ${arr(stg.rules).length ? h`<ul class="p-data-step__rules">${stg.rules.map(function (r) { return h`<li>${icon('shield', { size: 12 })}<span>${r}</span></li>`; })}</ul>` : ''}
              </article>`;
            })}</div>
          </div>
        </div>

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${DM.designApproved(ctx.sys, 'art-data-flow') ? 'Data-flow diagram approved' : 'Review & sign off'}</strong>
            <span>${DM.designApproved(ctx.sys, 'art-data-flow') ? 'The data-flow diagram is signed off on its own. Only the designs that are not approved yet need another decision.' : 'Verify that data ingress, journey triggers, and downstream handoffs match your architecture before checking the ER Diagram.'}</span>
          </div>
          <div class="u-pkg-actions">
            ${!ro ? h`<button type="button" class="c-btn c-btn--secondary" data-action="data-request-changes" data-artifact="art-data-flow">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
            ${!ro && !DM.designApproved(ctx.sys, 'art-data-flow') ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="data-approve-flow">${icon('check', { size: 16 })}<span>Approve Data Flow</span>${icon('arrow-right', { size: 14 })}</button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.href('data', { sys: ctx.sys.id, view: 'model' })}"><span>Continue to ER Diagram</span>${icon('arrow-right', { size: 14 })}</a>`}
          </div>
        </footer>
      </article>
    </div>`;
  }
  function mountFlow(ctx, el) {
    var host = el.querySelector('[data-flow-host]');
    if (!host || !AIAE.widgets.flowLanes) return;
    var sp = flowSpec(ctx);
    var sig = JSON.stringify([sp.cards, sp.edges]) + host.clientWidth;
    if (host.__sig === sig) return;
    host.__sig = sig;
    if (host.__fl && host.__fl.destroy) host.__fl.destroy();
    host.__fl = AIAE.widgets.flowLanes.render(host, { lanes: sp.lanes, stages: sp.stages, cards: sp.cards, edges: sp.edges, orientation: 'auto', breakpoint: 960, label: 'Lead flow with data sources and destinations' });
  }

  /* ------------------------------------------------------------ model view */
  var PROV_TITLE = { mapped: 'From ', rule: 'Set by a rule: ', derived: 'Worked out: ', system: 'Set by the system', ref: 'Reference list: ', none: 'No source yet' };
  function entities(ctx) {
    var c = lib(ctx), s = slice(ctx);
    var rev = s.revision;
    return arr(c.entities).map(function (e) {
      var fields = arr(e.fields).map(function (f) {
        var p = DM.provenance(ctx.sys, e.id, f.id, c);
        var text = p.kind === 'mapped' ? p.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (p.note || '');
        var ch = rev && arr(rev.changed).filter(function (x) { return x.entity === e.id && x.field === f.id; })[0];
        return { id: f.id, label: f.label, type: f.type, pk: f.pk, fk: f.fk, pii: f.pii, prov: { kind: p.kind, text: text, title: (PROV_TITLE[p.kind] || '') + (p.kind === 'system' || p.kind === 'none' ? '' : text) }, diff: ch ? 'changed' : null, diffTitle: ch ? ch.before + ' → ' + ch.after : null };
      });
      if (rev) arr(rev.added).filter(function (a) { return a.entity === e.id; }).forEach(function (a) {
        var i = fields.map(function (x) { return x.id; }).indexOf(a.after);
        fields.splice(i + 1, 0, { id: a.field.id, label: a.field.label, type: a.field.type, prov: { kind: 'derived', text: a.field.provNote || '', title: a.field.provNote || '' }, diff: 'added', diffTitle: 'Added in this revision' });
      });
      return { id: e.id, title: e.title, tech: e.tech || e.id, icon: e.icon, col: e.col, fields: fields };
    });
  }
  function protectionPanel(ctx) {
    var c = lib(ctx), s = slice(ctx), n = DM.counts(ctx.sys), ro = approved(ctx);
    return h`<section class="p-data-panel p-data-prot" data-tour="protection" aria-labelledby="p-data-prot-h">
      <div class="p-data-panel__head"><h2 class="p-data-panel__title" id="p-data-prot-h">Data protection</h2><span class="p-data-prot__count">${n.protectionChecked} of ${n.protectionTotal} checked</span></div>
      <ul class="p-data-prot__list">${arr(c.protection).map(function (p) {
        var on = !!s.protection[p.id];
        return h`<li class="${'p-data-prot__item' + (on ? ' is-on' : '')}">
          <span class="p-data-prot__icon" aria-hidden="true">${icon(p.icon || 'shield', { size: 16 })}</span>
          <div class="p-data-prot__text"><p class="p-data-prot__title">${p.title}</p><p class="p-data-prot__detail">${p.detail}</p></div>
          ${ro ? (on ? ui().statusChip({ label: 'Checked', tone: 'success', icon: 'check' }) : '') : ui().button({ label: on ? 'Checked' : 'Mark checked', icon: on ? 'check' : null, variant: on ? 'tertiary' : 'secondary', size: 'sm', action: 'data-protect', data: { prot: p.id, on: on ? '0' : '1' }, className: on ? 'p-data-prot__btn is-on' : 'p-data-prot__btn' })}
        </li>`;
      })}</ul>
      ${c.complianceNote ? h`<p class="p-data-prot__note">${icon('info', { size: 14 })}<span>${c.complianceNote}</span></p>` : ''}
    </section>`;
  }
  function erdDetail(ctx) {
    if (!ui$.erdSel) return '';
    var c = lib(ctx);
    var e = DM.entityOf(c, ui$.erdSel.entity), f = e && DM.targetField(c, ui$.erdSel.entity + '.' + ui$.erdSel.field);
    if (!f) return '';
    var p = DM.provenance(ctx.sys, e.id, f.id, c);
    var where = p.kind === 'mapped' ? p.refs.map(function (r) { return DM.refLabel(c, r); }).join(', ') : (p.note || 'No source yet');
    return h`<aside class="p-data-erd-detail" aria-label="Field details">
      <div class="p-data-erd-detail__head"><div><p class="p-data-erd-detail__title">${e.title} · ${f.label}</p><p class="p-data-erd-detail__sub p-data-mono">${e.id}.${f.id}</p></div>
      <button type="button" class="c-btn c-btn--tertiary c-btn--icon c-btn--sm" data-action="data-erd-clear" aria-label="Close field details" title="Close">${icon('x')}</button></div>
      <dl class="p-data-insp__dl"><div><dt>Type</dt><dd>${f.type}${f.pk ? ' · key' : ''}${f.pii ? ' · personal data' : ''}</dd></div><div><dt>Gets its value from</dt><dd>${where}</dd></div></dl>
    </aside>`;
  }
  function renderModel(ctx) {
    if (preparationPending(ctx)) return preparationView(ctx);
    var s0 = simState(ctx, 'The data model'); if (s0) return s0;
    if (modelRunning(ctx)) {
      return stepLoaderView(ctx, {
        jobKey: 'data.model',
        title: 'Generating Entity Relationship Diagram (ERD) in progress',
        subtitle: 'Synthesizing relational schema, primary & foreign keys, table cardinality, and compliance controls.',
        agent: 'data-model',
        agentTitle: 'Data Model agent',
        agentDesc: 'Validates foreign key relationships, personal data (PII) tags, and relational integrity',
        tourKey: 'erd'
      });
    }
    var c = lib(ctx), s = slice(ctx);
    var n = DM.counts(ctx.sys);
    var ro = approved(ctx);

    return h`<div class="p-data-sources-page">
      ${ro ? h`<div class="u-pkg-approved-banner">${icon('check-circle', { size: 18 })}<div><strong>Phase 3: Data Design Approved · Version ${(ctx.sys.gates && ctx.sys.gates.data && ctx.sys.gates.data.version) || 1} locked</strong><p>Sources, mappings, lead flow, and canonical data model are locked. Phase 4: Design & Architecture is unlocked.</p></div><a class="c-btn c-btn--primary c-btn--sm" href="${ctx.nav.stageHref(ctx.sys, 'design')}"><span>Open Design & Architecture</span>${icon('arrow-right', { size: 13 })}</a></div>` : ''}

      <article class="p-context-package-doc p-data-model-doc" aria-labelledby="p-data-model-title">
        <header class="p-context-package-doc__cover">
          <div class="u-pkg-cover__left">
            <span class="p-context-package-doc__eyebrow">AIAE Data Design · Phase 3</span>
            <h2 id="p-data-model-title">Entity Relationship Diagram (ERD) & Data Model</h2>
            <p class="u-pkg-cover__sub">Interactive ER diagram showing relational database tables, primary/foreign keys, entity relationships, and compliance rules.</p>
          </div>
          <div class="u-pkg-cover__right">
            <dl class="u-pkg-stats">
              <div><dt>Tables</dt><dd>${arr(c.entities).length}</dd></div>
              <div><dt>Relations</dt><dd>${arr(c.relations).length}</dd></div>
              <div><dt>Protection</dt><dd>${n.protectionChecked}/${n.protectionTotal}</dd></div>
              <div><dt>Status</dt><dd><span class="u-badge ${ro ? 'u-badge--high' : 'u-badge--medium'}">${ro ? 'Approved' : 'In Review'}</span></dd></div>
            </dl>
          </div>
        </header>

        ${s.revision ? ui().banner({ tone: 'ai', title: 'Revised by AIAE', body: s.revision.note }) : ''}

        <div class="p-data-sources-doc__toolbar">
          <div class="p-data-sources-doc__toolbar-title">
            <h3 id="p-data-model-h">Entity Relationship Diagram (ERD) <span class="p-data-count">${arr(c.entities).length} tables</span></h3>
            <p>Visual schema canvas showing primary/foreign keys and table relationships.</p>
          </div>
          <div class="p-data-seg" role="group" aria-label="Names shown">
            ${ui().button({ label: 'Business names', variant: ui$.erdView === 'business' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'business' }, className: ui$.erdView === 'business' ? 'is-active' : '' })}
            ${ui().button({ label: 'Technical schema (PK/FK)', variant: ui$.erdView === 'technical' ? 'secondary' : 'tertiary', size: 'sm', action: 'data-erd-view', data: { v: 'technical' }, className: ui$.erdView === 'technical' ? 'is-active' : '' })}
          </div>
        </div>

        <div class="p-data-model__body">
          <div class="p-data-model__grid">
            <div class="p-data-erd-host" data-erd-host></div>
            <div class="p-data-model__rail">${protectionPanel(ctx)}</div>
          </div>
        </div>

        <footer class="p-context-package-doc__review u-pkg-footer" data-tour="decision-bar">
          <div>
            <strong>${ro ? 'Data Design approved' : (DM.designApproved(ctx.sys, 'art-database-design') ? 'ER diagram approved' : 'Review & sign off')}</strong>
            <span>${ro ? 'All data sources, field mappings, lead flows, and entity models are locked. Phase 4: Design & Architecture is unlocked.' : 'Verify ER diagram relationships, schema types, and data protection items to sign off on Phase 3 and unlock Design & Architecture.'}</span>
          </div>
          <div class="u-pkg-actions">
            ${!ro ? h`<button type="button" class="c-btn c-btn--secondary" data-action="data-request-changes" data-artifact="art-database-design">${icon('chat', { size: 14 })}<span>Request changes</span></button>` : ''}
            ${!ro ? h`<button type="button" class="c-btn c-btn--approve c-btn--lg" data-action="data-approve-model">${icon('check', { size: 16 })}<span>Approve ER diagram and unlock Design</span>${icon('arrow-right', { size: 14 })}</button>` : h`<a class="c-btn c-btn--primary c-btn--lg" href="${ctx.nav.stageHref(ctx.sys, 'design')}"><span>Continue to Design</span>${icon('arrow-right', { size: 14 })}</a>`}
          </div>
        </footer>
      </article>
    </div>`;
  }
  function mountModel(ctx, el) {
    var host = el.querySelector('[data-erd-host]');
    if (!host || !AIAE.widgets.erd) return;
    var ents = entities(ctx), det = erdDetail(ctx);
    var sig = JSON.stringify(ents) + ui$.erdView + String(det) + host.clientWidth;
    if (host.__sig === sig) return;
    host.__sig = sig;
    AIAE.widgets.erd.render(host, ents, {
      view: ui$.erdView, relations: arr(lib(ctx).relations), id: 'p-data-erd-' + ctx.sys.id, tour: 'erd', labels: false,
      selected: ui$.erdSel, detail: det || null,
      onSelect: function (entity, field) { ui$.erdSel = { entity: entity, field: field }; AIAE.ctx().rerender(); }
    });
  }

  /* ------------------------------------------------------------ actions */
  function after(ctx, msg) { if (msg) ui().toast({ tone: 'success', text: msg }); }
  var actions = {
    'data-retry-preparation': function (ctx) { if (!upstreamReady(ctx)) {ui().toast({tone:'warning',text:'Current test cases approval is required.'});return;}ctx.store.commit('Retry Data preparation',function(st){delete st.systems[ctx.sys.id].dataPreparationHold;});ctx.jobs.start(ctx.sys.id,'data.prepare'); },
    'data-retry': function (ctx) { ctx.nav.setView(ctx.view,{sim:null}); },
    'data-src-confirm': function (ctx, el) {
      var result=null, by=sourceActor(ctx), id=el.dataset.src, version=Number(el.dataset.version), project=el.dataset.project;
      if (!by || !upstreamReady(ctx)) { ui().toast({tone:'warning',text:'Current test cases approval and a known project reviewer are required.'}); return; }
      commit(ctx,'Review source',function(sys){ result=DM.confirmSource(sys,id,{by:by,version:version,projectId:project}); });
      ui().toast(result && result.ok ? {tone:'success',text:'Source Version '+version+' confirmed.'} : {tone:'warning',text:result && result.reasons[0] || 'Source review was not recorded.'});
    },
    'data-src-unconfirm': function (ctx, el) { if (!sourceActor(ctx)) return; commit(ctx,'Undo source review',function(sys){DM.unconfirmSource(sys,el.dataset.src,{by:sourceActor(ctx),version:el.dataset.version,projectId:el.dataset.project});}); },
    'data-src-confirm-all': function (ctx) { ui().toast({tone:'warning',text:'Review each source individually.'}); },
    'data-approve-sources': function (ctx) { actions['data-continue-sources'](ctx); },
    'data-continue-sources': function (ctx) {
      var reasons=DM.sourceReadiness(ctx.sys);
      if (AIAE.preview || !sourceActor(ctx) || reasons.length) { ui().toast({tone:'warning',text:reasons[0] || 'A known project reviewer must continue.'}); return; }
      if (AIAE.jobs && AIAE.jobs.start) AIAE.jobs.start(ctx.sys.id,'data.match');
      ctx.nav.setView('mapping');
    },
    'data-approve-mapping': function (ctx) {
      var sourceBlockers=DM.sourceReadiness(ctx.sys);
      if (sourceBlockers.length) { ui().toast({tone:'warning',text:sourceBlockers[0]}); return; }
      commit(ctx, 'Field mapping confirmed', function (sys) {
        DM.acceptHigh(sys);
        DM.state(sys).done = true;
        if (!AIAE.lifecycle.artifact(sys, 'art-data-mapping')) DM.artMapping(sys, { status: 'draft' });
        DM.approveDesign(sys, 'art-data-mapping', ctx.user && ctx.user.id);
      });
      if (AIAE.jobs && AIAE.jobs.start) {
        AIAE.jobs.start(ctx.sys.id, 'data.flow');
      }
      ui().toast({
        tone: 'success',
        title: 'Field mapping approved',
        text: 'Proceeding to the data-flow diagram...'
      });
      ctx.nav.setView('flow');
    },
    'data-approve-flow': function (ctx) {
      commit(ctx, 'Data-flow diagram approved', function (sys) {
        if (!AIAE.lifecycle.artifact(sys, 'art-data-flow')) DM.artFlow(sys, { status: 'draft' });
        DM.approveDesign(sys, 'art-data-flow', ctx.user && ctx.user.id);
      });
      if (AIAE.jobs && AIAE.jobs.start) {
        AIAE.jobs.start(ctx.sys.id, 'data.model');
      }
      ui().toast({
        tone: 'success',
        title: 'Data-flow diagram approved',
        text: 'Proceeding to the ER diagram...'
      });
      ctx.nav.setView('model');
    },
    'data-retry-job': function (ctx, el) {
      var jk = (el && el.dataset && el.dataset.job) || 'data.match';
      if (AIAE.jobs && AIAE.jobs.start) {
        AIAE.jobs.start(ctx.sys.id, jk);
        AIAE.ctx().rerender();
      }
    },
    'data-approve-model': function (ctx) {
      var pending = [['art-data-mapping', 'field mapping'], ['art-data-flow', 'data-flow diagram']].filter(function (x) { return !DM.designApproved(ctx.sys, x[0]); });
      if (pending.length) {
        ui().toast({ tone: 'danger', title: 'Approve the other data designs first', text: 'Still to approve: ' + pending.map(function (x) { return x[1]; }).join(' and ') + '.' });
        return false;
      }
      return ui().withApprovalLock(ctx, 'data', function () {
        var sys = ctx.sys;
        commit(ctx, 'Approve Data Design', function (sys) {
        DM.approveDesign(sys, 'art-database-design', ctx.user && ctx.user.id);
        DM.confirmAll(sys);
        DM.state(sys).done = true;
        DM.state(sys).matched = true;
        var c = lib(ctx);
        arr(c.protection).forEach(function (p) {
          DM.setProtection(sys, p.id, true);
        });
        if (AIAE.lifecycle && AIAE.lifecycle.approveAsPersonas) {
          AIAE.lifecycle.approveAsPersonas(sys, 'data');
        }
        if (sys.gates && sys.gates.data) {
          sys.gates.data.status = 'approved';
          sys.gates.data.approvedAt = Date.now();
        }
        if (AIAE.CHECKPOINTS && sys.checkpoint && AIAE.CHECKPOINTS.indexOf(sys.checkpoint) < AIAE.CHECKPOINTS.indexOf('data.approved')) {
          sys.checkpoint = 'data.approved';
        }
        if (AIAE.milestones && AIAE.milestones.sync) {
          AIAE.milestones.sync(sys);
        }
        });

        if (AIAE.jobs && AIAE.jobs.startGroup) {
          AIAE.jobs.startGroup(sys.id, ['design.architecture', 'design.prototype']);
        }

        ui().toast({
          tone: 'success',
          title: 'Data Design approved!',
          text: 'Generating Architecture and Prototype in parallel...'
        });

        setTimeout(function () {
          window.location.href = ctx.nav.href('design', { sys: sys.id, view: 'architecture' });
        }, 350);
        return true;
      });
    },
    'data-request-changes': function (ctx, el) {
      /* A change request from one of the three data designs sends only that design back to draft. */
      var artifactId = el && el.dataset && el.dataset.artifact;
      if (artifactId && DM.designApproved(ctx.sys, artifactId)) commit(ctx, 'Reopen data design', function (sys) { DM.reopenDesign(sys, artifactId); });
      if (AIAE.shell && AIAE.shell.openAsk) {
        AIAE.shell.openAsk(true, {
          mode: 'request-changes',
          gate: 'data',
          stage: 'data',
          title: 'Request changes',
          topic: ({ 'art-data-mapping': 'Field mapping', 'art-data-flow': 'Data-flow diagram', 'art-database-design': 'ER diagram' })[artifactId] || 'Data design',
          placeholder: 'Describe what to change in Data design…',
          initialMessage: 'What changes would you like to request for Data design? Describe any data source, mapping rule, lead flow, or schema adjustment below, or pick a suggested topic.',
          chips: [
            'Add phone number normalization rule',
            'Update data retention policy to 3 years',
            'Map WhatsApp opt-in timestamp',
            'Add missing webhook data source'
          ]
        });
        return;
      }
      ui().requestChangesSheet(ctx, 'data');
    },
    'data-src-edit': function (ctx, el) { openSourceEditor(ctx,el.dataset.src); },
    'data-src-fields': function (ctx, el) {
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
            ${workbook ? '' : h`<label class="p-data-source-upload__permission"><input type="checkbox" name="confirmed"> I confirm this is permitted synthetic or non-production test data.</label>${ui().input({name:'basis',label:'Permission basis',placeholder:'Record who approved this test use'})}`}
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
        description: 'Describe a source or destination. Its fields, permission and owner will need review.',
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
    'data-map-accept': function (ctx, el) { commit(ctx, 'Mapping accepted', function (sys) { DM.accept(sys, el.dataset.map); }); after(ctx, 'Mapping accepted.'); },
    'data-map-remove': function (ctx, el) { var id = el.dataset.map; commit(ctx, 'Mapping removed', function (sys) { DM.remove(sys, id); }); ui$.sel = null; after(ctx, 'Mapping removed.'); },
    'data-accept-high': function (ctx) { var ids = []; commit(ctx, 'High-confidence mappings accepted', function (sys) { ids = DM.acceptHigh(sys); }); after(ctx, U.plural(ids.length, 'mapping') + ' accepted.'); },
    'data-resolve': function (ctx, el) { commit(ctx, 'Conflict resolved', function (sys) { DM.resolveConflict(sys, el.dataset.map, el.dataset.precedence); }); after(ctx, 'Conflict resolved.'); },
    'data-next-conflict': function (ctx) { var m = DM.mappings(ctx.sys).filter(function (x) { return x.status === 'conflict'; })[0]; if (m) { ui$.sel = { kind: 'mapping', id: m.id }; ctx.rerender(); } },
    'data-connect': function (ctx, el) { var made = null; commit(ctx, 'Mapping added', function (sys) { made = DM.connect(sys, el.dataset.from, el.dataset.to); }); if (made) ui$.sel = { kind: 'mapping', id: made.id }; after(ctx, 'Mapping added.'); },
    'data-not-needed': function (ctx, el) { commit(ctx, 'Marked not needed', function (sys) { DM.markNotNeeded(sys, el.dataset.ref); }); ui$.sel = null; },
    'data-undo-not-needed': function (ctx, el) { commit(ctx, 'Undo not needed', function (sys) { DM.undoNotNeeded(sys, el.dataset.ref); }); },
    'data-required-rule': function (ctx, el) { commit(ctx, 'Rule applied', function (sys) { DM.decideRequired(sys, el.dataset.ref, 'rule'); }); after(ctx, 'Rule applied.'); },
    'data-required-undo': function (ctx, el) { commit(ctx, 'Rule undone', function (sys) { DM.undoRequired(sys, el.dataset.ref); }); },
    'data-protect': function (ctx, el) { commit(ctx, 'Data protection item', function (sys) { DM.setProtection(sys, el.dataset.prot, el.dataset.on === '1'); }); },
    'data-erd-view': function (ctx, el) { ui$.erdView = el.dataset.v === 'technical' ? 'technical' : 'business'; ctx.rerender(); },
    'data-erd-clear': function (ctx) { ui$.erdSel = null; ctx.rerender(); }
  };

  function viewStatus(key) {
    return function (ctx) {
      var n = DM.counts(ctx.sys);
      if (key === 'sources') return DM.sourceReadiness(ctx.sys).length === 0 ? 'done' : 'current';
      if (key === 'mapping') return n.done ? 'done' : 'available';
      if (key === 'model') return n.protectionChecked === n.protectionTotal ? 'done' : 'available';
      return 'available';
    };
  }

  AIAE.page('data', {
    stage: 'data', requiresSystem: true, layout: 'dashboard',
    title: function (ctx, view) {
      if (ctx.sys && preparationPending(ctx)) return 'Preparing data design';
      return {
        sources: 'Data sources and systems',
        mapping: 'Field Mapping & Transformation',
        flow: 'End-to-End Lead Data Flow',
        model: 'Entity Relationship Diagram (ERD)'
      }[view] || 'Data Design';
    },
    subtitle: function (ctx, view) {
      if (!ctx.sys) return '';
      if (preparationPending(ctx)) return 'Setting up the Data stage from the approved requirements.';
      if (approved(ctx)) return 'Data Design is approved and locked. Phase 4: Design & Architecture is unlocked.';
      var n = DM.counts(ctx.sys);
      if (view === 'sources') return 'Review source definitions, field evidence and permitted test inputs before mapping.';
      if (view === 'mapping') return n.mapped + ' of ' + n.total + ' fields mapped with transformation rules and AI confidence scoring.';
      if (view === 'flow') return 'Follow one lead from intake to sales handoff and verify data contracts at each step.';
      return 'Inspect relational entity schemas, primary and foreign keys, field provenance, and data protection compliance.';
    },
    headerActions: function (ctx) {
      if (!ctx.sys || ctx.sim) return '';
      var art = AIAE.lifecycle.artifact(ctx.sys, 'art-data-mapping');
      return art ? ui().statusChip(art.status === 'approved' ? 'approved' : { label: 'Draft · Version ' + (art.version || 1), tone: 'ai' }) : '';
    },
    views: {
      sources: { label: 'Sources', layout: 'dashboard', render: renderSources, mount: mountWithPreparation(), update: mountWithPreparation(), status: viewStatus('sources') },
      mapping: { label: 'Field mapping', layout: 'canvas', render: renderMapping, mount: mountWithPreparation(mountMapping), update: mountWithPreparation(mountMapping), status: viewStatus('mapping') },
      flow: { label: 'Data flow', layout: 'canvas', render: renderFlow, mount: mountWithPreparation(mountFlow), update: mountWithPreparation(mountFlow), status: viewStatus('flow') },
      model: { label: 'ER Diagram', layout: 'canvas', render: renderModel, mount: mountWithPreparation(mountModel), update: mountWithPreparation(mountModel), status: viewStatus('model') }
    },
    defaultView: function (ctx) {
      if (!ctx.sys) return 'sources';
      var n = DM.counts(ctx.sys);
      if (DM.sourceReadiness(ctx.sys).length) return 'sources';
      if (!n.done) return 'mapping';
      return 'model';
    },
    actions: actions,
    onLeave: function () { ui$.sel = null; ui$.erdSel = null; }
  });
})();
