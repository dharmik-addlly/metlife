(function () {
  'use strict';
  var A = window.AIAE, U = A.util, h = U.html, M = A.improvements;
  function projectLogViews(ctx) {
    return A.workspaceAccess.visible(ctx,A.workspaceAccess.stageFor('improvements'));
  }
  function logType(ctx) {
    if (ctx.pageKey === 'improvements') return ctx.view;
    var report = M.state(ctx.sys).reports.find(function (item) { return item.id === ctx.params.report; });
    var type = ctx.params.logType || (report && M.category(report));
    var allowed = projectLogViews(ctx);
    return allowed.find(function (view) { return view.key === type; })?.key || allowed[0]?.key;
  }
  function link(ctx, type, extra) {
    var legacy = ctx.pageKey === 'improvements';
    return ctx.nav.href(legacy?'improvements':'system',Object.assign({
      sys:ctx.sys.id, view:legacy?type:'logs', logType:legacy?null:type, tour:null, tourId:null, demo:null
    },extra || {}));
  }
  function savedLink(ctx) {
    return link(ctx,logType(ctx),{at:null,atsys:null,preview:null,freeze:null});
  }
  function openLog(ctx, project, log) {
    ctx.ui.modal.open({
      title:log.title, description:project.name+' · '+log.count+' records · '+U.fmtDateTime(log.at,project.market), size:'lg',
      body:h`<pre class="p-improvements-log" role="region" aria-label="Log contents" tabindex="0">${log.text}</pre>`, secondary:'Close'
    });
  }
  function readOnly(ctx) { return A.preview || !M.canWrite(ctx.sys,ctx.user && ctx.user.id); }
  function reportsFor(ctx) { return M.state(ctx.sys).reports.filter(function (report) { return M.category(report) === logType(ctx); }); }
  function current(ctx) { var reports=reportsFor(ctx); return reports.find(function (report) { return report.id === ctx.params.report; }) || (!ctx.params.report ? reports.slice(-1)[0] : null); }
  function heading(ctx, title, description) {
    return h`<header class="wf-heading"><div><h1 id="s-page-title">${title}</h1><p>${description}</p></div></header>
      ${!M.canWrite(ctx.sys,ctx.user && ctx.user.id) ? ctx.ui.banner({tone:'info',title:'Read-only access',body:'You can review logs and recommendations. A workspace contributor can add logs and prepare lifecycle changes.'}) : ''}
      ${A.preview ? ctx.ui.banner({tone:'info',title:'Sample walkthrough',body:'Open saved work to import logs and prepare an improvement.',actions:[{label:'Open saved work',href:savedLink(ctx),variant:'secondary'}]}) : ''}`;
  }
  function wrap(render) { return function (ctx) {
    if (ctx.sim === 'loading') return h`<div class="wf-page">${ctx.ui.skeleton({kind:'card',count:2})}</div>`;
    if (ctx.sim === 'error') return h`<div class="wf-page">${ctx.ui.errorState({title:'This view could not be loaded',body:'Try opening the saved logs and recommendations again.',retryAction:'imp-retry'})}</div>`;
    return h`<div class="wf-page p-improvements">${render(ctx)}</div>`;
  }; }
  function logs(ctx) {
    var type=logType(ctx), business=type==='business', label=business?'Business logs':'Technical logs';
    var list=ctx.sim==='empty'?[]:M.state(ctx.sys).logs.filter(function (log) {return M.category(log)===type;});
    var reports=ctx.sim==='empty'?[]:reportsFor(ctx), report=ctx.sim==='empty'?null:current(ctx);
    if (!type) return '';
    return h`${heading(ctx,'AI recommendations','Upload logs from this project to get recommendations from AIAE.')}
      ${ctx.pageKey==='system'?h`<nav class="p-improvements-types" aria-label="Log type">${projectLogViews(ctx).map(function (view) {return h`<a class="c-btn c-btn--secondary c-btn--sm" href="${link(ctx,view.key)}" ${view.key===type?U.raw('aria-current="page"'):''}>${view.label}</a>`;})}</nav>`:''}
      <section class="wf-card"><header class="wf-card-head"><div><h2>Upload ${label.toLowerCase()}</h2><p>${business?'Add records of lead activity, follow-ups and outcomes.':'Add records of system errors, failed requests or other technical activity.'}</p></div></header>
        <form class="wf-card-body p-improvements-form" data-form="imp-import">
          <label class="c-label" for="imp-file">Log file <span class="c-label__required" aria-hidden="true">*</span><span class="sr-only"> (required)</span></label>
          <input id="imp-file" name="file" type="file" required aria-describedby="imp-file-help" accept=".txt,.log,.csv,.json,.jsonl,.ndjson" ${readOnly(ctx)?U.raw('disabled'):''}>
          <p id="imp-file-help" class="p-improvements-note">Text, CSV, JSON or JSONL · up to 250 KB and 2,000 records. Use a sample or redacted export. Logs stay in this browser.</p>
          <p class="p-improvements-error" data-error role="alert"></p>
          <p class="p-improvements-note" data-upload-status role="status"></p>
          <div class="p-improvements-actions">${ctx.ui.button({label:'Upload and analyze',type:'submit',variant:'primary',icon:'upload',disabled:readOnly(ctx),disabledReason:'Use a contributor account in saved work to upload logs.'})}</div>
        </form>
      </section>
      ${list.length?h`<details class="wf-card p-improvements-history"><summary>Uploaded logs (${list.length})</summary>${list.slice().reverse().map(function (log) {return h`<div class="p-improvements-import"><span><strong>${log.title}</strong><small>${log.count} records · ${U.fmtDateTime(log.at,ctx.sys.market)}</small></span><div class="p-improvements-actions">${ctx.ui.button({label:'View logs',variant:'tertiary',size:'sm',action:'imp-view-log',data:{id:log.id}})}${!reports.some(function (r) {return r.logIds.indexOf(log.id)!==-1;})?ctx.ui.button({label:'Analyze',variant:'secondary',size:'sm',action:'imp-analyze-log',data:{id:log.id},disabled:readOnly(ctx),disabledReason:'Use a contributor account in saved work to analyze logs.'}):''}</div></div>`;})}</details>`:''}
      <section aria-labelledby="imp-results-title"><h2 id="imp-results-title" tabindex="-1">Recommendations</h2>
        ${reports.length?h`<nav class="p-improvements-versions" aria-label="Recommendation artifacts">${reports.slice().reverse().map(function (r) {return h`<a href="${link(ctx,type,{report:r.id})}" ${r===report?U.raw('aria-current="page"'):''}>Version ${r.version}<small>${U.fmtDate(r.at)}</small></a>`;})}</nav>`:''}
        ${report?artifact(ctx,report):ctx.ui.emptyState({title:ctx.params.report?'Recommendations not found':'Your recommendations will appear here',body:ctx.params.report?'Choose an available version above or upload a log file.':'Upload '+label.toLowerCase()+' above. AIAE will analyze the file and show suggested improvements here.'})}
      </section>`;
  }
  function artifact(ctx, report) {
    var logs = M.state(ctx.sys).logs.filter(function (log) { return report.logIds.indexOf(log.id)!==-1; });
    return h`<article class="wf-card" data-tour="improvement-artifact"><header class="wf-card-head"><div><span class="wf-badge">AIAE proposal · Version ${report.version}</span><h2>${report.title}</h2><p>${report.recordCount} records reviewed from ${logs.length} imports · ${U.fmtDateTime(report.at,ctx.sys.market)}</p></div>${ctx.ui.button({label:'Download artifact',variant:'secondary',size:'sm',action:'imp-download',data:{id:report.id},icon:'download'})}</header>
      <div class="wf-card-body p-improvements-report">
        <p class="p-improvements-note">Local demo analysis identifies matching log signals. Confirm causes, scope and success measures before implementation; expected improvements have not been measured.</p>
        ${report.focus ? h`<section><h3>Your review focus</h3><p>${report.focus}</p></section>` : ''}
        <section><h3>Source logs</h3><ul>${logs.map(function (log) { return h`<li>${ctx.ui.button({label:log.title,action:'imp-view-log',data:{id:log.id},variant:'tertiary',size:'sm'})} · ${log.count} records</li>`; })}</ul></section>
        ${!report.suggestions.length ? h`<section><h3>No supported improvement signals found</h3><p>No matching improvement signals were found in this file. Add a relevant export with event names and outcomes, then analyze it again. This result does not establish that the system is healthy.</p></section>` : ''}
        ${report.suggestions.map(function (suggestion, i) {
          var request = report.requests.find(function (r) { return r.suggestionId === suggestion.id; });
          var ready = !readOnly(ctx);
          return h`<section class="p-improvements-suggestion"><h3>${i+1}. ${suggestion.title}</h3><p>${suggestion.observation}</p>
            <details><summary>Supporting evidence · ${suggestion.count} matching records</summary>${suggestion.evidence.map(function (e) { return h`<div class="p-improvements-evidence"><strong>${e.source} · record ${e.number}</strong><pre>${e.text}</pre></div>`; })}<p class="p-improvements-note">Up to three excerpts shown. Open the source logs for the complete import.</p></details>
            <h4>Proposed change</h4><p>${suggestion.proposal}</p><h4>How to verify it</h4><ul>${suggestion.acceptance.split('\n').map(function (line) { return h`<li>${line}</li>`; })}</ul>
            <p><strong>Lifecycle review:</strong> Requirements → ${suggestion.stage==='Requirements'?'design review':suggestion.stage} → Test Cases → Prototype approval → Build Plan → Build → Testing & Handover. Other dependent stages reopen where required.</p>
            ${request ? h`<div class="wf-notice"><strong>${request.requirementId} saved as a draft</strong><p>Requested scope: ${request.request}</p><p>Requirements Version ${request.requirementsVersion}. The recommendation is linked to the draft; the Lead Management system is updated only after lifecycle review, build and handover.</p>${ctx.sys.gates.context.status!=='approved' ? h`<p>Complete the Context review before approving this requirements draft.</p>${ctx.ui.button({label:'Continue in Context',variant:'primary',href:ctx.nav.href('context',{sys:ctx.sys.id,view:ctx.nav.bestView(ctx.sys,'context'),tour:null,tourId:null,demo:null})})}` : ''}${A.tour.allows('requirements',{},ctx)?ctx.ui.button({label:'Review requirement',variant:'secondary',href:ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:request.requirementId,tour:null,tourId:null,demo:null})}):h`<p>The Business team can review this draft in Requirements.</p>`}</div>` : h`<form class="p-improvements-form" data-form="imp-build" data-report="${report.id}" data-suggestion="${suggestion.id}">
              ${ctx.ui.textarea({name:'request',label:'Ask AIAE to build on this recommendation',rows:3,placeholder:'For example: '+suggestion.proposal,required:true,id:'imp-request-'+suggestion.id})}
              <p class="p-improvements-note">Creates a requirements draft and reopens downstream reviews. Previous versions and approval history remain available.</p>
              ${!ready ? h`<p class="p-improvements-note">${A.preview?'Open saved work to prepare a lifecycle draft.':'A workspace contributor can prepare this lifecycle draft.'}</p>` : ''}
              <p class="p-improvements-error" data-error role="alert"></p>
              ${ctx.ui.button({label:'Build on this recommendation',type:'submit',variant:'primary',icon:'sparkles',disabled:!ready,disabledReason:A.preview?'Open saved work to prepare a lifecycle draft.':'Use a contributor account to prepare a lifecycle draft.'})}
            </form>`}
          </section>`;
        })}
      </div></article>`;
  }
  function showReport(ctx,report) {
    var type=M.category(report);
    if(ctx.pageKey==='improvements')ctx.nav.setView(type,{report:report.id});
    else ctx.nav.setView('logs',{logType:type, report:report.id});
    requestAnimationFrame(function () {var title=document.getElementById('imp-results-title');if(title){title.scrollIntoView({block:'start'});title.focus({preventScroll:true});}});
  }
  function error(form, e) { form.querySelector('[data-error]').textContent = e.message || 'Something went wrong. Try again.'; }
  function mutate(ctx, label, fn) { return ctx.store.commit(label,function (st) { return fn(st.systems[ctx.sys.id]); }); }
  var page = {
    requiresSystem:true, header:false, compactHead:false, tabs:true,
    views:{technical:{label:'Technical logs',render:wrap(logs)},business:{label:'Business logs',render:wrap(logs)}},
    defaultView:function (ctx) {
      var report=M.state(ctx.sys).reports.find(function (item) {return item.id===ctx.params.report;});
      return M.category(report);
    },
    actions:{
      'imp-retry':function (ctx) { ctx.nav.setView(null,{sim:null}); },
      'imp-analyze-log':function (ctx,el) {
        var log=M.state(ctx.sys).logs.find(function (item) {return item.id===el.dataset.id;});
        if(!log || M.category(log)!==logType(ctx))return;
        try {
          var report=mutate(ctx,'Analyze Lead Management logs',function (sys) {return M.analyze(sys,[el.dataset.id],'',ctx.user.id);});
          showReport(ctx,report);
        } catch(e) {ctx.ui.toast({tone:'danger',text:e.message});}
      },
      'imp-view-log':function (ctx,el) {
        var log=M.state(ctx.sys).logs.find(function (item) { return item.id===el.dataset.id; });
        if(log && M.category(log)===logType(ctx))openLog(ctx,ctx.sys,log);
      },
      'imp-download':function (ctx) {
        var report=current(ctx); if(!report)return;
        var text=report.title+' · Version '+report.version+'\n'+ctx.sys.name+'\nLocal demo analysis; proposals require review.\n\nReview focus: '+(report.focus||'General review')+'\n';
        report.suggestions.forEach(function (s) { text+='\n'+s.title+'\n'+s.observation+'\n\nProposed change\n'+s.proposal+'\n\nVerification\n'+s.acceptance+'\n\nEvidence\n'+s.evidence.map(function (e) { return e.source+' · record '+e.number+'\n'+e.text; }).join('\n')+'\n'; });
        if(!report.suggestions.length)text+='\nNo supported improvement signals found. This does not establish system health.\n';
        text+='\nLifecycle requests\n'+report.requests.map(function (r) { return r.requirementId+' · Requirements Version '+r.requirementsVersion+'\n'+r.request; }).join('\n');
        var url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'})), a=document.createElement('a'); a.href=url;a.download='improvement-review-v'+report.version+'.txt';a.click();setTimeout(function () {URL.revokeObjectURL(url);},1000);
      }
    },
    forms:{
      'imp-import':async function (ctx,form) {
        if(form.dataset.busy)return;
        var button=form.querySelector('[type="submit"]'), input=form.elements.file, status=form.querySelector('[data-upload-status]');
        form.dataset.busy='1';button.disabled=true;input.disabled=true;form.setAttribute('aria-busy','true');
        form.querySelector('[data-error]').textContent='';status.textContent='Analyzing your logs...';
        try {
          var file=input.files[0];
          if(!file)throw Error('Choose a log file to upload.');
          if(file.size>M.limit)throw Error('Use a file smaller than 250 KB.');
          var format=file.name.split('.').pop().toLowerCase(), text=await file.text();
          var report=mutate(ctx,'Upload and analyze Lead Management logs',function (sys) {
            var log=M.addLog(sys,file.name.slice(0,120),text,format,ctx.user.id,logType(ctx));
            return M.analyze(sys,[log.id],'',ctx.user.id);
          });
          showReport(ctx,report);
          ctx.ui.toast({tone:'success',text:'Analysis complete. Your recommendations are ready to review.'});
        } catch(e){status.textContent='';error(form,e);}
        finally {delete form.dataset.busy;form.removeAttribute('aria-busy');button.disabled=readOnly(ctx);input.disabled=readOnly(ctx);}
      },
      'imp-build':function (ctx,form,data) {
        if (current(ctx)?.id !== form.dataset.report) return;
        try {var request=mutate(ctx,'Prepare improvement requirements',function (sys) {return M.build(sys,form.dataset.report,form.dataset.suggestion,data.request,ctx.user.id);});ctx.ui.toast({tone:'success',text:request.requirementId+' saved in Requirements. '+(ctx.sys.gates.context.status==='approved'?'Review the draft to continue.':'Continue in Context to complete the required review.')});}
        catch(e){error(form,e);}
      }
    }
  };
  A.page('improvements',page);
  A.logReview = {
    view:{label:'AI recommendations',header:false,render:wrap(logs)},
    actions:page.actions, forms:page.forms, logType:logType
  };
})();
