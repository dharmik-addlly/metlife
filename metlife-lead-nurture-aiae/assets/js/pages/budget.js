/* AIAE Lead Nurturing - Time and budget: the estimate for all approved tasks, approved before any coding starts. */
(function () {
  'use strict';

  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html;

  function ui() { return AIAE.ui; }
  function B() { return AIAE.budgetLib; }
  function gate(ctx) { return ctx.sys.gates.budget; }
  function fmtHours(n) { return n + ' h'; }
  function mutate(ctx, label, fn) { ctx.store.commit(label, function (state) { fn(state.systems[ctx.sys.id]); }); }
  function person(id) { var p = id ? AIAE.person(id) : null; return p ? p.name : 'the Budget Owner'; }
  function locked(ctx) { return gate(ctx).status === 'approved'; }

  function simState(ctx) {
    var R = ui();
    if (ctx.sim === 'loading') return h`<div class="p-budget-stack">${R.skeleton({ kind: 'tiles', count: 4 })}${R.skeleton({ kind: 'card', count: 2 })}</div>`;
    if (ctx.sim === 'empty') return R.emptyState({ illustration: 'documents', boxed: true, title: 'No estimate yet', body: 'The estimate appears after the build plan is approved.', actions: [{ label: 'Open the build plan', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'plan') }] });
    if (ctx.sim === 'error') return R.errorState({ title: 'The estimate did not load', body: 'Nothing was changed. Try again.', retryAction: 'budget-retry' });
    return null;
  }

  function tiles(t) {
    var R = ui();
    return h`<div class="p-budget-tiles" data-tour="budget-tiles">
      ${R.kpiTile({ label: 'Approved tasks', value: String(t.count) })}
      ${R.kpiTile({ label: 'Typical working time', value: fmtHours(t.typical) })}
      ${R.kpiTile({ label: 'Cautious working time', value: fmtHours(t.cautious), hint: 'Typical × ' + t.factor + ' for checks and retests' })}
      ${R.kpiTile({ label: 'Dev-container hours', value: fmtHours(t.containerTypical) + ' to ' + fmtHours(t.containerCautious), hint: 'From creation to removal' })}
    </div>`;
  }

  function taskTable(t) {
    var R = ui();
    return R.card({
      title: 'Task estimates', icon: 'list-check', tour: 'budget-tasks',
      body: R.table({
        columns: [
          { key: 'id', label: 'Task', mono: true },
          { key: 'title', label: 'What it does', strong: true },
          { key: 'who', label: 'Done by', render: function (r) { return r.owner && r.owner.type === 'human' ? 'A person' : 'AIAE'; } },
          { key: 'estimate', label: 'Typical time', numeric: true }
        ],
        rows: t.tasks, rowKey: 'id', empty: 'The build plan has no tasks yet.'
      })
    });
  }

  function costCard(ctx) {
    var R = ui(), c = B().costs(ctx.sys), money = function (n) { return B().money(n, c.currency); };
    var rows = c.lines.map(function (l) {
      return { id: l.id, item: l.item, basis: l.basis, range: l.low === l.high ? money(l.low) : money(l.low) + ' to ' + money(l.high) };
    });
    var total = h`<p class="p-budget-total"><strong>Estimated total</strong><span>${c.totalLow === c.totalHigh ? money(c.totalLow) : money(c.totalLow) + ' to ' + money(c.totalHigh)}</span></p>`;
    var how = h`<details class="p-budget-how"><summary>How AIAE priced this</summary>${R.dl(c.rates)}<p class="p-budget-note">These are AIAE’s proposed sample rates, not MetLife prices. They are estimates and ranges, not a promise: there is no guaranteed completion date.</p></details>`;
    return R.card({
      title: 'Itemized cost', icon: 'package', tour: 'budget-cost',
      body: h`${R.table({
        columns: [{ key: 'item', label: 'Item', strong: true }, { key: 'basis', label: 'Based on' }, { key: 'range', label: 'Cost', numeric: true }],
        rows: rows, rowKey: 'id'
      })}${total}<p class="p-budget-note">AIAE worked out every line from the approved plan. Nobody types a rate in: the Business Owner and the Budget Owner decide by approving the estimate or asking for changes.</p>${how}`
    });
  }

  function actualsCard(ctx) {
    var R = ui(), a = B().actuals(ctx.sys);
    return R.card({
      title: 'Forecast and actuals', icon: 'refresh', tour: 'budget-actuals',
      body: h`<p class="p-budget-note">After each completed task, AIAE records its real time and refreshes this forecast, so the approved estimate is never left to drift.</p>
        ${R.dl([
          { label: 'Tasks completed', value: a.done + ' of ' + a.total },
          { label: 'Actual time so far', value: a.done ? fmtHours(a.hours) + ' against ' + fmtHours(a.plannedHours) + ' planned' : 'Starts when the first task completes' }
        ])}`
    });
  }

  function approvalBar(ctx) {
    var reviewed = ctx.lifecycle.milestonesComplete(ctx.sys, 'budget');
    return ui().gateBar(ctx, 'budget', {
      readiness: [{ label: 'Time and budget estimate reviewed', ok: reviewed }],
      summary: reviewed ? 'Estimate reviewed' : 'Review the estimate before approving',
      primaryLabel: 'Approve time and budget',
      secondaryLabel: 'Request changes',
      tour: 'budget-decision'
    });
  }

  function render(ctx) {
    var simulated = simState(ctx);
    if (simulated) return simulated;
    var R = ui();
    var t = B().totals(ctx.sys);
    var reviewed = ctx.lifecycle.milestonesComplete(ctx.sys, 'budget');
    var banner = locked(ctx)
      ? R.banner({ tone: 'success', title: 'Time and budget approved', body: 'Coding can start. The forecast is refreshed with actual results after each completed task.', actions: [{ label: 'Start build', variant: 'primary', iconRight: 'arrow-right', href: ctx.nav.stageHref(ctx.sys, 'build') }] })
      : R.banner({ tone: 'ai', title: 'AIAE estimated all ' + t.count + ' approved tasks', body: 'Check the time range, the dev-container hours and the cost lines AIAE priced. The Business Owner and the Budget Owner approve, or ask for changes, before any coding starts.' });
    var review = (reviewed || locked(ctx)) ? '' : h`<div class="p-budget-review">${R.button({ label: 'I have reviewed the estimate', variant: 'secondary', icon: 'check', action: 'budget-review' })}</div>`;
    return h`<div class="p-budget-stack">${banner}${tiles(t)}${taskTable(t)}${costCard(ctx)}${actualsCard(ctx)}${review}</div>${approvalBar(ctx)}`;
  }

  var actions = {
    'budget-review': function (ctx) {
      mutate(ctx, 'Review time and budget', function (sys) { ctx.lifecycle.setMilestone(sys, 'budget', 'estimateReviewed', 1); });
      ui().toast({ tone: 'success', text: 'Estimate marked as reviewed.' });
    },
    'budget-retry': function (ctx) { ctx.nav.setView(null, { sim: null }); },
    'gate-approve': function (ctx, element) {
      return ui().approveGate(ctx, (element && element.getAttribute('data-gate')) || 'budget');
    },
    'gate-request-changes': function (ctx, element) {
      return ui().requestChangesSheet(ctx, (element && element.getAttribute('data-gate')) || 'budget', {
        topic: 'Delivery time and budget', title: 'Request changes to time and budget',
        chips: ['Reduce the scope to fit the time', 'Add capacity for retests', 'Price the dev containers separately', 'Re-estimate after the first task']
      });
    }
  };

  AIAE.page('budget', {
    stage: 'budget', requiresSystem: true, layout: 'dashboard',
    title: function () { return 'Delivery time and budget'; },
    subtitle: function () { return 'AIAE estimates all approved tasks, dev-container use and cost; people approve before any coding starts.'; },
    views: { budget: { render: render } },
    defaultView: function () { return 'budget'; },
    actions: actions
  });
})();
