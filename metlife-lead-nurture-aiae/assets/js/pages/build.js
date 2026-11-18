/* Page 18 — versioned local Build candidate workspace. No timers execute tools or approve code. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util, h = U.html;
  function ui() { return A.ui; }
  function model() { return A.buildModel; }
  function icon(name, size) { return ui().icon(name, { size: size || 16 }); }
  function ref() { return !!A.preview; }
  function candidate(ctx) { return ref() ? model().reference(ctx.sys) : model().current(ctx.sys); }
  function files(c) { return c && c.files ? Object.keys(c.files).map(function (path) { return c.files[path]; }) : []; }
  function tasks(c) { return c && c.tasks || []; }
  function owner(value) { return value && typeof value === 'object' ? value.id : value || 'Unassigned'; }
  function who(id) { var p = id && A.person(id); return p ? p.name : id || 'Not assigned'; }
  function reviewer(ctx) { var value = ctx.sys.approvers && ctx.sys.approvers.prReviewer; return Array.isArray(value) ? value[0] : value; }
  function currentUser(ctx) { return ctx.session && ctx.session.userId; }
  function isEditor(ctx) { var p=A.person(currentUser(ctx)),roles=p&&p.roles&&p.roles[ctx.sys.workspaceId]; return Array.isArray(roles)&&roles.some(function(role){return role!=='viewer';}); }
  function pageHref(ctx, page, view, extra) { return ctx.nav.href(page, Object.assign({ sys: ctx.sys.id, view: view }, extra || {})); }
  function button(label, action, extra) { return ui().button(Object.assign({ label: label, action: action, variant: 'secondary', size: 'sm' }, extra || {})); }
  function flag(label, tone) { return h`<span class="b18-status" data-tone="${tone || 'muted'}">${label}</span>`; }
  function hash(value) { return value ? h`<code class="b18-hash" title="${value}">${String(value).slice(0, 12)}…</code>` : h`<span class="b18-muted">Not recorded</span>`; }
  function storageScope(ctx) { return ctx.store.backend==='local'?'Local storage':ctx.store.backend==='window'?'This tab only':'Memory only'; }
  function sourcesCount(c) { return files(c).filter(function (f) { return !!f.baseline; }).length; }
  function selected(ctx, c) { var list = files(c); return list.find(function (f) { return f.path === ctx.params.file; }) || list[0] || null; }
  function holds(ctx) { return ref() ? [] : model().reasons(ctx.sys); }
  function canEdit(ctx, c) { return !ref() && isEditor(ctx) && !!c && model().inputReasons(ctx.sys).length === 0 && c.inputs === model().options(ctx.sys).basis; }
  function toast(result, success) { ui().toast({ tone: result && result.ok ? 'success' : 'warning', text: result && result.ok ? success : result && result.reason || 'The decision could not be recorded.' }); }
  function syncMutation(ctx, label, fn) { var result; ctx.store.commit(label, function (state) { result = fn(state.systems[ctx.sys.id]); }); ctx.rerender(); return result; }
  // Read-only presentation fixtures: these never enter the candidate model or approval store.
  function demoStage(ctx) { return ['failure','correction','review'].indexOf(ctx.params.demoStage)>=0?ctx.params.demoStage:'review'; }
  function demoJourney(ctx) {
    return h`<section class="b18-demo-journey" aria-label="Sample Build journey"><div><span class="b18-eyebrow">SAMPLE WALKTHROUGH</span><strong>From approved Plan to test-ready candidate</strong><p>Illustrative progress and results · no code runs and no saved approvals change.</p></div><ol>${['Plan approved','Changes prepared','Checks & correction','Independent review','Test handoff'].map(function(label,i){return h`<li><span>${i+1}</span>${label}</li>`;})}</ol></section>`;
  }
  function demoChecks(ctx) {
    var failed=demoStage(ctx)==='failure';
    var rows=[['Consent suppression','Missing permission must prevent contact',failed?'Sample result · failed':'Sample result · passed'],['Duplicate handling','Repeated event creates no second lead','Sample result · passed'],['Supplied score','Legacy score is retained without recalculation','Sample result · passed']];
    return h`<section class="b18-panel" data-tour="ai-checks" data-demo-stage="${demoStage(ctx)}"><header class="b18-panel__head"><div><span class="b18-kicker">SAMPLE CHECK RESULTS</span><h3>${failed?'A consent check needs a correction':'The corrected candidate is ready for review'}</h3><p>Illustrative case outcomes for this walkthrough. Actual saved-work checks remain unrun.</p></div>${flag(failed?'1 sample failure':'3 sample passes',failed?'amber':'green')}</header><div class="b18-check-list">${rows.map(function(row,i){return h`<div><span class="b18-check-icon">${icon(failed&&i===0?'alert-circle':'check',17)}</span><div><strong>${row[0]}</strong><p>${row[1]}</p></div>${flag(row[2],failed&&i===0?'amber':'green')}</div>`;})}</div><footer class="b18-panel__foot"><span>${icon('info',16)}Expected results stay fixed when the implementation is corrected.</span><a class="c-btn c-btn--secondary c-btn--sm" href="${pageHref(ctx,'build','changes',{demoStage:failed?'correction':'review'})}">${failed?'See the sample correction':'Review the sample candidate'} ${icon('arrow-right',14)}</a></footer></section>`;
  }
  function demoCorrection(ctx) {
    return h`<section class="b18-protection b18-demo-correction" data-tour="ai-finding"><span>${icon('git-branch',22)}</span><div><span class="b18-kicker">SAMPLE CORRECTION · CANDIDATE 02</span><h3>Restore the consent guard; keep the expected result</h3><p>The sample failure showed a missing permission reaching the contact route. The correction returns a held outcome before that route. Human-owned changes and supplied scores stay intact.</p><div class="b18-demo-code"><div><strong>Before · sample failure</strong><code>missing permission → contact route</code></div><div><strong>After · sample correction</strong><code>missing permission → held, no contact</code></div></div></div></section>`;
  }
  function demoReview(ctx) {
    if(demoStage(ctx)!=='review')return h`<section class="b18-panel" data-tour="ai-review"><header class="b18-panel__head"><div><span class="b18-kicker">SAMPLE INDEPENDENT REVIEW</span><h3>${demoStage(ctx)==='failure'?'Review held until the consent finding is corrected':'Correction prepared for independent review'}</h3><p>${demoStage(ctx)==='failure'?'Candidate 01 has an open sample finding. Candidate 02 must preserve the expected result and return for review.':'Candidate 02 retains the fixed consent expectation. The next step shows the sample reviewer decision.'}</p></div>${flag('Sample review · pending','amber')}</header></section>`;
    return h`<section class="b18-panel" data-tour="ai-review"><header class="b18-panel__head"><div><span class="b18-kicker">SAMPLE INDEPENDENT REVIEW</span><h3>Candidate 02 · ready for the Test walkthrough</h3><p>The sample reviewer checks the corrected files, protected cases and prior finding together.</p></div>${flag('Sample review · accepted','green')}</header><div class="b18-review-body"><ul class="b18-review-list"><li>${icon('check',16)}<span>Consent finding addressed; missing permission remains a held outcome</span></li><li>${icon('check',16)}<span>Only planned changes included; human edits and supplied scores preserved</span></li><li>${icon('check',16)}<span>Candidate 02 and sample check summary handed to the independent Test stage</span></li></ul><p class="b18-muted">Presentation only. No reviewer signature, code approval or deployment is recorded.</p></div></section>`;
  }
  function demoHandoff(ctx) {
    return h`<section class="b18-demo-handoff" data-tour="build-test-handoff"><div><span class="b18-kicker">NEXT · INDEPENDENT TESTING</span><h3>Take the reviewed candidate into Test</h3><p>Continue with the selected application, approved case expectations and sample candidate story.</p></div><a class="c-btn c-btn--primary" href="${pageHref(ctx,'test','running',{at:'test.running',preview:'1',freeze:'1',demo:'1',tourId:'T53',demoStage:null})}">Continue to Test ${icon('arrow-right',16)}</a></section>`;
  }
  function state(ctx) {
    if (ctx.sim === 'loading') return h`<div class="b18-stack">${ui().skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'error') return ui().errorState({ title: 'The candidate could not be shown', body: 'Your saved records are unchanged. Retry to open the current candidate.', retryAction: 'build-candidate-retry-view' });
    if (ctx.sim === 'empty') return ui().emptyState({ illustration: 'documents', boxed: true, title: 'No candidate selected', body: 'Review the approved Plan and prepare a local candidate to record its source files and proposed changes.', actions: [{ label: 'Open candidate workspace', href: pageHref(ctx, 'build', 'build'), variant: 'primary' }] });
    return null;
  }
  function header(ctx, c) {
    var list = files(c), count = c && c.manifest && c.manifest.length || 0;
    return h`<header class="b18-head"><div class="b18-head__copy"><span class="b18-eyebrow">${icon('git-branch', 15)} BUILD / CANDIDATE WORKSPACE</span><h2>${ref() ? 'Explore a Build candidate' : c ? 'Build candidate v' + c.id : 'Prepare the Build candidate'}</h2><p>${ref() ? 'Follow a sample candidate through checks, correction, independent review and the handoff to Test.' : 'Record the exact source baseline, propose permitted changes and review this candidate before execution.'}</p>${!ref()?h`<span class="b18-storage" data-storage="${ctx.store.backend}">${icon('database',13)}Storage · ${storageScope(ctx)}</span>`:''}</div><div class="b18-head__actions">${flag(ref() ? 'Reference preview' : c ? 'Plan v' + c.planVersion : 'Plan input required', 'blue')}${!ref() ? button(c ? 'Refresh Plan inputs' : 'Prepare candidate', 'build-candidate-prepare', { variant: c ? 'secondary' : 'primary', icon: 'layers', disabled: !isEditor(ctx) || model().inputReasons(ctx.sys).length > 0, disabledReason: model().inputReasons(ctx.sys)[0] || 'A known current editor is required.' }) : ''}${button('Candidate history', 'build-candidate-history', { icon: 'history' })}${button('Export candidate', 'build-candidate-download', {icon:'download',disabled:ref()||!c,disabledReason:ref()?'Reference examples are not saved candidates.':!c?'Prepare a candidate before exporting.':''})}</div><dl class="b18-stats"><div><dt>Plan tasks</dt><dd>${tasks(c).length}</dd></div><div><dt>Permitted files</dt><dd>${list.length}</dd></div><div><dt>Source snapshots</dt><dd>${sourcesCount(c)}<span> / ${list.length}</span></dd></div><div><dt>Proposed changes</dt><dd>${count}</dd></div><div><dt>Execution</dt><dd class="b18-stats__word">Not run</dd></div></dl></header>`;
  }
  function emptyCandidate(ctx) {
    var reasons = model().inputReasons(ctx.sys);
    return h`<section class="b18-empty"><span class="b18-empty__icon">${icon('layers', 30)}</span><div><h3>${reasons.length ? 'Review the current Plan first' : 'Start with the approved task boundaries'}</h3><p>${reasons[0] || 'Preparing a candidate preserves the current Plan task contracts. It creates a local record, without changing repository files or starting coding.'}</p><div class="b18-actions">${reasons.length ? h`<a class="c-btn c-btn--primary" href="${pageHref(ctx, 'plan', 'plan')}">Review Plan ${icon('arrow-right')}</a>` : button('Prepare candidate', 'build-candidate-prepare', { variant: 'primary' })}</div></div></section>`;
  }
  function executionNote(ctx) {
    return h`<section class="b18-execution-note" data-tour="safety-facts"><span>${icon('shield-check', 21)}</span><div><strong>Candidate review and execution are separate</strong><p>File snapshots and proposed patches stay local. No repository writes, external calls, CI scans, database changes or deployment are executed by this workspace.</p></div>${flag('Execution unrun', 'amber')}</section>`;
  }
  function taskRows(ctx, c) {
    return h`<section class="b18-panel" data-tour="task-timeline" aria-label="Plan-bound Build tasks"><header class="b18-panel__head"><div><span class="b18-kicker">APPROVED WORK BOUNDARY</span><h3>Tasks from Plan ${ref() ? '· reference' : 'v' + c.planVersion}</h3><p>Owners, dependencies and permitted files stay linked to their task contracts.</p></div>${flag(tasks(c).length + ' tasks')}</header><ol class="b18-tasklist">${tasks(c).map(function (t, index) { var taskFiles = (t.contract && t.contract.files) || [], changed = (c.manifest || []).filter(function (m) { return (m.taskIds || [m.taskId]).indexOf(t.id) >= 0; }).length; return h`<li><span class="b18-tasklist__number">${String(index + 1).padStart(2, '0')}</span><div class="b18-tasklist__body"><div class="b18-tasklist__title"><code>${t.id}</code><h4>${t.title}</h4></div><p>${t.description || t.detail || 'Review the recorded task contract before proposing changes.'}</p><div class="b18-tasklist__meta"><span>${icon('user', 13)}${owner(t.owner)}</span><span>${icon('git-branch', 13)}${(t.deps || []).join(', ') || 'No dependency'}</span><span>${taskFiles.length} permitted ${taskFiles.length === 1 ? 'file' : 'files'}</span><span>${ref()?'Sample · prepared':changed ? changed + ' proposed' : 'No patch recorded'}</span></div></div>${button('View contract', 'build-candidate-task-view', { data: { id: t.id }, icon: 'arrow-right' })}</li>`; })}</ol></section>`;
  }
  function nextSteps(ctx, c) {
    var steps = [{ label: 'Record source snapshots', body: 'Capture each approved file, or explicitly record that a new file does not exist.', done: files(c).length > 0 && sourcesCount(c) === files(c).length }, { label: 'Propose exact changes', body: 'Add, modify or delete only permitted files against the recorded baseline hash.', done: (c.manifest || []).length > 0 }, { label: 'Review this candidate', body: 'The configured reviewer checks this exact version independently of its authors.', done: !ref() && model().currentReview(ctx.sys) }];
    return h`<aside class="b18-next"><span class="b18-kicker">FROM PLAN TO REVIEW</span><h3>One traceable candidate</h3><ol>${steps.map(function (step, i) { return h`<li><span class="b18-next__step${step.done ? ' is-done' : ''}">${step.done ? icon('check', 14) : i + 1}</span><div><strong>${step.label}</strong><p>${step.body}</p></div></li>`; })}</ol><a class="c-btn c-btn--primary" href="${pageHref(ctx, 'build', 'changes')}">Review file changes ${icon('arrow-right')}</a><p class="b18-next__foot">${ref()?'Explore the sample checks and correction in What changed.':'Development checks remain unrun until an isolated execution adapter is connected.'}</p></aside>`;
  }
  function readinessPanel(ctx) {
    if(ref())return '';
    var reasons=model().executionReasons(ctx.sys),preview=ctx.sys.gates.preview.status!=='approved';
    return h`<section class="b18-readiness"><div><span class="b18-kicker">BUILD READINESS</span><h3>Build readiness</h3><p>Local source and patch review can proceed from the approved Plan. Execution waits for the required preview, access and an isolated runner.</p>${reasons.length?h`<p class="b18-muted">${reasons[0]}</p>`:''}</div><div class="b18-actions">${preview?h`<a class="c-btn c-btn--secondary c-btn--sm" href="${pageHref(ctx,'design','preview')}">Review required preview ${icon('arrow-right',14)}</a>`:''}<a class="c-btn c-btn--secondary c-btn--sm" href="${pageHref(ctx,'design','architecture',{support:'access'})}">Review access notes ${icon('arrow-right',14)}</a></div></section>`;
  }
  function renderWorkspace(ctx) { var simulation = state(ctx); if (simulation) return simulation; var c = candidate(ctx); return h`<div class="b18-workspace">${header(ctx, c)}${ref()?demoJourney(ctx):''}${executionNote(ctx)}${readinessPanel(ctx)}${c ? h`<div class="b18-overview-layout">${taskRows(ctx, c)}${nextSteps(ctx, c)}</div>` : emptyCandidate(ctx)}</div>`; }
  function manifest(ctx, c) {
    var list = c.manifest || [];
    return h`<section class="b18-panel" data-tour="change-cards"><header class="b18-panel__head"><div><span class="b18-kicker">EXACT CANDIDATE / ${ref() ? 'REFERENCE' : 'v' + c.id}</span><h3>Change manifest</h3><p>Each proposed file change retains its task, requirement and case links.</p></div>${flag(list.length + ' proposed')}</header>${list.length ? h`<div class="b18-table-wrap"><table class="b18-table b18-manifest-table"><thead><tr><th>File</th><th>Change</th><th>Task</th><th>Requirement / cases</th></tr></thead><tbody>${list.map(function (m) { return h`<tr><th scope="row"><button class="b18-textbutton" type="button" data-action="build-candidate-file-select" data-path="${m.path}">${m.path}</button></th><td data-label="Change">${flag(m.operation || 'modify', m.operation === 'delete' ? 'amber' : 'blue')}</td><td data-label="Task"><code>${(m.taskIds || [m.taskId]).join(', ')}</code></td><td data-label="Requirement / cases"><span>${(m.requirements || []).join(', ')}</span><small>${(m.caseIds || []).join(', ') || 'No case link recorded'}</small></td></tr>`; })}</tbody></table></div>` : h`<div class="b18-inline-empty">${icon('file-code', 23)}<div><strong>No file changes proposed yet</strong><p>Choose an approved file below, record its source snapshot, then propose the exact change.</p></div></div>`}</section>`;
  }
  /* ---- code view: a read-only diff and a read-only file view, with line numbers and syntax colour ---- */
  var OPS = { add: ['Added', 'green'], modify: ['Modified', 'blue'], delete: ['Deleted', 'red'] };
  function lines(text) { return text === '' || text === null || text === undefined ? [] : String(text).replace(/\r\n?/g, '\n').replace(/\n$/, '').split('\n'); }
  function hl(text, lang) { var w = A.widgets && A.widgets.diff; return w && w.highlight ? U.raw(w.highlight(text, lang || 'python')) : text; }
  /* Rows of a file change: [{ op:'ctx'|'add'|'del', o:oldNo, n:newNo, text }]. Added and deleted files are whole-file additions or deletions. */
  function diffRows(f) {
    var base = f.baseline || {}, prop = f.proposal || {}, out = [], o = 1, n = 1;
    if (prop.operation === 'delete') return lines(base.content).map(function (x) { return { op: 'del', o: o++, n: '', text: x }; });
    if (base.absent || prop.operation === 'add') return lines(prop.content).map(function (x) { return { op: 'add', o: '', n: n++, text: x }; });
    var d = A.widgets && A.widgets.diff;
    if (!d || !d.ops) return lines(prop.content).map(function (x) { return { op: 'ctx', o: o++, n: n++, text: x }; });
    var a = d.splitLines(base.content), b = d.splitLines(prop.content), ops = d.ops(base.content, prop.content);
    if (!ops) { a.forEach(function (x) { out.push({ op: 'del', o: o++, n: '', text: x }); }); b.forEach(function (x) { out.push({ op: 'add', o: '', n: n++, text: x }); }); return out; }
    ops.forEach(function (op) { out.push({ op: op.t, o: op.a >= 0 ? op.a + 1 : '', n: op.b >= 0 ? op.b + 1 : '', text: op.text }); });
    if (out.length && out[out.length - 1].op === 'ctx' && out[out.length - 1].text === '') out.pop();
    return out;
  }
  function rowStats(rows) { return rows.reduce(function (s, r) { if (r.op === 'add') s.add++; else if (r.op === 'del') s.del++; return s; }, { add: 0, del: 0 }); }
  function codeLayout(ctx) { return ctx.params.layout === 'split' ? 'split' : 'unified'; }
  function codeMode(ctx) { return ctx.params.code === 'file' ? 'file' : 'diff'; }
  function unifiedTable(rows, lang) {
    return h`<table class="b18-diff" aria-label="Unified diff"><colgroup><col class="b18-diff__num"><col class="b18-diff__num"><col class="b18-diff__sign"><col></colgroup><tbody>${rows.map(function (r) { return h`<tr data-op="${r.op}"><td class="b18-diff__no" aria-hidden="true">${r.o}</td><td class="b18-diff__no" aria-hidden="true">${r.n}</td><td class="b18-diff__sg"><span class="sr-only">${r.op === 'add' ? 'Added' : r.op === 'del' ? 'Deleted' : 'Unchanged'}</span><span aria-hidden="true">${r.op === 'add' ? '+' : r.op === 'del' ? '−' : ''}</span></td><td class="b18-diff__code"><pre>${hl(r.text, lang)}</pre></td></tr>`; })}</tbody></table>`;
  }
  function splitTable(rows, lang) {
    var pairs = [], i = 0;
    while (i < rows.length) {
      if (rows[i].op === 'ctx') { pairs.push([rows[i], rows[i]]); i++; continue; }
      var dels = [], adds = [];
      while (i < rows.length && rows[i].op === 'del') dels.push(rows[i++]);
      while (i < rows.length && rows[i].op === 'add') adds.push(rows[i++]);
      for (var k = 0; k < Math.max(dels.length, adds.length); k++) pairs.push([dels[k] || null, adds[k] || null]);
    }
    var side = function (r, kind) { return r ? h`<td class="b18-diff__no" aria-hidden="true">${kind === 'l' ? r.o : r.n}</td><td class="b18-diff__code" data-op="${r.op}"><pre>${hl(r.text, lang)}</pre></td>` : h`<td class="b18-diff__no"></td><td class="b18-diff__code" data-op="empty"></td>`; };
    return h`<table class="b18-diff b18-diff--split" aria-label="Split diff"><tbody>${pairs.map(function (p) { return h`<tr>${side(p[0], 'l')}${side(p[1], 'r')}</tr>`; })}</tbody></table>`;
  }
  function fileTable(f, lang) {
    var prop = f.proposal || {}, text = prop.operation === 'delete' ? (f.baseline && f.baseline.content) : (prop.content !== undefined && prop.operation ? prop.content : f.baseline && f.baseline.content), rows = lines(text);
    return h`<table class="b18-diff b18-diff--file" aria-label="${prop.operation === 'delete' ? 'File to be deleted' : 'Proposed file'}"><colgroup><col class="b18-diff__num"><col></colgroup><tbody>${rows.map(function (x, i) { return h`<tr data-op="ctx"><td class="b18-diff__no" aria-hidden="true">${i + 1}</td><td class="b18-diff__code"><pre>${hl(x, lang)}</pre></td></tr>`; })}</tbody></table>`;
  }
  /* What the sample checks said about each reference file, shown beside the code it concerns. */
  function sampleCheck(ctx, f) {
    if (!ref()) return '';
    var stage = demoStage(ctx), failed = stage === 'failure';
    var map = { 'src/consent/consent_check.py': ['Consent suppression', failed ? 'Sample result · failed in Candidate 01' : 'Sample result · passed in Candidate 02', failed ? 'amber' : 'green'], 'src/contact/send_gate.py': ['Consent suppression', failed ? 'Sample result · failed in Candidate 01' : 'Sample result · passed in Candidate 02', failed ? 'amber' : 'green'], 'src/capture/dedupe.py': ['Duplicate handling', 'Sample result · passed', 'green'], 'src/handoff/priority.py': ['Supplied score', 'Sample result · passed · score unchanged', 'green'] };
    var m = map[f.path]; return m ? h`<span class="b18-codefoot__check">${icon(m[2] === 'green' ? 'check' : 'alert-circle', 13)}${m[0]}: ${m[1]}</span>` : '';
  }
  /* ---- read-only code editor (widgets/code-editor.js): the same files, as a full editor view with a sample review rail ---- */
  var FILE_NOTES = {
    'src/consent/consent_check.py': 'Missing or withdrawn permission now returns a held outcome instead of allowing contact.',
    'src/contact/send_gate.py': 'The send step records a decision and stops when the outcome is held, so no message goes out.',
    'src/audit/decision_log.py': 'New file: every send and every hold names its rule and version.',
    'src/contact/legacy_send.py': 'Proposed for deletion: the send gate replaces it.',
    'src/capture/dedupe.py': 'A repeated sign-up adds a source to the existing lead instead of creating a second one.',
    'src/handoff/priority.py': 'Reads the supplied priority score and compares it with the approved threshold. It never recomputes or retrains the score.'
  };
  function editorFiles(c) {
    return files(c).map(function (f) {
      var prop = f.proposal || {}, op = prop.operation || (f.baseline && f.baseline.absent ? 'add' : 'modify'), base = f.baseline && !f.baseline.absent ? f.baseline.content : '';
      return { path: f.path, lang: f.lang || 'python', status: op === 'add' ? 'A' : op === 'delete' ? 'D' : 'M', old: base, current: op === 'delete' ? base : (prop.content !== undefined && prop.operation ? prop.content : base) };
    });
  }
  function editorRail(ctx, c) {
    return function (path) {
      var f = (c.files || {})[path] || {}, affected = (c.manifest || []).filter(function (m) { return m.path === path; })[0] || {}, rs = rowStats(diffRows(f));
      var chk = sampleCheck(ctx, f);
      var stage = demoStage(ctx), failed = stage === 'failure';
      var checkMap = { 'src/consent/consent_check.py': 'Consent suppression', 'src/contact/send_gate.py': 'Consent suppression', 'src/capture/dedupe.py': 'Duplicate handling', 'src/handoff/priority.py': 'Supplied score' };
      var label = checkMap[path];
      var checkBox = !ref() ? h`<div class="d-ced__refcheck" data-tone="idle">${icon('clock', 16)}<div><strong>Checks are unrun</strong>Execution is not connected. No result exists for this file.</div></div>`
        : label ? h`<div class="d-ced__refcheck" data-tone="${failed && /consent/i.test(label) ? 'warn' : 'ok'}">${icon(failed && /consent/i.test(label) ? 'alert-circle' : 'check', 16)}<div><strong>${label}</strong>${path === 'src/handoff/priority.py' ? 'Sample result · passed · score unchanged' : /consent/i.test(label) ? (failed ? 'Sample result · failed in Candidate 01' : 'Sample result · passed in Candidate 02') : 'Sample result · passed'}</div></div>`
        : h`<div class="d-ced__refcheck" data-tone="idle">${icon('info', 16)}<div><strong>No sample check for this file</strong>It is covered by the task checks, which are unrun.</div></div>`;
      return h`<div class="d-ced__refrail"><section><h3>Sample check</h3>${checkBox}</section>
        <section><h3>What this file changes</h3><p>${ref() ? (FILE_NOTES[path] || 'Illustrative bounded change.') : 'Proposed by a reviewer for the permitted file. Review the lines beside the recorded source.'}</p><p class="b18-muted">${rs.add ? '+' + rs.add : '+0'} added · ${rs.del ? '−' + rs.del : '−0'} deleted lines</p></section>
        <section><h3>Linked to</h3><div class="d-ced__reflinks">${(f.taskIds || []).map(function (id) { return flag('Task ' + id, 'blue'); })}${(affected.requirements || []).map(function (r) { return flag(r); })}</div></section>
        <p class="d-ced__refnote">${ref() ? 'Illustrative review. No AIAE analysis runs in this read-only view, and nothing is saved or applied.' : 'Read-only. Candidate files change only through the guarded source and patch steps.'}</p></div>`;
    };
  }
  function openEditor(ctx, path) {
    var c = candidate(ctx), W = A.widgets && A.widgets.codeEditor;
    if (!W || !c) return;
    W.open(ctx, { readOnly: true, files: editorFiles(c), path: path, crumb: 'What changed', railHtml: editorRail(ctx, c) });
  }
  function codeView(ctx, c, f) {
    var prop = f.proposal || {}, op = prop.operation || (f.baseline && f.baseline.absent ? 'add' : 'modify'), lang = f.lang || 'python', mode = codeMode(ctx), layout = codeLayout(ctx);
    var rows = diffRows(f), st = rowStats(rows), tags = OPS[op] || OPS.modify;
    var affected = (c.manifest || []).filter(function (m) { return m.path === f.path; })[0] || {};
    var seg = function (key, value, label, on) { return h`<button type="button" class="b18-seg${on ? ' is-on' : ''}" data-action="build-candidate-view-mode" data-key="${key}" data-value="${value}" aria-pressed="${String(on)}">${label}</button>`; };
    var body = !f.proposal && !f.baseline ? h`<div class="b18-inline-empty"><p>No source is recorded for this file yet.</p></div>` : mode === 'file' ? fileTable(f, lang) : layout === 'split' ? splitTable(rows, lang) : unifiedTable(rows, lang);
    return h`<div class="b18-code" data-tour="diff" data-code-mode="${mode}"><div class="b18-code__bar"><div class="b18-code__path"><span class="b18-status" data-tone="${tags[1]}">${tags[0]}</span><code>${f.path}</code>${mode === 'diff' ? h`<span class="b18-code__stat"><b class="is-add">+${st.add}</b><b class="is-del">−${st.del}</b></span>` : h`<span class="b18-muted">${op === 'delete' ? 'Current file, proposed for deletion' : 'Proposed file'} · ${lines(op === 'delete' ? f.baseline.content : prop.content || (f.baseline && f.baseline.content)).length} lines</span>`}</div>
      <div class="b18-code__tools">${button('Open in code editor', 'build-candidate-editor-open', { data: { path: f.path }, icon: 'code' })}<span class="b18-segs" role="group" aria-label="Code view">${seg('code', 'diff', 'Changes', mode === 'diff')}${seg('code', 'file', 'Full file', mode === 'file')}</span>${mode === 'diff' ? h`<span class="b18-segs" role="group" aria-label="Diff layout">${seg('layout', 'unified', 'Unified', layout === 'unified')}${seg('layout', 'split', 'Split', layout === 'split')}</span>` : ''}</div></div>
      <div class="b18-code__scroll" tabindex="0" role="region" aria-label="${mode === 'file' ? 'Proposed file' : 'Code changes'} for ${f.path}">${body}</div>
      <div class="b18-codefoot"><span>${icon('link', 13)}Task ${(f.taskIds || []).join(', ')}${(affected.requirements || []).length ? ' · ' + affected.requirements.join(', ') : ''}</span>${sampleCheck(ctx, f)}<span class="b18-muted">${ref() ? 'Illustrative code · read only · not applied to any repository' : f.baseline && f.baseline.hash ? 'Baseline ' + String(f.baseline.hash).slice(0, 14) + '…' : 'No baseline recorded'}</span></div></div>`;
  }
  function fileInspector(ctx, c) {
    var list = files(c), f = selected(ctx, c), editable = canEdit(ctx, c);
    var tot = list.reduce(function (s, x) { var r = rowStats(diffRows(x)); s.add += r.add; s.del += r.del; return s; }, { add: 0, del: 0 });
    var item = function (file) {
      var op = (file.proposal && file.proposal.operation) || '', rs = rowStats(diffRows(file)), tags = OPS[op];
      return h`<button type="button" class="b18-file${f && f.path === file.path ? ' is-active' : ''}" data-action="build-candidate-file-select" data-path="${file.path}" aria-pressed="${String(!!f && f.path === file.path)}">${icon('file-code', 16)}<span><strong>${file.path}</strong><small>${tags ? tags[0] : file.baseline ? 'Source recorded' : 'Source needed'}${file.proposal ? ' · +' + rs.add + ' −' + rs.del : ''}</small></span></button>`;
    };
    return h`<section class="b18-panel b18-inspector" data-tour="code-editor" aria-label="Candidate code changes"><header class="b18-panel__head"><div><span class="b18-kicker">CODE / CHANGES</span><h3>Code changes</h3><p>${U.plural(list.length, 'file')} changed · <b class="b18-add">+${tot.add}</b> <b class="b18-del">−${tot.del}</b>. Read the proposed lines beside the code they replace, or open the full file.</p></div>${flag(ref() ? 'Read-only example' : 'Local snapshots')}</header><div class="b18-inspector__layout"><nav class="b18-files" aria-label="Changed files">${list.map(item)}</nav><div class="b18-inspector__content">${f ? h`<div class="b18-inspector__toolbar"><div><strong>${f.path}</strong><small>${(f.taskIds || []).join(', ')}</small></div><div class="b18-actions">${button(f.baseline ? 'Update source snapshot' : 'Record source snapshot', 'build-candidate-source', { data: { path: f.path }, icon: 'file', disabled: !editable, disabledReason: ref() ? 'Read-only reference preview.' : model().inputReasons(ctx.sys)[0] })}${button('Propose patch', 'build-candidate-patch', { data: { path: f.path }, variant: 'primary', icon: 'edit', disabled: !editable || !f.baseline, disabledReason: ref() ? 'Read-only reference preview.' : !f.baseline ? 'Record the exact source snapshot first.' : model().inputReasons(ctx.sys)[0] })}</div></div>${codeView(ctx, c, f)}` : h`<div class="b18-inline-empty"><p>No permitted files are present in this Plan version. Return to Plan to record file boundaries.</p></div>`}</div></div></section>`;
  }
  function protection(ctx) { if(ref())return demoCorrection(ctx); return h`<section class="b18-protection" data-tour="ai-finding"><span>${icon('lock', 22)}</span><div><h3>Human changes stay protected</h3><p>A proposed patch must match its captured baseline hash. If source bytes or approved inputs change, refresh and review the proposal again. A later candidate preserves the earlier version; it never silently overwrites a human edit.</p></div></section>`; }
  function candidateReview(ctx, c) {
    if(ref())return demoReview(ctx);
    var reasons = holds(ctx), reviewed = !ref() && model().currentReview(ctx.sys), mine = isEditor(ctx) && currentUser(ctx) === reviewer(ctx), author = (c.manifest || []).some(function (m) { var f = c.files[m.path]; return f && f.proposal && f.proposal.by === currentUser(ctx); });
    return h`<section class="b18-panel" data-tour="ai-review"><header class="b18-panel__head"><div><span class="b18-kicker">INDEPENDENT CANDIDATE REVIEW</span><h3>${reviewed ? 'This candidate has been reviewed' : 'Review the exact proposed change'}</h3><p>Configured reviewer: <strong>${who(reviewer(ctx))}</strong>. Candidate review does not approve a runtime build or deployment.</p></div>${flag(ref() ? 'Reference review' : reviewed ? 'Review recorded' : 'Review required', reviewed ? 'green' : 'blue')}</header><div class="b18-review-body"><ul class="b18-review-list"><li>${icon('link', 16)}<span>Bound to Plan ${ref() ? 'reference' : 'v' + c.planVersion}, task file boundaries and approved case links</span></li><li>${icon('file-code', 16)}<span>${sourcesCount(c)} of ${files(c).length} source snapshots recorded; ${(c.manifest || []).length} changes proposed</span></li><li>${icon('shield-check', 16)}<span>Review must be recorded by the configured reviewer, separately from proposal authors</span></li></ul>${reasons.length ? h`<div class="b18-review-hold"><strong>${reasons.length} review ${reasons.length === 1 ? 'item remains' : 'items remain'}</strong><p>${reasons[0]}</p></div>` : ''}<div class="b18-actions">${button(reviewed ? 'Candidate reviewed' : 'Record candidate review', 'build-candidate-review', { variant: 'primary', icon: 'check', disabled: ref() || reviewed || reasons.length > 0 || !mine || author, disabledReason: ref() ? 'Read-only reference preview.' : reviewed ? 'This exact candidate review is already recorded.' : reasons[0] || (!mine ? 'Only the configured reviewer may record this decision.' : author ? 'Proposal authors cannot independently review their own change.' : '') })}<span class="b18-muted">Execution checks below remain separate.</span></div></div></section>`;
  }
  function executionChecks(ctx, c) {
    if(ref())return demoChecks(ctx);
    var checks = c.checks || [];
    return h`<section class="b18-panel" data-tour="ai-checks"><header class="b18-panel__head"><div><span class="b18-kicker">PLANNED DEVELOPMENT CHECKS</span><h3>Checks have not been executed</h3><p>These checks come from task contracts. No scan, test or build result is manufactured by the preview.</p></div>${flag('All unrun', 'amber')}</header><div class="b18-check-list">${checks.map(function (check) { return h`<div><span class="b18-check-icon">${icon('circle', 17)}</span><div><strong>${check.taskId}</strong><p>${check.description}</p></div>${flag('Unrun')}</div>`; })}</div><footer class="b18-panel__foot"><span>${icon('info', 16)}An isolated execution adapter must provide results for this exact candidate.</span>${button('Run development checks', 'build-candidate-execute', { icon: 'play', disabled: true, disabledReason: 'No isolated execution adapter is connected. The checks remain unrun.' })}</footer></section>`;
  }
  function renderChanges(ctx) { var simulation = state(ctx); if (simulation) return simulation; var c = candidate(ctx); return h`<div class="b18-workspace">${header(ctx, c)}${ref()?demoJourney(ctx):''}${c ? h`${manifest(ctx, c)}${fileInspector(ctx, c)}${protection(ctx)}${executionChecks(ctx, c)}${candidateReview(ctx, c)}${ref()?demoHandoff(ctx):''}` : emptyCandidate(ctx)}</div>`; }
  function renderPipeline(ctx) {
    var simulation = state(ctx); if (simulation) return simulation; var c = candidate(ctx);
    return h`<div class="b18-workspace">${header(ctx, c)}${ref()?demoJourney(ctx):''}${c ? h`<section class="b18-panel" data-tour="task-pipeline"><header class="b18-panel__head"><div><span class="b18-kicker">TASK DEPENDENCIES / EXECUTION READINESS</span><h3>Every task keeps its Plan boundary</h3><p>Dependency ordering is recorded; no branch, merge or CI image is created here.</p></div>${flag('Execution unrun', 'amber')}</header><div class="b18-table-wrap"><table class="b18-table"><thead><tr><th>Task</th><th>Depends on</th><th>Owner</th><th>Patch</th><th>Checks</th></tr></thead><tbody>${tasks(c).map(function (task) { var proposed = (c.manifest || []).filter(function (m) { return (m.taskIds || [m.taskId]).indexOf(task.id) >= 0; }).length; return h`<tr><th scope="row"><code>${task.id}</code><span>${task.title}</span></th><td>${(task.deps || []).join(', ') || 'None'}</td><td>${owner(task.owner)}</td><td>${flag(proposed ? proposed + ' proposed' : 'Needed', proposed ? 'blue' : 'muted')}</td><td>${flag('Unrun')}</td></tr>`; })}</tbody></table></div></section>${protection(ctx)}${executionChecks(ctx, c)}` : emptyCandidate(ctx)}</div>`;
  }
  function environment(ctx) {
    var simulation = state(ctx); if (simulation) return simulation; var c = candidate(ctx), reasons = model().executionReasons(ctx.sys);
    return h`<div class="b18-workspace">${header(ctx, c)}<section class="b18-panel" data-tour="build-sandbox"><header class="b18-panel__head"><div><span class="b18-kicker">ISOLATED EXECUTION</span><h3>${ref()?'A separate environment for the sample application':'Development environment readiness'}</h3><p>Review the runtime and database contract before any generated code is started.</p></div>${flag(ref()?'Illustrative environment':'Not connected',ref()?'blue':'amber')}</header><div class="b18-environment"><div class="b18-environment__diagram" aria-label="Planned isolated execution flow"><span>${icon('file-code', 25)}<strong>Reviewed candidate</strong><small>Exact files and hashes</small></span>${icon('arrow-right', 22)}<span>${icon('layers', 25)}<strong>Isolated runtime</strong><small>Approved application boundary</small></span>${icon('arrow-right', 22)}<span>${icon('clipboard-check', 25)}<strong>Actual results</strong><small>Passed, failed or unrun</small></span></div><div class="b18-runtime-grid"><article data-tour="provisioning"><h4>${ref()?'Application workspace':'Execution adapter'}</h4><p>${ref()?'The sample candidate has its own application workspace, separate from AIAE platform records.':'No runtime or tool runner is connected. Candidate files remain local records.'}</p>${flag(ref()?'Sample boundary':'Unavailable')}</article><article data-tour="guardrails"><h4>Approved access</h4><p>MetLife confirms the identity, scope and permission references. Local review does not grant access.</p><a href="${pageHref(ctx, 'design', 'architecture', { support: 'access' })}">Review access notes ${icon('arrow-right', 13)}</a></article><article data-tour="platform-guardrails"><h4>Database verification</h4><p>Migrations, fresh/upgrade equivalence, constraints and recovery require actual execution. No database is created here.</p><a href="${pageHref(ctx, 'data', 'model')}">Review Data contracts ${icon('arrow-right', 13)}</a></article></div>${!ref() && reasons.length ? h`<div class="b18-review-hold"><strong>Execution remains on hold</strong><ul>${reasons.map(function (reason) { return h`<li>${reason}</li>`; })}</ul></div>` : ''}</div><footer class="b18-panel__foot"><span>${icon('shield-check', 16)}No production access or environment action is performed.</span>${button('Start isolated execution', 'build-candidate-execute', { variant: 'primary', disabled: true, disabledReason: 'No isolated execution adapter is connected.' })}</footer></section></div>`;
  }
  function sampleData(ctx) {
    var simulation = state(ctx); if (simulation) return simulation; var c = candidate(ctx), linked = [];
    tasks(c).forEach(function (task) { ((task.contract && task.contract.testIds) || []).forEach(function (id) { if (!linked.some(function (row) { return row.id === id && row.task === task.id; })) linked.push({ id: id, task: task.id, reqs: task.reqs || [] }); }); });
    return h`<div class="b18-workspace">${header(ctx, c)}<section class="b18-panel" data-tour="sample-data-generator"><header class="b18-panel__head"><div><span class="b18-kicker">PROTECTED CASE INPUTS</span><h3>${ref()?'Sample inputs for the Test walkthrough':'Plan the sample data before execution'}</h3><p>Task case links identify the data that must be supplied. No sample rows have been generated or validated here.</p></div>${flag(ref()?'Sample fixtures':'Data checks unrun',ref()?'blue':'amber')}</header><div class="b18-data-summary"><span>${icon('clipboard-check', 28)}</span><div><strong>${linked.length} task-to-case links</strong><p>Preserve approved inputs and expected results. Missing consent, unknown values and relationship failures remain explicit checks.</p></div><a class="c-btn c-btn--secondary c-btn--sm" href="${pageHref(ctx, 'requirements', 'cases')}">Review test cases ${icon('arrow-right', 14)}</a></div>${ref()?h`<div class="b18-demo-fixtures">${[['Missing consent','Permission absent','Hold contact'],['Repeated sign-up','Same event twice','One lead only'],['Supplied score','Existing priority value','Retain unchanged']].map(function(row){return h`<article><strong>${row[0]}</strong><span>${row[1]}</span><p>Expected · ${row[2]}</p></article>`;})}</div>`:''}${linked.length ? h`<div class="b18-table-wrap"><table class="b18-table"><thead><tr><th>Case reference</th><th>Task</th><th>Requirements</th><th>Data preparation</th></tr></thead><tbody>${linked.map(function (row) { return h`<tr><th scope="row"><code>${row.id}</code></th><td>${row.task}</td><td>${row.reqs.join(', ')}</td><td>${flag('Not run')}</td></tr>`; })}</tbody></table></div>` : h`<div class="b18-inline-empty"><p>Current approved case links are needed before data preparation can be reviewed.</p></div>`}<footer class="b18-panel__foot"><span>${icon('lock', 16)}Sample-data work cannot change approved expected results.</span>${button('Prepare sample data', 'build-candidate-execute', { disabled: true, disabledReason: 'No isolated data execution adapter is connected.' })}</footer></section>${ref()?demoHandoff(ctx):''}</div>`;
  }

  function saveAsync(ctx, operation, success) {
    return Promise.resolve(operation()).then(function (result) { if (!result || !result.ok) { toast(result); return false; } ctx.store.persist(); ctx.rerender(); toast(result, success); return true; }).catch(function () { ui().toast({ tone: 'warning', text: 'The candidate could not be saved. Your previous version is preserved.' }); return false; });
  }
  function sourceSheet(ctx, path) {
    var c = model().current(ctx.sys), f = c && c.files[path]; if (!f || !canEdit(ctx, c)) return;
    var options = model().options(ctx.sys), base = f.baseline;
    ui().sheet.open({ title: 'Record source snapshot', description: path + ' · capture exact source bytes or explicitly declare a new file. This does not read or write a repository.', size: 'lg', className: 'b18-sheet', body: h`<div class="b18-form"><label>Source / commit reference<input class="c-input" name="reference" value="${base && base.reference || ''}" placeholder="Approved commit and source file reference"></label><label class="b18-checkbox"><input type="checkbox" name="absent"${U.raw(base && base.absent ? ' checked' : '')}><span>This is an explicitly new file; no source bytes exist.</span></label><label>Recorded source bytes<textarea class="c-textarea b18-code-input" name="content" rows="13" spellcheck="false">${base && !base.absent ? base.content : ''}</textarea></label><p>Updating the baseline preserves earlier candidates and requires a new proposal for this file.</p></div>`, primary: { label: 'Save source snapshot' }, secondary: 'Cancel', onPrimary: function (_, dialog) { var absent = dialog.querySelector('[name="absent"]').checked; return saveAsync(ctx, function () { return model().recordSource(ctx.sys, { path: path, content: dialog.querySelector('[name="content"]').value, absent: absent, reference: dialog.querySelector('[name="reference"]').value.trim() }, options); }, 'Source snapshot recorded in a new candidate version.'); } });
  }
  function patchSheet(ctx, path) {
    var c = model().current(ctx.sys), f = c && c.files[path]; if (!f || !f.baseline || !canEdit(ctx, c)) return;
    var options = model().options(ctx.sys), proposal = f.proposal, operation = proposal ? proposal.operation : f.baseline.absent ? 'add' : 'modify';
    ui().sheet.open({ title: 'Propose a permitted patch', description: path + ' · the proposal must match its captured baseline hash.', size: 'lg', className: 'b18-sheet', body: h`<div class="b18-form"><div class="b18-form-grid"><label>Responsible task<select class="c-select" name="taskId">${(f.taskIds || []).map(function (id) { return h`<option value="${id}">${id}</option>`; })}</select></label><label>Operation<select class="c-select" name="operation">${['add', 'modify', 'delete'].map(function (name) { return h`<option value="${name}"${U.raw(name === operation ? ' selected' : '')}>${name}</option>`; })}</select></label></div><div class="b18-baseline-line"><strong>Captured SHA-256</strong><code>${f.baseline.hash}</code></div><label>Reason for this change<textarea class="c-textarea" name="reason" rows="2" placeholder="Explain how this change fulfils the task contract.">${proposal && proposal.reason || ''}</textarea></label><label>Proposed result<textarea class="c-textarea b18-code-input" name="content" rows="13" spellcheck="false">${proposal ? proposal.content : f.baseline.content || ''}</textarea></label><p>For deletion, leave the proposed result empty. No repository file is overwritten.</p></div>`, primary: { label: 'Save patch proposal' }, secondary: 'Cancel', onPrimary: function (_, dialog) { return saveAsync(ctx, function () { return model().propose(ctx.sys, { path: path, taskId: dialog.querySelector('[name="taskId"]').value, baseHash: f.baseline.hash, operation: dialog.querySelector('[name="operation"]').value, content: dialog.querySelector('[name="content"]').value, reason: dialog.querySelector('[name="reason"]').value.trim() }, options); }, 'Patch proposal preserved in a new candidate version.'); } });
  }
  function taskSheet(ctx, id) {
    var c = candidate(ctx), t = tasks(c).find(function (task) { return task.id === id; }); if (!t) return;
    var contract = t.contract || {}, fields = [['Owner', owner(t.owner)], ['Dependencies', (t.deps || []).join(', ') || 'None'], ['Requirements', (t.reqs || []).join(', ')], ['Permitted files', (contract.files || []).join('\n')], ['File baseline', contract.baseline], ['Interface references', contract.interfaces], ['Expected outputs', contract.outputs], ['Development checks', contract.checks], ['Selected reviews', contract.reviews], ['Case references', (contract.testIds || []).join(', ')]];
    ui().sheet.open({ title: t.id + ' · ' + t.title, description: ref() ? 'Reference task contract · read only' : 'Preserved from the approved Plan snapshot · read only', size: 'lg', className: 'b18-sheet', body: h`<dl class="b18-contract-fields">${fields.map(function (row) { return h`<div><dt>${row[0]}</dt><dd>${row[1] || 'Not recorded'}</dd></div>`; })}</dl>`, secondary: 'Close' });
  }
  function historySheet(ctx) {
    var list = ref() ? [] : model().history(ctx.sys);
    ui().sheet.open({ title: 'Candidate history', description: 'Earlier candidate records remain unchanged when source snapshots or proposals change.', size: 'lg', className: 'b18-sheet', body: list.length ? h`<ol class="b18-history">${list.slice().reverse().map(function (c) { return h`<li><span>${icon('layers', 20)}</span><div><h3>Candidate v${c.id} · Plan v${c.planVersion}</h3><p>${who(c.createdBy)} · ${new Date(c.createdAt).toISOString()}</p><strong>${(c.manifest || []).length} proposed file changes</strong><ul>${(c.manifest || []).map(function (m) { return h`<li><code>${m.path}</code> · ${m.operation} · ${m.taskId}</li>`; })}</ul></div></li>`; })}</ol>` : h`<div class="b18-inline-empty">${icon('history', 24)}<div><strong>${ref() ? 'Reference examples do not create saved history' : 'No candidate history yet'}</strong><p>Prepare the candidate in saved work to preserve its first version.</p></div></div>`, secondary: 'Close' });
  }

  function exportCandidate(ctx) {
    var c=model().current(ctx.sys);if(ref()||!c)return;
    var saved=ctx.sys.build&&ctx.sys.build.contracts,records=saved&&saved.reviews||[];
    var payload={kind:'aiae-build-candidate',schemaVersion:1,exportedAt:new Date().toISOString(),projectId:ctx.sys.id,reference:false,storageScope:storageScope(ctx),candidate:U.clone(c),review:{current:model().currentReview(ctx.sys),records:U.clone(records.filter(function(r){return r.candidateId===c.id;}))},reviewHolds:model().reasons(ctx.sys),executionStatus:'unrun'};
    try {var blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='build-candidate-'+String(ctx.sys.id).replace(/[^a-z0-9_-]/gi,'-')+'-v'+c.id+'.json';link.style.display='none';document.body.appendChild(link);link.click();link.remove();setTimeout(function(){URL.revokeObjectURL(url);},1000);ui().toast({tone:'success',text:'Candidate exported. No execution or approval was added.'});}
    catch(error){ui().toast({tone:'warning',text:'The browser could not export this candidate. Saved records are unchanged.'});}
  }

  A.page('build', {
    stage: 'build', requiresSystem: true, coach: false, layout: 'dashboard',
    views: {
      build: { title: function () { return 'Build candidate'; }, subtitle: function () { return 'Review the Plan-bound tasks and prepare exact local file proposals.'; }, status:function(ctx){return ctx.view==='build'?'current':'available';}, render: renderWorkspace },
      changes: { title: function () { return 'What changed'; }, subtitle: function () { return 'Review the file manifest, source snapshots and independent candidate decision.'; }, status:function(ctx){return ctx.view==='changes'?'current':'available';}, render: renderChanges },
      pipeline: { title: function () { return 'Task pipeline'; }, subtitle: function () { return 'Keep task ordering and planned execution checks separate from completed evidence.'; }, status:function(ctx){return ctx.view==='pipeline'?'current':'available';}, render: renderPipeline },
      'sandbox-build': { title: function () { return 'Dev environment'; }, subtitle: function () { return 'Runtime and database prerequisites for a future isolated execution.'; }, status:function(ctx){return ctx.view==='sandbox-build'?'current':'available';}, render: environment },
      'sample-data': { title: function () { return 'Sample data'; }, subtitle: function () { return 'Review sample data needs against protected case references.'; }, status:function(ctx){return ctx.view==='sample-data'?'current':'available';}, render: sampleData }
    },
    defaultView: function () { return 'build'; },
    actions: {
      'build-candidate-retry-view': function (ctx) { ctx.nav.setView(ctx.view, { sim: null }); },
      'build-candidate-prepare': function (ctx) { var options = model().options(ctx.sys); var result = syncMutation(ctx, 'Prepare Build candidate', function (sys) { return model().prepare(sys, options); }); toast(result, 'The Plan-bound candidate is ready for source review.'); },
      'build-candidate-file-select': function (ctx, el) { ctx.nav.setView('changes', { file: el.dataset.path }); },
      'build-candidate-editor-open': function (ctx, el) { openEditor(ctx, el.dataset.path); },
      'build-candidate-view-mode': function (ctx, el) { var o = {}; o[el.dataset.key === 'layout' ? 'layout' : 'code'] = el.dataset.value; ctx.nav.setView('changes', o); },
      'build-candidate-task-view': function (ctx, el) { taskSheet(ctx, el.dataset.id); },
      'build-candidate-source': function (ctx, el) { sourceSheet(ctx, el.dataset.path); },
      'build-candidate-patch': function (ctx, el) { patchSheet(ctx, el.dataset.path); },
      'build-candidate-history': historySheet,
      'build-candidate-download': exportCandidate,
      'build-candidate-review': function (ctx) { var options = model().options(ctx.sys); return ui().confirm({ title: 'Review candidate v' + options.candidateId, body: 'Record the independent review of these exact proposed changes. Execution checks remain unrun; no code gate, merge or deployment is approved.', confirmLabel: 'Record candidate review' }).then(function (ok) { if (!ok) return; var result = syncMutation(ctx, 'Review exact Build candidate', function (sys) { return model().review(sys, options); }); toast(result, 'Candidate review recorded. Execution checks remain unrun.'); }); },
      'build-candidate-execute': function (ctx) { toast(model().requestExecution(ctx.sys, model().options(ctx.sys))); }
    }
  });
})();
