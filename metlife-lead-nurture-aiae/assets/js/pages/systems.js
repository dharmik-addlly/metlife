/* AIAE Lead Management — pages/systems.js. Owner: package B1.
 * Project portfolio, with optional getting-started guidance and an empty-workspace state.
 * ?firstrun=1 · ?returning=1 · ?sim=loading|empty|error. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html, raw = U.raw;
  var LAYOUT_KEY = 'aiae.v2.systemsLayout';
  var F = { project: '', stage: '', journey: '', owner: '' };
  var layout = (function () { try { return localStorage.getItem(LAYOUT_KEY) || 'grid'; } catch (e) { return 'grid'; } })();

  /* ---------------------------------------------------------------- journey content */
  var ART = {
    upload: '<rect x="14" y="10" width="30" height="38" rx="4" class="a-paper"/><rect x="20" y="18" width="18" height="3" rx="1.5" class="a-line"/><rect x="20" y="25" width="14" height="3" rx="1.5" class="a-line"/><rect x="20" y="32" width="16" height="3" rx="1.5" class="a-line"/><rect x="34" y="20" width="30" height="34" rx="4" class="a-paper2"/><path d="M49 46V31m-6 6 6-6 6 6" class="a-up"/>',
    confirm: '<rect x="10" y="12" width="40" height="40" rx="5" class="a-paper"/><path d="m18 24 4 4 7-8" class="a-ok"/><rect x="33" y="22" width="11" height="3" rx="1.5" class="a-line"/><path d="m18 38 4 4 7-8" class="a-ok"/><rect x="33" y="36" width="11" height="3" rx="1.5" class="a-line"/><circle cx="58" cy="22" r="8" class="a-ai"/><path d="M58 17q.6 4.4 5 5-4.4.6-5 5-.6-4.4-5-5 4.4-.6 5-5z" class="a-spark"/>',
    chat: '<path d="M8 14h34a5 5 0 0 1 5 5v14a5 5 0 0 1-5 5H22l-8 7v-7H8a5 5 0 0 1-5-5V19a5 5 0 0 1 5-5z" class="a-ai-soft"/><rect x="11" y="22" width="24" height="3" rx="1.5" class="a-ai-line"/><rect x="11" y="28" width="16" height="3" rx="1.5" class="a-ai-line"/><path d="M38 34h22a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5h-3v6l-7-6H38a5 5 0 0 1-5-5v-8a5 5 0 0 1 5-5z" class="a-blue-soft"/><rect x="40" y="41" width="16" height="3" rx="1.5" class="a-blue-line"/>',
    package: '<rect x="12" y="20" width="44" height="34" rx="4" class="a-box"/><path d="M12 30h44" class="a-boxline"/><rect x="28" y="20" width="12" height="16" class="a-tape"/><rect x="20" y="8" width="16" height="20" rx="2" class="a-paper"/><rect x="34" y="6" width="16" height="20" rx="2" class="a-paper2"/><circle cx="58" cy="48" r="8" class="a-okfill"/><path d="m54.5 48 2.5 2.5 5-5" class="a-okw"/>',
    design: '<rect x="6" y="10" width="20" height="14" rx="3" class="a-node"/><rect x="44" y="10" width="20" height="14" rx="3" class="a-node"/><rect x="25" y="40" width="20" height="14" rx="3" class="a-node2"/><path d="M26 17h18M16 24c0 12 9 16 9 23M54 24c0 12-9 16-9 23" class="a-edge"/><circle cx="35" cy="17" r="2.5" class="a-dot"/>',
    prototype: '<rect x="8" y="10" width="40" height="30" rx="4" class="a-screen"/><rect x="8" y="10" width="40" height="7" rx="4" class="a-bar"/><rect x="13" y="22" width="18" height="3" rx="1.5" class="a-line"/><rect x="13" y="28" width="12" height="7" rx="2" class="a-btn"/><rect x="40" y="22" width="20" height="34" rx="4" class="a-phone"/><rect x="44" y="28" width="12" height="3" rx="1.5" class="a-line"/><rect x="44" y="34" width="12" height="3" rx="1.5" class="a-line"/><text x="20" y="54" class="a-ver">v1 v2 v3</text>',
    release: '<rect x="8" y="34" width="12" height="16" rx="2" class="a-bar1"/><rect x="24" y="26" width="12" height="24" rx="2" class="a-bar2"/><rect x="40" y="18" width="12" height="32" rx="2" class="a-bar3"/><path d="M8 54h52" class="a-axis"/><path d="m50 10 8-4-2 9" class="a-up"/><path d="M14 24 28 16l10 6 18-14" class="a-trend"/>'
  };
  var STEPS = [
    { key: 'upload', band: 'Define', title: 'Context', body: 'Collect permitted sources, workflows and missing-input owners.', gate: 'Named context review' },
    { key: 'confirm', band: 'Define', title: 'Requirements', body: 'Confirm expected results, data contracts and required decisions.', gate: 'Named requirements review' },
    { key: 'design', band: 'Create', title: 'Design & plan', body: 'Prepare screen and data design, component notes and the build plan.', gate: 'Named design review' },
    { key: 'prototype', band: 'Create', title: 'Build', body: 'Build the application in the approved development environment.' },
    { key: 'chat', band: 'Review', title: 'Development checks', body: 'Run planned checks and review the actual results.' },
    { key: 'package', band: 'Review', title: 'Handover', body: 'Package the application and check evidence for MetLife.', gate: 'Named handover review' }
  ];
  var PREPARE = {
    deployment: [
      { label: 'Hosting and deployment', detail: 'Ask IT to arrange approved hosting with enough capacity to run the full Lead Management system. Name a MetLife owner to coordinate deployment and launch.' },
      { label: 'Deployment team access', detail: 'Make sure the delivery team can access the code repository, approved software and deployment tools, with permission to install and release the system.' },
      { label: 'Database and file storage', detail: 'Ask IT to set up a secure database for lead information and storage for files, with backups and permission for the system to save and update records.' },
      { label: 'Secure access for users and connected systems', detail: 'Arrange a secure web address and staff sign-in. Ask IT to connect the services the system uses and keep passwords and access details safe.' },
      { label: 'AI service access (MetIQ)', detail: 'Ask IT to connect the Lead Management system to MetIQ, the AI service. Confirm access is approved and the usage allowance supports the expected workload.' },
      { label: 'Lead source and advisor integrations', detail: 'Arrange connections to the tools that supply leads and receive advisor assignments. Use approved test records to check that leads reach advisors and their updates come back.' },
      { label: 'Messaging service accounts', detail: 'For each channel you plan to use, arrange an approved messaging account and sender. Make sure the system can send test messages to approved recipients and check delivery status.' }
    ],
    must: [
      { label: 'Business requirements and workflows', detail: 'Goals, scope, journeys and expected results.' },
      { label: 'Permitted sources and field mappings', detail: 'Approved test data, source fields and their meanings.' },
      { label: 'Consent and business rules', detail: 'Consent by channel, contact limits and routing decisions.' },
      { label: 'Supplied API contracts', detail: 'Interfaces and data contracts where relevant.' }
    ],
    helpful: [
      { label: 'Meeting notes, call transcripts and chat exports' },
      { label: 'Approved message templates' },
      { label: 'KPIs and baseline' },
      { label: 'Existing test cases and expected outcomes' }
    ]
  };
  var FALLBACK_TEMPLATES = {
    JP: [
      { id: 'jp-newsletter', name: 'Lead Management', description: 'Email journeys for newsletter and quote sign-ups; engaged leads go to advisors.', journeys: ['Newsletter subscriber', 'Consultation request'], icon: 'mail' },
      { id: 'jp-brochure-seminar', name: 'Brochure and seminar applicant follow-up', description: 'Helpful follow-up emails for brochure requesters and seminar applicants.', journeys: ['Brochure requester', 'Seminar applicant'], icon: 'calendar' },
      { id: 'jp-consultation', name: 'Consultation request fast-track', description: 'Moves consultation and web-to-call requests to advisors with a full summary.', journeys: ['Face-to-face consultation', 'Web-to-call'], icon: 'hand-off' }
    ],
    IN: [
      { id: 'in-yp-lifeevent', name: 'Young professional and life event lead management', description: 'Educational messages in English or Hindi, with survey reminders and a sales handoff.', journeys: ['Young professional', 'Life event'], icon: 'users' },
      { id: 'in-web2call', name: 'Web-to-call and face-to-face fast-track', description: 'Moves active buyers and call-back requests to sales with a complete record.', journeys: ['Web-to-call', 'Active buyer'], icon: 'phone' },
      { id: 'in-senior-dormant', name: 'Senior customer and dormant lead revival', description: 'Re-engages quiet leads with consent rechecked before every message.', journeys: ['Senior customer', 'Dormant revival'], icon: 'refresh' }
    ]
  };

  /* ---------------------------------------------------------------- helpers */
  function L(ctx) { return ctx.lifecycle; }
  function arr(x) { return Array.isArray(x) ? x : []; }
  function wsOf(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function marketOf(ctx) { return wsOf(ctx).market || 'JP'; }
  function systemsHere(ctx) { try { return L(ctx).systemsInWorkspace(ctx.state, ctx.marketScope.id); } catch (e) { return []; } }
  function ownerId(sys) { return sys.ownerId || sys.ownerName || sys.createdBy || sys.requesterId || (sys.approvers && sys.approvers.businessOwner) || null; }
  function personName(id) { var p = AIAE.person(id); return p ? p.name : (id || 'Unassigned'); }
  function firstTime(ctx) { return !(ctx.session.firstRun && ctx.session.firstRun.welcome === false); }
  function templatesFor(ctx) {
    var m = marketOf(ctx);
    var reg = AIAE.registry.templates || {};
    var list = Object.keys(reg).map(function (k) { return reg[k]; }).filter(function (t) { return t && (t.market === m || (!t.market && m === 'JP')) && t.hidden !== true; });
    if (!list.length) list = FALLBACK_TEMPLATES[m] || [];
    return list.slice(0, 3);
  }
  function stageKeyOf(ctx, sys) { if (sys.status === 'in-use') return 'monitor'; try { return L(ctx).progress(sys).currentStage; } catch (e) { return 'context'; } }
  function handoffs(sys) {
    var f = arr(sys.metrics && sys.metrics.funnel);
    var last = f[f.length - 1];
    return last ? last.count : 0;
  }
  function spark(sys) {
    var total = handoffs(sys) || 30;
    var out = [], seed = 0;
    String(sys.id).split('').forEach(function (c) { seed = (seed * 31 + c.charCodeAt(0)) % 997; });
    for (var i = 0; i < 12; i++) { seed = (seed * 37 + 11) % 997; out.push(Math.round(total / 12 * (0.75 + (seed % 50) / 100 + i * 0.02))); }
    return out;
  }
  function pendingHere(ctx) {
    var scope = ctx.marketScope.id;
    try { return L(ctx).pendingApprovals(ctx.state, ctx.user).filter(function (x) { return AIAE.workspaceInScope(scope, x.workspaceId); }); } catch (e) { return []; }
  }

  /* ---------------------------------------------------------------- start here */
  function journey(ctx, opts) {
    opts = opts || {};
    var bands = [['Define', 1, 3], ['Create', 3, 5], ['Review', 5, 7]];
    return h`<div class="p-systems-journey${opts.compact ? ' p-systems-journey--compact' : ''}"${raw(opts.tour === false ? '' : ' data-tour="how-it-works"')}>
      <div class="p-systems-journey__bands" aria-hidden="true">${bands.map(function (b) { return h`<span class="p-systems-band" style="--from:${b[1]};--to:${b[2]}">${b[0]}</span>`; })}</div>
      <ol class="p-systems-journey__steps" aria-label="How AIAE works, 6 stages">${STEPS.map(function (s, i) {
        return h`<li class="p-systems-jstep" style="--i:${i}" data-band="${s.band}">
          <span class="p-systems-jstep__art"><svg viewBox="0 0 70 60" aria-hidden="true" focusable="false">${raw(ART[s.key])}</svg></span>
          <span class="p-systems-jstep__band">${s.band}</span>
          <span class="p-systems-jstep__head"><span class="p-systems-jstep__n" aria-hidden="true">${i + 1}</span><span class="p-systems-jstep__title"><span class="sr-only">Step ${i + 1}: </span>${s.title}</span></span>
          ${opts.compact ? '' : h`<span class="p-systems-jstep__body">${s.body}</span>`}
        </li>`;
      })}</ol>
      <p class="p-systems-journey__note">Named people review Context, Requirements, Design and Handover. MetLife owns formal QA, UAT and acceptance after handover.</p>
    </div>`;
  }
  function prepareCard(ctx) {
    var ui = ctx.ui;
    var item = function (it, must) {
      return h`<li class="p-systems-prep__item"><span class="p-systems-prep__icon" data-must="${must ? '1' : '0'}" aria-hidden="true">${ui.icon(must ? 'check-circle' : 'circle-dashed', { size: 16 })}</span><span><span class="p-systems-prep__label">${it.label}</span>${it.detail ? h`<span class="p-systems-prep__detail">${it.detail}</span>` : ''}</span></li>`;
    };
    return h`<section class="p-systems-panel p-systems-prep">
      <div class="p-systems-panel__head"><span class="p-systems-panel__icon" aria-hidden="true">${ui.icon('list-check', { size: 20 })}</span><div><h2 class="p-systems-panel__title" id="p-systems-prep-t">Prepare before you start</h2><p class="p-systems-panel__sub">Work with your IT team to have these basics ready to launch the Lead Management system.</p></div></div>
      <section aria-labelledby="p-systems-deployment-t">
        <h3 class="p-systems-prep__h" id="p-systems-deployment-t">What you need to get the system running</h3>
        <div class="p-systems-prep__cols">${[PREPARE.deployment.slice(0,4),PREPARE.deployment.slice(4)].map(function (items) {return h`<ul class="p-systems-prep__list">${items.map(function (x) {return item(x,true);})}</ul>`;})}</div>
      </section>
      <div class="p-systems-prep__cols">
        <div><h3 class="p-systems-prep__h">Most useful</h3><ul class="p-systems-prep__list">${PREPARE.must.map(function (x) { return item(x, true); })}</ul></div>
        <div><h3 class="p-systems-prep__h">Helpful</h3><ul class="p-systems-prep__list">${PREPARE.helpful.map(function (x) { return item(x, false); })}</ul></div>
      </div>
    </section>`;
  }
  function pageHeader(ctx, list) {
    return h`<header class="s-pagehead p-systems-head" data-tour="welcome-cards">
      <div class="s-pagehead__text" data-tour="systems-page-intro"><h1 class="s-pagehead__title" id="s-page-title">Your projects</h1>
        <p class="s-pagehead__sub">${AIAE.market(ctx.marketScope.market)?.name || ctx.marketScope.name} <span aria-hidden="true">·</span> ${U.plural(list.length, 'project')}</p></div>
      <div class="s-pagehead__actions">${ctx.ui.button(Object.assign({label:'New project',variant:'primary',icon:'plus'},
        ctx.regionalAdmin && !AIAE.workspace(ctx.marketScope.id) ? {action:'shell-new-project-market',haspopup:'menu'} : {href:ctx.nav.href('new-system',{step:'start',ws:ctx.marketScope.id})}))}</div>
    </header>`;
  }
  function guidance(ctx) {
    /* Reveal guidance during the demo tour so its existing spotlights stay useful. */
    var open = ctx.params.tour !== undefined;
    return h`<section class="p-systems-guidance" aria-label="Getting started">
      <p class="p-systems-guidance__label" data-tour="getting-started">Getting started</p>
      <details class="p-systems-guide" data-tour="how-it-works"${raw(open ? ' open' : '')}>
        <summary>${ctx.ui.icon('route', { size: 18 })}<span>How AIAE works</span><span class="p-systems-guide__hint">From requirements to handover</span>${ctx.ui.icon('chevron-down', { size: 16 })}</summary>
        <div class="p-systems-guide__body">${journey(ctx, { compact: true, tour: false })}</div>
      </details>
      <details class="p-systems-guide" data-tour="prepare-checklist"${raw(open ? ' open' : '')}>
        <summary>${ctx.ui.icon('list-check', { size: 18 })}<span>Prepare before you start</span><span class="p-systems-guide__hint">What to arrange and what to bring</span>${ctx.ui.icon('chevron-down', { size: 16 })}</summary>
        <div class="p-systems-guide__body">${prepareCard(ctx)}</div>
      </details>
    </section>`;
  }

  /* ---------------------------------------------------------------- portfolio */
  function projectName(ctx, sys) {
    var market = AIAE.market(sys.market);
    return h`${ctx.regionalAdmin && market ? h`<span class="s-project-market" title="${market.name}">${sys.market}</span> ` : ''}<span>${sys.name}</span>`;
  }
  function projectSummary(ctx, list) {
    var live = list.filter(function (sys) { return sys.status === 'in-use'; });
    return h`<section class="p-systems-kpis" aria-label="Projects summary" data-tour="kpis">
      ${ctx.ui.kpiTile({label:'In progress',value:list.length-live.length,hint:'Design, build and review'})}
      ${ctx.ui.kpiTile({label:'With outcome data',value:live.length,hint:'Sample data'})}
      ${ctx.ui.kpiTile({label:'Waiting for you',value:pendingHere(ctx).length,hint:'Open your approvals',href:ctx.nav.href('approvals')})}
      ${ctx.ui.kpiTile({label:'Advisor handoffs',value:live.reduce(function (count, sys) { return count+handoffs(sys); },0).toLocaleString(),hint:'Sample data'})}
    </section>`;
  }
  function stageOptions(ctx, list) {
    var marketsByStage = new Map(list.map(function (sys) { return [stageKeyOf(ctx, sys), sys.market]; }));
    return [{ value: '', label: 'All stages' }].concat(AIAE.stages.filter(function (stage) {
      return marketsByStage.has(stage.key);
    }).map(function (stage) {
      return { value: stage.key, label: stage.key === 'monitor' ? 'Business outcomes' : AIAE.stageLabel(stage, marketsByStage.get(stage.key)) };
    }));
  }
  function distinct(list, fn, allLabel) {
    var seen = {}, out = [{ value: '', label: allLabel }];
    list.forEach(function (s) { fn(s).forEach(function (v) { if (v && !seen[v.value]) { seen[v.value] = 1; out.push(v); } }); });
    return out;
  }
  function filterOptions(ctx, list) {
    return {
      project: [{ value: '', label: 'All projects' }].concat(list.map(function (sys) {
        var stage = stageKeyOf(ctx, sys);
        return { value: sys.id, label: sys.name, detail: [ctx.regionalAdmin ? sys.market : '',
          stage === 'monitor' ? 'Business outcomes' : AIAE.stageLabel(stage, sys.market), U.fmtDate(sys.updatedAt || sys.createdAt, sys.market)].filter(Boolean).join(' · ') };
      })),
      stage: stageOptions(ctx, list),
      journey: distinct(list, function (sys) { return arr(sys.journeys).map(function (journey) { return { value: journey, label: journey }; }); }, 'All journeys'),
      owner: distinct(list, function (sys) { var owner = ownerId(sys); return owner ? [{ value: owner, label: personName(owner) }] : []; }, 'All owners')
    };
  }
  var filterNames = { project: 'Projects', stage: 'Stages', journey: 'Journeys', owner: 'Owners' };
  function filters(ctx, list) {
    var ui = ctx.ui, groups = filterOptions(ctx, list);
    return h`<div class="p-systems-filters" role="search" aria-label="Filter projects">
      ${Object.keys(groups).map(function (key) {
        var current = groups[key].find(function (item) { return item.value === F[key]; }) || groups[key][0];
        F[key] = current.value;
        return h`<button type="button" class="p-systems-filter-trigger" data-action="p-systems-filter-open" data-pfilter="${key}" aria-haspopup="dialog" aria-expanded="false" aria-label="${filterNames[key]}, ${current.label}" title="${current.label}"><span>${current.label}</span>${ui.icon('chevron-down', { size: 16 })}</button>`;
      })}
      ${ui.segmented({ name: 'p-layout', label: 'Layout', size: 'sm', active: layout, action: 'p-systems-layout', items: [{ key: 'grid', label: 'Cards', icon: 'grid' }, { key: 'table', label: 'Table', icon: 'list' }] })}
    </div>`;
  }
  function openFilter(ctx, trigger) {
    var key = trigger.dataset.pfilter;
    var options = filterOptions(ctx, systemsHere(ctx))[key];
    var searchLabel = 'Search ' + filterNames[key].toLowerCase();
    var popup = ctx.ui.popover(trigger, h`
      ${ctx.ui.input({ name: 'filter-search', label: searchLabel, hideLabel: true, icon: 'search', type: 'search', placeholder: searchLabel, autocomplete: 'off' })}
      <div class="p-systems-filter-options" role="group" aria-label="${filterNames[key]}">${options.map(function (item) {
        return h`<button type="button" class="p-systems-filter-option" data-filter-value="${item.value}" aria-pressed="${item.value === F[key]}"><span>${item.label}${item.detail ? h`<small>${item.detail}</small>` : ''}</span>${item.value === F[key] ? ctx.ui.icon('check', { size: 16 }) : ''}</button>`;
      })}</div><p class="p-systems-filter-empty" role="status" hidden>No matches</p>`,
    { label: 'Filter by ' + filterNames[key].toLowerCase(), className: 'p-systems-filter-popover', placement: 'bottom-start', focusFirst: true });
    if (!popup) return;
    var search = popup.el.querySelector('input');
    var buttons = Array.from(popup.el.querySelectorAll('[data-filter-value]'));
    search.addEventListener('input', function () {
      var query = search.value.trim().toLowerCase();
      buttons.forEach(function (button) { button.hidden = !button.textContent.toLowerCase().includes(query); });
      popup.el.querySelector('.p-systems-filter-empty').hidden = buttons.some(function (button) { return !button.hidden; });
    });
    popup.el.addEventListener('keydown', function (event) {
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      var visible = [search].concat(buttons.filter(function (button) { return !button.hidden; }));
      var index = visible.indexOf(document.activeElement);
      var next = visible[index + (event.key === 'ArrowDown' ? 1 : -1)];
      if (next) { event.preventDefault(); next.focus(); }
    });
    popup.el.addEventListener('click', function (event) {
      var button = event.target.closest('[data-filter-value]');
      if (!button) return;
      F[key] = button.dataset.filterValue;
      popup.close(true);
      ctx.rerender();
      document.querySelector('[data-pfilter="' + key + '"]')?.focus({ preventScroll: true });
    });
  }
  function dataAttrsFor(ctx, s) {
    return h` data-pf-project="${s.id}" data-pf-stage="${stageKeyOf(ctx, s)}" data-pf-journey="${'|' + arr(s.journeys).join('|') + '|'}" data-pf-owner="${ownerId(s) || ''}"`;
  }
  var CARD_PHASES = [
    { label: 'Requirements', stages: ['context', 'requirements'] },
    { label: 'Design', stages: ['data', 'design'] },
    { label: 'Validation', stages: ['cases', 'prototype', 'synthetic'] },
    { label: 'Build & Handover', stages: ['plan', 'build', 'test'] }
  ];
  function failedStages(sys, progress) {
    var failed = Object.entries(sys.jobs || {}).filter(function (entry) {
      return entry[1].status === 'failed';
    }).map(function (entry) { return AIAE.model.jobStage(entry[0]); });
    var run = AIAE.deliveryBuild.current(sys);
    if (run && run.tasks.some(function (task) {
      return arr(task.checks).some(function (check) { return check.status === 'failed'; });
    })) failed.push('build');
    var final = sys.deliveryFinal;
    if (run && final && final.buildId === run.id && final.sourceHash === run.sourceHash && final.basis === run.basis && final.status === 'failed') failed.push('test');
    return failed.filter(function (key) { return progress.stages[key] && progress.stages[key].status !== 'done'; });
  }
  function cardStatus(ctx, sys, progress, next, inUse, failed) {
    if (inUse) return { label: 'Sample data' };
    var stage = progress.currentStage;
    var info = progress.stages[stage];
    var gate = info.gate;
    var handover = stage === 'test' && info.gateStatus === 'approved' && sys.gates.golive.status !== 'approved';
    if (handover) gate = 'golive';
    if (failed.includes(stage) || stage === 'test' && failed.includes('build') && progress.stages.build.status !== 'done') {
      return { label: 'Stage failed', tone: 'danger' };
    }
    var approval = handover || info.gateStatus === 'awaiting' || next.kind === 'approve';
    var awaitingPerson = next.ownerType === 'human' && next.kind !== 'nav';
    if (approval || awaitingPerson) {
      var names = next.ownerNames || [];
      if (approval && gate) {
        names = L(ctx).approversFor(sys, gate).filter(function (approver) { return !approver.signed; }).flatMap(function (approver) {
          return approver.people.map(function (person) { return person.name; });
        });
      }
      names = Array.from(new Set(names));
      var assigned = new Intl.ListFormat('en').format(names);
      var label = approval ? (names.length === 1 ? 'Waiting for ' + assigned + '’s approval' : 'Waiting for approval' + (assigned ? ' from ' + assigned : ''))
        : (assigned ? 'Waiting for ' + assigned : 'Waiting for input');
      return { label: label, tone: 'warning' };
    }
    return { label: next.kind === 'nav' ? '' : next.ownerType === 'system' ? 'Automatic checks' : 'Next: AIAE' };
  }
  function cardProgress(ui, progress, status, failed) {
    return h`<ul class="p-systems-card__phases" role="list" aria-label="Lifecycle progress">${CARD_PHASES.map(function (phase) {
      var weight = 0, completed = 0;
      phase.stages.forEach(function (key) {
        var stageWeight = AIAE.STAGE_WEIGHTS[key];
        completed += stageWeight * (progress.stages[key].pct || 0);
        weight += stageWeight;
      });
      var pct = Math.round(completed / weight);
      var current = phase.stages.includes(progress.currentStage);
      var hasFailure = phase.stages.some(function (key) { return failed.includes(key); });
      var tone = hasFailure ? 'danger' : current && status.tone ? status.tone : pct || current ? 'success' : 'neutral';
      var description = { danger: 'Failed', warning: 'Waiting', success: pct === 100 ? 'Complete' : 'In progress', neutral: 'Not started' }[tone];
      return h`<li class="p-systems-card__phase">${ui.progressRing(pct, { size: 40, tone: tone, checkAtFull: false, label: phase.label + ' · ' + description })}<span aria-hidden="true">${phase.label}</span></li>`;
    })}</ul>`;
  }
  function card(ctx, s, i) {
    var ui = ctx.ui;
    var prog = L(ctx).progress(s);
    var inUse = s.status === 'in-use';
    var next = inUse ? { href: ctx.nav.systemHref(s, { view: 'overview' }), label: 'Open project', ownerShort: '', ownerType: 'human' } : L(ctx).nextStep(s, ctx.user);
    var failed = failedStages(s, prog);
    var status = cardStatus(ctx, s, prog, next, inUse, failed);
    var stageKey = prog.currentStage;
    var body = inUse
      ? h`<div class="p-systems-card__live">
          <div class="p-systems-card__livegrid"><span class="p-systems-card__stat"><span class="p-systems-card__statv">${handoffs(s).toLocaleString('en-US')}</span><span class="p-systems-card__statl">Advisor handoffs · Sample data</span></span>
          <span class="p-systems-card__spark">${AIAE.widgets && AIAE.widgets.charts ? AIAE.widgets.charts.sparkline(spark(s), { width: 120, height: 32, label: 'Illustrative trend' }) : ''}<span>Illustrative trend</span></span></div>
        </div>`
      : '';
    return h`<li class="p-systems-cell"${dataAttrsFor(ctx, s)}><article class="p-systems-card"${raw(i === 0 ? ' data-tour="system-card"' : '')} aria-labelledby="p-sc-${s.id}">
      <div class="p-systems-card__top"><span class="p-systems-card__stage" data-live="${inUse ? '1' : '0'}">${inUse ? 'Business outcomes' : AIAE.stageLabel(stageKey, s.market)}</span>${status.label ? h`<span class="p-systems-card__state" data-tone="${status.tone || ''}">${status.label}</span>` : ''}</div>
      <h3 class="p-systems-card__name" id="p-sc-${s.id}"><a class="p-systems-card__link" href="${ctx.nav.systemHref(s)}">${projectName(ctx,s)}</a></h3>
      <p class="p-systems-card__desc">${inUse ? String(s.description || '').replace(/ Running in the Japan POC environment on sample traffic\.$/, '') + ' · Sample data' : s.description}</p>
      ${body}
      ${cardProgress(ui, prog, status, failed)}
      <div class="p-systems-card__foot">
        <a class="p-systems-card__next" href="${next.href}"><span class="p-systems-card__nextv">${next.label}</span>${ui.icon('arrow-right', { size: 14 })}</a>
        <span class="p-systems-card__meta">${s.fixture ? 'Sample state' : 'Updated ' + U.relTime(s.updatedAt || s.createdAt)}</span>
      </div>
    </article></li>`;
  }
  function tableView(ctx, list) {
    var ui = ctx.ui;
    var rows = list.map(function (s) {
      var prog = L(ctx).progress(s), inUse = s.status === 'in-use';
      var next = inUse ? { href: ctx.nav.systemHref(s, { view: 'overview' }), label: 'Open project', ownerShort: '' } : L(ctx).nextStep(s, ctx.user);
      return h`<tr class="p-systems-cell"${dataAttrsFor(ctx, s)}>
        <th scope="row"><a href="${ctx.nav.systemHref(s)}" class="p-systems-tname">${projectName(ctx,s)}</a><span class="p-systems-tsub">${arr(s.journeys).join(' · ')}</span></th>
        <td>${inUse ? 'Business outcomes · Sample data' : AIAE.stageLabel(prog.currentStage, s.market)}</td>
        <td class="is-num">${inUse ? '—' : prog.overallPct + '%'}</td>
        <td><a href="${next.href}">${next.label}</a>${inUse ? '' : h`<span class="p-systems-towner" data-owner="${next.ownerType}">${next.ownerShort || 'Next step'}</span>`}</td>
        <td>${ui.personChip(ownerId(s), null, { size: 20, inline: true })}</td>
        <td class="p-systems-tmuted">${U.relTime(s.updatedAt || s.createdAt)}</td></tr>`;
    });
    return h`<div class="c-table-wrap p-systems-table"><table class="c-table"><caption class="p-systems-table__caption">Lead-management projects · Sample progress and outcome data</caption><thead><tr><th scope="col">Project</th><th scope="col">Stage</th><th scope="col" class="is-num">Progress</th><th scope="col">Your next step</th><th scope="col">Owner</th><th scope="col">Updated</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function continueRow(ctx, list) {
    var ui = ctx.ui;
    var lv = ctx.session.lastVisited;
    var sys = lv && lv.sysId ? list.filter(function (s) { return s.id === lv.sysId; })[0] : null;
    var target, where;
    if (sys) {
      if (sys.status === 'in-use') {
        target = ctx.nav.systemHref(sys, { view: 'overview' });
        where = 'Business outcomes · Sample data';
      } else {
        var page = lv.page && lv.page !== 'new-system' ? lv.page : 'system';
        var p = { sys: sys.id }; if (lv.view) p.view = lv.view;
        target = ctx.nav.href(page, p);
        where = (page === 'system' ? 'Project overview' : AIAE.routeTitle(page, lv.view, sys)) + ' · ' + U.relTime(lv.at || sys.updatedAt);
      }
    } else {
      sys = list[0];
      if (!sys) return '';
      var n = sys.status === 'in-use' ? { href: ctx.nav.systemHref(sys, { view: 'overview' }), label: 'Open project' } : L(ctx).nextStep(sys, ctx.user);
      target = n.href; where = n.label + (n.ownerShort ? ' · ' + n.ownerShort : '');
    }
    var prog = L(ctx).progress(sys);
    var waiting = pendingHere(ctx).length;
    return h`<section class="p-systems-continue" data-tour="continue-row" aria-label="Continue where you left off">
      <span class="p-systems-continue__ring">${ui.progressRing(sys.status === 'in-use' ? 100 : prog.overallPct, { size: 40, tone: sys.status === 'in-use' ? 'success' : null, label: 'Sample progress' })}</span>
      <div class="p-systems-continue__text"><span class="p-systems-continue__eyebrow">Continue where you left off</span><span class="p-systems-continue__name">${projectName(ctx,sys)}</span><span class="p-systems-continue__where">${where}</span></div>
      <div class="p-systems-continue__actions">
        ${waiting ? h`<a class="p-systems-waitchip" href="${ctx.nav.href('approvals', {})}">${ui.icon('user-check', { size: 14 })}<span>${U.plural(waiting, 'approval')} waiting for you</span></a>` : ''}
        ${ui.button({ label: sys.status === 'in-use' ? 'Open project' : 'Continue', variant: 'primary', iconRight: 'arrow-right', href: target })}
      </div>
    </section>`;
  }
  function portfolio(ctx, list) {
    var ui = ctx.ui;
    return h`
      ${filters(ctx, list)}
      <p class="p-systems-filter-count" role="status"></p>
      ${layout === 'table' ? tableView(ctx, list) : h`<ul class="p-systems-grid" aria-label="Projects">${list.map(function (s, i) { return card(ctx, s, i); })}</ul>`}
      <div class="p-systems-noresults" hidden>${ui.emptyState({ illustration: 'search', title: 'No projects match these filters', body: 'Try a different search or clear the filters.', actions: [ui.button({ label: 'Clear filters', variant: 'secondary', action: 'p-systems-clear' })], boxed: true })}</div>`;
  }

  function render(ctx) {
    var ui = ctx.ui;
    if (ctx.sim === 'loading') {
      return h`<div class="p-systems-loading"><header class="s-pagehead"><div class="s-pagehead__text"><h1 class="s-pagehead__title" id="s-page-title">Your projects</h1><p class="s-pagehead__sub">Loading sample project data…</p></div></header>${ui.skeleton({ kind: 'tiles', count: 4 })}${ui.skeleton({ kind: 'card', count: 3 })}</div>`;
    }
    if (ctx.sim === 'error') {
      return h`<header class="s-pagehead"><div class="s-pagehead__text"><h1 class="s-pagehead__title" id="s-page-title">Your projects</h1></div></header>${ui.errorState({ title: 'Sample state: projects did not load', body: 'This simulated error changed no project data. Try again.', retryAction: 'p-systems-retry' })}`;
    }
    var list = ctx.sim === 'empty' ? [] : systemsHere(ctx);
    return h`${pageHeader(ctx, list)}
      ${projectSummary(ctx,list)}
      <section class="p-project-list" aria-label="Projects">
        ${list.length ? portfolio(ctx,list) : h`<div class="p-systems-empty">${ui.emptyState({
          illustration:'folder', title:AIAE.workspace(ctx.marketScope.id)||ctx.marketScope.id==='all'?'Start your first project':'No projects in '+ctx.marketScope.name,
          body:AIAE.workspace(ctx.marketScope.id)||ctx.marketScope.id==='all'?'Bring your requirements. AIAE helps you turn them into a reviewable application.':'Choose a configured market to start a project.', boxed:true
        })}</div>`}
      </section>
      ${list.length && !firstTime(ctx) ? continueRow(ctx,list) : ''}
      ${guidance(ctx)}`;
  }

  function applyFilters(el) {
    var cells = U.qsa('.p-systems-cell', el);
    var n = 0;
    cells.forEach(function (c) {
      var ok = (!F.project || c.getAttribute('data-pf-project') === F.project) &&
        (!F.stage || c.getAttribute('data-pf-stage') === F.stage) &&
        (!F.journey || c.getAttribute('data-pf-journey').indexOf('|' + F.journey + '|') !== -1) &&
        (!F.owner || c.getAttribute('data-pf-owner') === F.owner);
      c.hidden = !ok;
      if (ok) n += 1;
    });
    var none = U.qs('.p-systems-noresults', el);
    var grid = U.qs('.p-systems-grid, .p-systems-table', el);
    var count = U.qs('.p-systems-filter-count', el);
    if (count) {
      var filtering = Object.keys(F).some(function (key) { return F[key]; });
      var message = filtering ? n + ' of ' + U.plural(cells.length, 'project') + ' shown' : '';
      if (count.textContent !== message) count.textContent = message;
    }
    if (none) none.hidden = n > 0 || !cells.length;
    if (grid) grid.hidden = n === 0 && cells.length > 0;
  }
  function downloadChecklist(ctx) {
    var ws = wsOf(ctx);
    var lines = ['AIAE Lead Management — Prepare before you start', 'Workspace: ' + (ws.name || ''), '', 'WHAT YOU NEED TO GET THE SYSTEM RUNNING'];
    PREPARE.deployment.forEach(function (x) { lines.push('[ ] ' + x.label + ' — ' + x.detail); });
    lines.push('', 'MOST USEFUL');
    PREPARE.must.forEach(function (x) { lines.push('[ ] ' + x.label + (x.detail ? ' — ' + x.detail : '')); });
    lines.push('', 'HELPFUL');
    PREPARE.helpful.forEach(function (x) { lines.push('[ ] ' + x.label); });
    lines.push('', 'Work with your IT team to have these basics ready to launch the Lead Management system.');
    try {
      var blob = new Blob([lines.join('\r\n')], { type: 'text/plain;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'AIAE-lead-management-checklist.txt';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      ctx.ui.toast({ tone: 'success', text: 'Checklist downloaded as a text file.' });
    } catch (e) { ctx.ui.toast({ tone: 'error', text: "The checklist couldn't be downloaded in this browser." }); }
  }
  function mount(ctx, el) {
    if (!el.__pSystems) {
      el.__pSystems = true;
      el.addEventListener('click', function (ev) {
        var b = ev.target && ev.target.closest && ev.target.closest('[data-p-download]');
        if (b) { ev.preventDefault(); downloadChecklist(AIAE.ctx()); }
      });
    }
    applyFilters(el);
  }

  AIAE.page('systems', {
    requiresSystem: false,
    layout: 'dashboard',
    header: false,
    render: render,
    mount: mount,
    update: function (ctx, el) { applyFilters(el); },
    actions: {
      'p-systems-hide-welcome': function (ctx) {
        ctx.store.commit('Hide welcome', function (st) { st.session.firstRun = st.session.firstRun || {}; st.session.firstRun.welcome = false; });
        ctx.ui.toast({ tone: 'info', text: 'Hidden. "How AIAE works" at the top of this page brings it back.' });
      },
      'p-systems-how': function (ctx) {
        ctx.ui.sheet.open({ title: 'How AIAE works', description: 'Six stages from context through development checks and handover, with named human reviews.', width: 640, body: journey(ctx, { compact: true, tour: false }), secondary: 'Close' });
      },
      'p-systems-layout': function (ctx, el) {
        layout = el.getAttribute('data-value') === 'table' ? 'table' : 'grid';
        try { localStorage.setItem(LAYOUT_KEY, layout); } catch (e) { /* storage blocked */ }
        ctx.rerender();
      },
      'p-systems-filter-open': openFilter,
      'p-systems-clear': function (ctx) {
        Object.keys(F).forEach(function (key) { F[key] = ''; });
        ctx.rerender();
        document.querySelector('[data-pfilter="project"]')?.focus({ preventScroll: true });
      },
      'p-systems-retry': function () { AIAE.nav.setView(null, { sim: '' }); }
    }
  });
})();
