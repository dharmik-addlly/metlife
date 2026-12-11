/* Read the lifecycle's saved artifacts without creating drafts or changing approvals. */
(function () {
  'use strict';
  var A = window.AIAE, h = A.util.html;
  function list(value) { return Array.isArray(value) ? value : []; }
  function withCurrent(history, current) { return list(history).concat(current ? [current] : []); }
  function section(title, text) { return {title:title, text:text}; }
  function rows(items, title, detail) {
    return list(items).map(function (item) { return section(title(item),detail(item)); });
  }
  function contextReview(ctx) {
    var sys = ctx.sys, c = sys.context || {}, history = list(c.understandingApprovals).slice();
    var content = ctx.content('context');
    var current = A.contextKit.currentUnderstandingApproval(sys,content);
    if (current && !history.some(function (record) { return record.number === current.number; })) history.push(current);
    if (!current && !A.contextKit.clarificationHold(sys,content) &&
      (sys.gates.context.status === 'approved' || list(c.sources).some(function (source) { return source.status === 'read'; }))) {
      var last = history.at(-1);
      history.push({number:last ? last.number + 1 : 1});
    }
    return history;
  }
  function sources(sys) {
    if (sys.data?.sourceVersions?.length) return sys.data.sourceVersions;
    var history = list(sys.data?.sourceApprovals);
    if (!sys.data) return history;
    var selected = A.dataDesignModel.sourceList(sys).map(function (source) {
      return A.dataDesignModel.sourceRecord(sys,source.id);
    });
    if (!selected.length) return history;
    var last = history.at(-1);
    if (last && JSON.stringify(last.sources.map(function (source) { return [source.id,source.version]; })) ===
      JSON.stringify(selected.map(function (source) { return [source.id,source.version]; }))) return history;
    return withCurrent(history,{number:last ? last.number + 1 : 1});
  }
  function collection(ctx) {
    var sys = ctx.sys, page = ctx.pageKey, view = ctx.view;
    if (page === 'context') {
      var c = sys.context || {};
      if (view === 'conversation') return ['clarifications','Clarification questions',list(c.clarificationVersions).length ? c.clarificationVersions : list(c.clarifications).length ? [{number:1}] : []];
      if (view === 'package') return ['package','Context Package',list(c.packageVersions).length ? c.packageVersions : list(c.package).length ? [{number:1}] : []];
      return ['context-review','Context review',contextReview(ctx)];
    }
    if (page === 'requirements') return ['requirements','Business requirements',sys.requirements?.versions];
    if (page === 'data') {
      if (view === 'mapping') return ['mapping','Field mapping',sys.data?.mapping?.versions || sampleArtifact(sys,'art-data-mapping')];
      if (view === 'flow') return ['flow','Data flow',sys.data?.flowContracts?.versions || sampleArtifact(sys,'art-data-flow')];
      if (view === 'model') return ['schema','ER diagram',sys.data?.modelContracts?.versions || sampleArtifact(sys,'art-database-design')];
      if (view === 'sources') return ['sources','Data sources',sources(sys)];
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
      var id = record.number ?? record.v ?? record.id;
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
    if (key === 'context-review') return list(record.document?.sections).map(function (item) {
      return section(item.title, list(item.paragraphs).concat(list(item.items).map(x=>[x.title,x.text].filter(Boolean).join(' — ')),
        list(item.steps).map(x=>[x.title,x.text].filter(Boolean).join(' — '))).filter(Boolean).join('\n\n'));
    });
    if (key === 'package') return rows(record.areas,a=>a.title,a=>a.text);
    if (key === 'requirements') return rows(list(record.items).filter(r=>!r.removed),r=>[r.id,r.title].filter(Boolean).join(' · '),r=>r.description);
    if (key === 'sources') return rows(record.sources,s=>s.name,s=>[record.selectedSourceIds?.includes(s.id) ? 'Included' : 'Excluded',s.system,s.table,list(s.fields).map(f=>f.name+' · '+f.type).join('\n')].filter(Boolean).join('\n'));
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
  A.stageVersions = {state:state,picker:picker,historical:historical,render:render};
})();
