/* AIAE Lead Nurturing - Acceptance: people decide whether the tested POC is accepted, deferred or rejected, with their reasons.
 * Only a person closes tickets; accepting the POC is that decision. */
(function () {
  'use strict';

  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;
  var LABEL = { accept: 'accepted', defer: 'deferred', reject: 'rejected' };

  function ui() { return AIAE.ui; }
  function D() { return AIAE.delivery; }
  function gate(ctx) { return ctx.sys.gates.acceptance; }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }
  function reviewed(ctx) { return ctx.lifecycle.milestonesComplete(ctx.sys, 'acceptance'); }
  function person(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'a person'; }
  function locked(ctx) { return gate(ctx).status === 'approved'; }

  function simState(ctx) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-acceptance-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: 'Nothing to accept yet', body: 'The acceptance decision opens after user testing is signed off.', actions: [{ label: 'Open user testing', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'uat') }] });
    if (ctx.sim === 'error') return R.errorState({ title: 'The evidence did not load', body: 'Nothing was changed. Try again.', retryAction: 'acceptance-retry' });
    return null;
  }

  function tiles(ctx) {
    var R = ui(), T = AIAE.testLib, UL = AIAE.uatLib;
    var last = T && T.lastRun(ctx.sys) || { passed: 0, total: T ? T.total(ctx.sys) : 0 };
    var counts = UL ? UL.counts(ctx.sys) : { passed: 0, total: 0, failed: 0 };
    return h`<div class="p-acceptance-tiles" data-tour="acceptance-tiles">
      ${R.kpiTile({ label: 'Test scenarios passed', value: last.passed + '/' + last.total })}
      ${R.kpiTile({ label: 'UAT cases passed', value: counts.passed + '/' + counts.total })}
      ${R.kpiTile({ label: 'UAT cases that did not pass', value: String(D().remainingDefects(ctx.sys).length) })}
      ${R.kpiTile({ label: 'Version', value: String((ctx.sys.revision && ctx.sys.revision.working) || 1) })}
    </div>`;
  }

  function defectsCard(ctx) {
    var R = ui(), list = D().remainingDefects(ctx.sys);
    return R.card({
      title: 'Defects still on the record', icon: 'bug', tour: 'acceptance-defects',
      body: list.length ? R.table({
        columns: [
          { key: 'id', label: 'UAT case', mono: true },
          { key: 'title', label: 'What failed', strong: true },
          { key: 'req', label: 'Requirement', render: function (r) { return r.req ? R.reqChip(r.req) : '—'; } },
          { key: 'outcome', label: 'Result', render: function (r) { return r.outcome === 'blocked' ? R.statusChip({ label: 'Blocked', tone: 'warning' }) : R.statusChip('failed'); } }
        ],
        rows: list, rowKey: 'id'
      }) : h`<p class="p-acceptance-note">Every UAT case passed. No defect is open.</p>`
    });
  }

  function ticketsCard(ctx) {
    var R = ui(), list = D().reviewTickets(ctx.sys), accepted = locked(ctx);
    return R.card({
      title: 'Azure Boards tickets', icon: 'azure', tour: 'acceptance-tickets',
      body: h`<p class="p-acceptance-note">${accepted
        ? 'You accepted the POC, so the tickets AIAE moved to Review are closed.'
        : (list.length ? U.plural(list.length, 'ticket') + ' ' + (list.length === 1 ? 'is' : 'are') + ' in Review. AIAE moved ' + (list.length === 1 ? 'it' : 'them') + ' there; AIAE never closes a ticket. Accepting the POC is your decision to close them.' : 'No ticket is in Review yet.')}</p>
        ${R.button({ label: 'Open Azure Boards', variant: 'secondary', size: 'sm', icon: 'azure', href: ctx.nav.href('boards', { sys: ctx.sys.id, view: 'work-items' }) })}`
    });
  }

  function conditionsCard(ctx) {
    var R = ui(), a = D().acceptance(ctx.sys);
    return R.card({
      title: 'Acceptance conditions', icon: 'list-check', tour: 'acceptance-conditions',
      body: locked(ctx)
        ? h`<p class="p-acceptance-note">${a.conditions || 'No conditions were recorded.'}</p>`
        : h`<form class="p-acceptance-form" data-form="acceptance-conditions">
            ${R.textarea({ name: 'conditions', label: 'Conditions that go with the acceptance (optional)', rows: 3, value: a.conditions || '', placeholder: 'For example: fix the open date-format defect before the next UAT round' })}
            <div>${R.button({ label: 'Save conditions', variant: 'secondary', size: 'sm', icon: 'save', type: 'submit' })}</div>
          </form>`
    });
  }

  function decisionBanner(ctx) {
    var R = ui(), a = D().acceptance(ctx.sys);
    if (locked(ctx)) return R.banner({ tone: 'success', title: 'POC accepted', body: 'Monitoring is open. Tickets in Review are closed because a person accepted the POC.', actions: [{ label: 'Open monitoring', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'monitor') }] });
    if (a.decision === 'defer' || a.decision === 'reject') {
      return R.banner({ tone: 'warning', title: 'POC ' + LABEL[a.decision] + ' by ' + person(a.by), body: 'Reason: ' + a.reason + '. Only the work that fixes the defects below is authorized; nothing else starts.', actions: [{ label: 'Reopen the decision', variant: 'secondary', icon: 'refresh', action: 'acceptance-reopen' }] });
    }
    return R.banner({ tone: 'info', title: 'A person decides', body: 'Review the final test evidence and the MetLife user testing results. Accept the POC, or defer or reject it with a reason. Accepting opens monitoring.' });
  }

  function approvalBar(ctx) {
    var ok = reviewed(ctx), a = D().acceptance(ctx.sys);
    return ui().gateBar(ctx, 'acceptance', {
      readiness: [{ label: 'Evidence and user testing results reviewed', ok: ok }],
      summary: a.decision === 'defer' || a.decision === 'reject' ? 'POC ' + LABEL[a.decision] + '. Reopen the decision to accept it.' : (ok ? 'Ready for the acceptance decision' : 'Review the evidence before deciding'),
      primaryLabel: 'Accept the POC',
      secondaryLabel: 'Defer or reject',
      tour: 'acceptance-decision',
      afterApprove: function (approvalCtx, result) {
        if (!result || !result.approved) return;
        mutate(approvalCtx, 'Record acceptance', function (sys) { D().decide(sys, 'accept', { by: approvalCtx.user && approvalCtx.user.id }); });
      }
    });
  }

  function render(ctx) {
    var simulated = simState(ctx);
    if (simulated) return simulated;
    var R = ui();
    var review = (reviewed(ctx) || locked(ctx)) ? '' : h`<div class="p-acceptance-review">${R.button({ label: 'I have reviewed the evidence and results', variant: 'secondary', icon: 'check', action: 'acceptance-review' })}</div>`;
    return h`<div class="p-acceptance-stack">${decisionBanner(ctx)}${tiles(ctx)}${defectsCard(ctx)}${ticketsCard(ctx)}${conditionsCard(ctx)}${review}</div>${approvalBar(ctx)}`;
  }

  function openDecision(ctx) {
    var R = ui();
    R.modal.open({
      title: 'Defer or reject the POC', size: 'md', icon: 'flag',
      body: h`<p>Say what you decide and why. Nothing is accepted, no ticket is closed, and only the work that fixes the open defects is authorized.</p>
        ${R.radioGroup({ name: 'decision', label: 'Decision', value: 'defer', options: [{ value: 'defer', label: 'Defer', help: 'Come back after the defects are fixed' }, { value: 'reject', label: 'Reject', help: 'Revisit the requirements or the build' }] })}
        ${R.textarea({ name: 'reason', label: 'Reason', rows: 3, placeholder: 'Why the POC is not accepted now' })}`,
      primary: { label: 'Record the decision' }, secondary: 'Cancel',
      onPrimary: function (data) { return String(data.reason || '').trim().length > 0; }
    }).then(function (v) {
      if (v !== 'primary') return;
      var data = R.modal.lastData || {}, decision = data.decision === 'reject' ? 'reject' : 'defer', reason = String(data.reason || '').trim();
      mutate(ctx, 'Record the acceptance decision', function (sys) { D().decide(sys, decision, { by: ctx.user && ctx.user.id, reason: reason }); });
      R.toast({ tone: 'info', text: 'POC ' + LABEL[decision] + '. The reason is on the record.' });
    });
  }

  function renderExternal(ctx) {
    return h`<div class="p-acceptance-stack" data-tour="acceptance-tiles">
      ${ui().banner({ tone: 'info', title: 'MetLife makes the POC acceptance decision', body: 'After AIAE handover, MetLife runs SIT, QA and UAT in its own environments. MetLife records test outcomes and decides whether to accept, defer or reject the POC outside AIAE. Send results back only when AIAE needs to correct the handed-over POC.' })}
      ${ui().card({ title: 'AIAE handover boundary', icon: 'package', body: h`<p>The candidate, generated test cases, release documents and evidence are handed over. AIAE has no SIT or UAT environment access and cannot approve MetLife testing or close MetLife tickets.</p>${ui().button({ label: 'View returned results', variant: 'secondary', href: ctx.nav.stageHref(ctx.sys, 'uat') })}` })}
    </div>`;
  }

  var actions = {
    'acceptance-review': function (ctx) {
      mutate(ctx, 'Review acceptance evidence', function (sys) { ctx.lifecycle.setMilestone(sys, 'acceptance', 'evidenceReviewed', 1); });
      ui().toast({ tone: 'success', text: 'Evidence marked as reviewed.' });
    },
    'acceptance-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); },
    'acceptance-reopen': function (ctx) {
      mutate(ctx, 'Reopen the acceptance decision', function (sys) { var a = D().acceptance(sys); a.decision = null; a.reason = ''; a.by = null; a.at = null; });
    },
    'gate-approve': function (ctx, element) {
      var a = D().acceptance(ctx.sys);
      if (a.decision === 'defer' || a.decision === 'reject') {
        ui().toast({ tone: 'warning', title: 'The POC is ' + LABEL[a.decision], text: 'Reopen the decision first if you want to accept it.' });
        return false;
      }
      return ui().approveGate(ctx, (element && element.getAttribute('data-gate')) || 'acceptance');
    },
    'gate-request-changes': function (ctx) { return openDecision(ctx); }
  };

  var forms = {
    'acceptance-conditions': function (ctx, form, data) {
      if (locked(ctx)) return;
      mutate(ctx, 'Save acceptance conditions', function (sys) { D().acceptance(sys).conditions = String(data.conditions || '').trim(); });
      ui().toast({ tone: 'success', text: 'Conditions saved.' });
    }
  };

  AIAE.page('acceptance', {
    stage: 'acceptance', stageLock: false, eyebrow: 'MetLife-owned activity · after AIAE handover', requiresSystem: true, layout: 'dashboard',
    title: function () { return 'Acceptance'; },
    subtitle: function () { return 'MetLife decides acceptance after its own SIT and UAT.'; },
    views: { decision: { render: renderExternal } },
    defaultView: function () { return 'decision'; },
    actions: actions, forms: forms
  });
})();
