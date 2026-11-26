/* AIAE Lead Management - MetLife delivery: MetLife runs its own PR and CI checks and deploys the exact approved image to UAT. */
(function () {
  'use strict';

  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;

  /* The three MetLife-owned flows. AIAE does not run any of these; it records what MetLife confirms. */
  var FLOWS = [
    { id: 'pr', milestone: 'enterprisePr', tour: 'enterprise-pr', title: 'Enterprise PR', steps: ['Checkout', 'Secret scan', 'Dependency scan', 'Test', 'Build', 'SonarQube', 'Veracode SAST', 'Approval'],
      button: 'Confirm the PR checks passed', note: 'MetLife’s own checks on the handed-over code, with a MetLife approval at the end.' },
    { id: 'ci', milestone: 'enterpriseCi', tour: 'enterprise-ci', title: 'Enterprise CI', steps: ['JFrog deps', 'Test', 'Veracode Sandbox', 'Docker/BuildKit', 'CSA', 'ACR'],
      button: 'Confirm the CI image was built and scanned', note: 'MetLife builds and scans its own image from the merged code.', needs: 'enterprisePr', needsText: 'Waiting for the PR checks.' },
    { id: 'uat', milestone: 'uatDeployed', tour: 'enterprise-uat', title: 'Controlled UAT deployment', steps: ['Exact digest', 'Approvals/checks', 'Policy/DAST', 'AKS/ACA UAT'],
      button: 'Confirm the deployment to UAT', note: 'The exact approved digest goes through the environment approvals, policy checks and DAST.', needs: 'enterpriseCi', needsText: 'Waiting for the CI image.' }
  ];

  function ui() { return AIAE.ui; }
  function D() { return AIAE.delivery; }
  function gate(ctx) { return ctx.sys.gates.enterprise; }
  function ms(ctx, id) { return ctx.lifecycle.milestones(ctx.sys, 'enterprise').filter(function (m) { return m.id === id; })[0] || { value: 0 }; }
  function done(ctx, id) { return ms(ctx, id).value >= 0.999; }
  function locked(ctx) { return gate(ctx).status === 'approved'; }
  function person(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'MetLife'; }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }
  function stepTone(label) {
    if (/Sonar|Veracode|CSA|Policy|DAST|scan/i.test(label)) return 'security';
    if (/ACR|AKS|ACA|digest/i.test(label)) return 'deploy';
    if (/approval/i.test(label)) return 'approval';
    return '';
  }

  function simState(ctx) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-enterprise-stack">${R.skeleton({ kind: 'card', count: 3 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: 'Nothing handed over yet', body: 'MetLife delivery starts after the handover is accepted.', actions: [{ label: 'Open the handover', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'golive') }] });
    if (ctx.sim === 'error') return R.errorState({ title: 'MetLife delivery did not load', body: 'Nothing was changed. Try again.', retryAction: 'enterprise-retry' });
    return null;
  }

  /* What AIAE handed to MetLife: the exact image, one pull request per task, the evidence and the generated UAT sheet. */
  function packageCard(ctx) {
    var R = ui(), sys = ctx.sys, prs = D().prRefs(sys), g = ctx.sys.gates.golive || {};
    var accepted = Object.keys(g.signoffs || {}).map(function (r) { return person(g.signoffs[r].by); });
    var cases = AIAE.uatLib ? AIAE.uatLib.caseList(sys).length : 0;
    return R.card({
      title: 'What MetLife received', icon: 'package', tour: 'enterprise-package',
      body: h`${R.dl([
        { label: 'Image digest', value: h`<code>${D().digest(sys)}</code>` },
        { label: 'Code', value: U.plural(prs.length, 'pull request') + ', each merged into development after its checks passed' },
        { label: 'Evidence', value: h`<a href="${ctx.nav.href('test', { sys: sys.id, view: 'evidence' })}">Final evidence report · Version ${(sys.revision && sys.revision.working) || 1}</a>` },
        { label: 'UAT sheet', value: U.plural(cases, 'generated UAT case') + ', ready for the testers' },
        { label: 'Handover', value: accepted.length ? 'Accepted by ' + accepted.join(' and ') : 'Accepted' }
      ])}
      <details class="p-enterprise-prs"><summary>${U.plural(prs.length, 'pull request')} and their checks</summary>
        <ul>${prs.map(function (p) { return h`<li><code title="${p.url}">${p.pr}</code><span>${p.task} · ${p.title}</span></li>`; })}</ul>
        <p class="u-subtle">Sample pull requests in Azure Repos. Nothing here is connected to Azure.</p>
      </details>`
    });
  }

  function flowCard(ctx, flow) {
    var R = ui(), isDone = done(ctx, flow.milestone), e = D().slice(ctx.sys), rec = e.confirmed[flow.milestone];
    var ready = !flow.needs || done(ctx, flow.needs);
    var state = isDone
      ? R.statusChip('done', { label: 'Confirmed by ' + person(rec && rec.by) + (rec && rec.at ? ' · ' + U.fmtDateTime(rec.at, ctx.sys.market) : '') })
      : R.statusChip('not-started', { label: ready ? 'Waiting for MetLife' : flow.needsText });
    var action = (!isDone && ready && !locked(ctx)) ? R.button({ label: flow.button, variant: 'secondary', icon: 'check', size: 'sm', action: 'enterprise-confirm', data: { milestone: flow.milestone } }) : '';
    return R.card({
      title: flow.title, icon: 'workflow', tour: flow.tour,
      body: h`<ol class="p-enterprise-steps">${flow.steps.map(function (label) { return h`<li class="p-enterprise-step" data-tone="${stepTone(label)}">${label}</li>`; })}</ol>
        <p class="p-enterprise-note">${flow.note}</p>
        <p class="p-enterprise-state">${state}${action}</p>`
    });
  }

  function approvalBar(ctx) {
    return ui().gateBar(ctx, 'enterprise', {
      readiness: [
        { label: 'MetLife PR checks passed', ok: done(ctx, 'enterprisePr') },
        { label: 'MetLife CI image built and scanned', ok: done(ctx, 'enterpriseCi') },
        { label: 'Deployed to the MetLife UAT environment', ok: done(ctx, 'uatDeployed') }
      ],
      summary: done(ctx, 'uatDeployed') ? 'Ready for the UAT deployment decision' : 'Waiting for MetLife to finish its checks and deployment',
      primaryLabel: 'Approve the MetLife UAT deployment',
      secondaryLabel: 'Request changes',
      tour: 'enterprise-decision'
    });
  }

  function render(ctx) {
    var simulated = simState(ctx);
    if (simulated) return simulated;
    var R = ui();
    var banner = locked(ctx)
      ? R.banner({ tone: 'success', title: 'MetLife UAT deployment approved', body: 'The UAT cases are open. MetLife testers run them on MetLife’s UAT environment, and a failed case creates a linked bug.', actions: [{ label: 'Open user testing', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'uat') }] })
      : R.banner({ tone: 'info', title: 'MetLife leads this stage', body: 'MetLife runs its own checks and deploys the exact approved image to its UAT environment. AIAE does not run these steps. It records what MetLife confirms.' });
    return h`<div class="p-enterprise-stack">${banner}${packageCard(ctx)}
      <div class="p-enterprise-flows">${FLOWS.map(function (f) { return flowCard(ctx, f); })}</div></div>${approvalBar(ctx)}`;
  }

  function renderExternal(ctx) {
    var R = ui();
    return h`<div class="p-enterprise-stack">
      ${R.banner({ tone: 'info', title: 'MetLife owns validation after handover', body: 'AIAE has handed over the candidate, draft cases and evidence. MetLife controls its PR checks, CI, SIT, QA and UAT environments. AIAE cannot access or approve those environments.', actions: [{ label: 'View results return', variant: 'secondary', href: ctx.nav.stageHref(ctx.sys, 'uat') }] })}
      ${packageCard(ctx)}
      <div class="p-enterprise-flows">${FLOWS.map(function (flow) {
        return R.card({ title: flow.title, icon: 'workflow', tour: flow.tour, body: h`<ol class="p-enterprise-steps">${flow.steps.map(function (label) { return h`<li class="p-enterprise-step" data-tone="${stepTone(label)}">${label}</li>`; })}</ol><p class="p-enterprise-note">${flow.note}</p><p class="p-enterprise-note">Performed and approved by MetLife outside AIAE.</p>` });
      })}</div>
    </div>`;
  }

  var actions = {
    'enterprise-confirm': function (ctx, element) {
      var id = element && element.getAttribute('data-milestone');
      var flow = FLOWS.filter(function (f) { return f.milestone === id; })[0];
      if (!flow || (flow.needs && !done(ctx, flow.needs)) || locked(ctx)) return;
      mutate(ctx, 'Confirm MetLife delivery step', function (sys) { D().confirm(sys, id, ctx.user && ctx.user.id, Date.now()); });
      ui().toast({ tone: 'success', text: flow.title + ' confirmed.' });
    },
    'enterprise-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); },
    'gate-approve': function (ctx, element) {
      return ui().approveGate(ctx, (element && element.getAttribute('data-gate')) || 'enterprise');
    },
    'gate-request-changes': function (ctx, element) {
      return ui().requestChangesSheet(ctx, (element && element.getAttribute('data-gate')) || 'enterprise', {
        topic: 'MetLife UAT deployment', title: 'Request changes to the UAT deployment',
        chips: ['Re-run the enterprise PR checks', 'Deploy a different image digest', 'Add a policy check', 'Add an approver']
      });
    }
  };

  AIAE.page('enterprise', {
    stage: 'enterprise', stageLock: false, eyebrow: 'MetLife-owned activity · after AIAE handover', requiresSystem: true, layout: 'dashboard',
    title: function () { return 'MetLife delivery'; },
    subtitle: function () { return 'Reference for MetLife-owned validation after AIAE handover.'; },
    views: { delivery: { render: renderExternal } },
    defaultView: function () { return 'delivery'; },
    actions: actions
  });
})();
