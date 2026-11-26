/* AIAE Lead Management — widgets/access-register.js. Read-only access needs and human-reported MetLife approvals.
 * AIAE prepares ticket text but never submits or monitors MetLife support tickets. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }

  var GATE_LABEL = { '01c': '01c Baseline', '06b': '06b Preview', '06c': '06c Preview review', '06d': '06d Tool access', '10': '10 Dev environment', '10a': '10a System route', '14': '14 MetLife test' };

  function render(sys, o) {
    o = o || {};
    var K = AIAE.accessKit;
    var list = K.register(sys).filter(function (x) { return !o.previewOnly || x.preview; });
    var c = { total: list.length, verified: list.filter(function (x) { return x.status === 'verified-grant'; }).length };
    var rows = list.map(function (it) {
      var st = K.STATUS[it.status] || K.STATUS['not-requested'];
      var detail = it.status === 'verified-grant'
        ? h`<span class="p-access__scope">${it.scope}</span><span class="u-subtle">${it.sample ? 'Sample grant · ' : ''}expires ${U.fmtDate(it.expires, sys.market)}</span>`
        : h`<span class="p-access__scope">${it.scope}</span>${it.leadTimeDays ? h`<span class="u-subtle">Allow at least ${it.leadTimeDays} days.</span>` : ''}`;
      return h`<tr data-status="${it.status}">
        <th scope="row"><span class="p-access__label">${it.label}</span>${it.preview ? ui().tag({ label: 'Needed for the preview', icon: 'eye' }) : ''}</th>
        <td>${it.owner}</td>
        <td>${GATE_LABEL[it.gate] || it.gate}</td>
        <td>${ui().statusChip({ label: st.label, tone: st.tone })}</td>
        <td class="p-access__detail">${detail}</td>
      </tr>`;
    });
    return h`<section class="p-access" data-tour="${o.tour || 'access-register'}" aria-labelledby="p-access-h">
      <header class="p-access__head">
        <div><h2 id="p-access-h">Access register</h2>
          <p>Access this system needs, by MetLife owner and first use. ${c.verified} of ${c.total} have MetLife approval recorded or demo sample access.</p></div>
        ${K.registerAccepted(sys) ? ui().statusChip({ label: 'Register accepted with the architecture', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Accepted when the system architecture is approved', tone: 'neutral' })}
      </header>
      ${ui().banner({ tone: 'info', title: 'MetLife IT handles support outside AIAE', body: 'AIAE prepares the request text. A MetLife person submits and follows up with support, then returns with approval and active access details. AIAE does not see the support queue. Missing confirmation holds only the affected work.' })}
      <div class="p-access__scroll"><table class="p-access__table">
        <thead><tr><th scope="col">Access</th><th scope="col">Owner</th><th scope="col">First needed</th><th scope="col">Status</th><th scope="col">Scope and expiry</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </section>`;
  }

  W.accessRegister = { render: render, GATE_LABEL: GATE_LABEL };
})();
