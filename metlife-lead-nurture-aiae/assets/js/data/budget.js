/* AIAE Lead Management — data/budget.js. Time and budget stage: the sys.budget slice and the estimate helpers shared with
 * pages/budget.js. AIAE works the whole estimate out from the plan's task estimates and its own sample rate card: nobody types a
 * rate in. The Business Owner and the Budget Owner decide by approving the estimate or asking for changes. Every line says what
 * it is based on, and the figures are ranges and assumptions, never a promise or a guaranteed completion date. A rate set on an
 * older saved system is still honoured. Registration helpers only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  /* Checks and retests add this much to the typical task time. Shown on the page as an assumption. */
  var CAUTIOUS = 1.4;
  var CURRENCY = { JP: 'JPY', IN: 'INR' };
  /* AIAE's proposed sample rates per market (sample data, not MetLife prices). Shown on the page under "How AIAE priced this". */
  var RATE_CARD = {
    IN: { compute: 95, tokenRate: 6, tokensPerHour: 12, scansBase: 6000, scansPerTask: 250, services: 12000, pausedMonth: 1500 },
    JP: { compute: 1800, tokenRate: 110, tokensPerHour: 12, scansBase: 90000, scansPerTask: 4000, services: 180000, pausedMonth: 25000 }
  };
  var PAUSED_MONTHS_LOW = 3, PAUSED_MONTHS_HIGH = 6;

  function slice(sys) { return (sys && sys.budget) || { rates: {}, ratesBy: null, ratesAt: null, actuals: [] }; }
  function card(sys) { return RATE_CARD[sys && sys.market] || RATE_CARD.IN; }
  function hoursOf(estimate) {
    var m = /(\d+(?:\.\d+)?)\s*(h|day)/i.exec(estimate || '');
    return m ? Number(m[1]) * (m[2].toLowerCase() === 'day' ? 8 : 1) : 0;
  }
  function round1(n) { return Math.round(n * 10) / 10; }
  function num(v) { return v === null || v === undefined || v === '' || isNaN(Number(v)) ? null : Number(v); }
  function money(n, currency) { return (currency ? currency + ' ' : '') + Math.round(n).toLocaleString('en-US'); }

  /** Time and container hours for every task in the approved build plan. */
  function totals(sys) {
    var tasks = (AIAE.content(sys, 'plan') || {}).tasks || [];
    var all = 0, agent = 0;
    tasks.forEach(function (t) {
      var n = hoursOf(t.estimate);
      all += n;
      if (t.owner && t.owner.type === 'agent') agent += n;
    });
    return {
      tasks: tasks, count: tasks.length, factor: CAUTIOUS,
      typical: round1(all), cautious: round1(all * CAUTIOUS),
      containerTypical: round1(agent), containerCautious: round1(agent * CAUTIOUS)
    };
  }
  /** The cost lines. AIAE prices every one of them from the plan and its rate card; each is a low-to-high range with its basis. */
  function costs(sys) {
    var t = totals(sys), r = slice(sys).rates || {}, rc = card(sys), cur = CURRENCY[sys && sys.market] || 'INR';
    var ownCompute = num(r.compute), ownQty = num(r.tokensQty), ownRate = num(r.tokensRate), ownServices = num(r.services);
    var computeRate = ownCompute !== null ? ownCompute : rc.compute;
    var tokenRate = ownRate !== null ? ownRate : rc.tokenRate;
    var qtyLow = ownQty !== null ? ownQty : Math.round(t.containerTypical * rc.tokensPerHour);
    var qtyHigh = ownQty !== null ? ownQty : Math.round(t.containerCautious * rc.tokensPerHour);
    var scans = rc.scansBase + rc.scansPerTask * t.count;
    var services = ownServices !== null ? ownServices : rc.services;
    var lines = [
      { id: 'compute', item: 'Container compute', basis: t.containerTypical + ' to ' + t.containerCautious + ' dev-container hours at ' + money(computeRate, cur) + ' per hour',
        low: computeRate * t.containerTypical, high: computeRate * t.containerCautious },
      { id: 'tokens', item: 'MetIQ token use', basis: 'About ' + qtyLow + ' to ' + qtyHigh + ' thousand tokens at ' + money(tokenRate, cur) + ' per thousand',
        low: qtyLow * tokenRate, high: qtyHigh * tokenRate },
      { id: 'security', item: 'Security tooling (scans)', basis: 'SonarQube, Veracode, container and dependency scans across ' + t.count + ' tasks',
        low: scans, high: scans },
      { id: 'services', item: 'Registry and other services', basis: 'Registry, build storage and pipeline minutes for the whole delivery',
        low: services, high: services },
      { id: 'paused', item: 'Paused storage after handover', basis: 'The dev environment is paused and kept for ' + PAUSED_MONTHS_LOW + ' to ' + PAUSED_MONTHS_HIGH + ' months until a person decides to keep, resume or delete it. Nothing is deleted automatically.',
        low: rc.pausedMonth * PAUSED_MONTHS_LOW, high: rc.pausedMonth * PAUSED_MONTHS_HIGH }
    ];
    lines.forEach(function (l) { l.priced = true; l.source = 'aiae'; });
    return {
      lines: lines, allPriced: true, pricedCount: lines.length, currency: cur, proposed: true,
      rates: [
        { label: 'Container compute', value: money(computeRate, cur) + ' per dev-container hour' },
        { label: 'MetIQ tokens', value: money(tokenRate, cur) + ' per thousand tokens, about ' + rc.tokensPerHour + ' thousand per agent hour' },
        { label: 'Security tooling', value: money(rc.scansBase, cur) + ' plus ' + money(rc.scansPerTask, cur) + ' per task' },
        { label: 'Registry and other services', value: money(services, cur) + ' for the whole delivery' },
        { label: 'Paused storage', value: money(rc.pausedMonth, cur) + ' per month' }
      ],
      totalLow: lines.reduce(function (a, l) { return a + l.low; }, 0),
      totalHigh: lines.reduce(function (a, l) { return a + l.high; }, 0)
    };
  }
  /* Kept for older saved systems: a rate set here overrides AIAE's proposal. The page no longer offers a form for it. */
  function setRates(sys, values, by, at) {
    var b = sys.budget = sys.budget || slice(sys);
    b.rates = b.rates || {};
    ['compute', 'tokensQty', 'tokensRate', 'services'].forEach(function (k) { if (k in values) b.rates[k] = num(values[k]); });
    b.ratesBy = by || null;
    b.ratesAt = at || Date.now();
  }
  /** Actuals recorded after each completed task, used to refresh the forecast. */
  function actuals(sys) {
    var t = totals(sys), done = (slice(sys).actuals || []);
    var hours = done.reduce(function (a, x) { return a + (Number(x.hours) || 0); }, 0);
    var planned = done.reduce(function (a, x) { var task = t.tasks.filter(function (y) { return y.id === x.task; })[0]; return a + (task ? hoursOf(task.estimate) : 0); }, 0);
    return { done: done.length, total: t.count, hours: round1(hours), plannedHours: round1(planned) };
  }

  AIAE.budgetLib = { totals: totals, costs: costs, money: money, setRates: setRates, actuals: actuals, hoursOf: hoursOf, CAUTIOUS: CAUTIOUS };
  AIAE.defineStageInit('budget', function () { return { rates: { compute: null, tokensQty: null, tokensRate: null, services: null }, ratesBy: null, ratesAt: null, actuals: [] }; });
})();
