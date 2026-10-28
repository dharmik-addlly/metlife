/* AIAE Lead Nurturing — widgets/access-register.js. v2.2 stage 04a access register (also reused by the IT requests work, stage 06a).
 *   AIAE.widgets.accessRegister.render(sys, { action:'design-access-set', editable:true, previewOnly:false, tour:'access-register' }) → SafeHTML
 * Lists every access the system needs by owner and the gate that first uses it. Statuses: not-requested · requested · verified-grant · blocked.
 * "A ticket or setup claim is not a verified grant": only a recorded, scoped, expiring grant counts. Sample data: nothing calls MetLife systems. */
(function () {
  'use strict';
  var AIAE = window.AIAE = window.AIAE || {};
  var U = AIAE.util;
  var h = U.html;
  var W = AIAE.widgets = AIAE.widgets || {};
  function ui() { return AIAE.ui || {}; }

  var GATE_LABEL = { '01c': '01c Baseline', '06b': '06b Preview', '06c': '06c Preview review', '06d': '06d Tool access', '10': '10 Dev environment', '10a': '10a System route', '14': '14 MetLife test' };

  function actionsFor(it, action) {
    var a = function (label, status, variant) {
      return ui().button({ label: label, variant: variant || 'secondary', size: 'sm', action: action, data: { id: it.id, status: status } });
    };
    if (it.status === 'not-requested') return a('Mark requested', 'requested');
    if (it.status === 'requested') return h`${a('Record verified grant', 'verified-grant', 'primary')}${a('Blocked', 'blocked', 'tertiary')}`;
    if (it.status === 'blocked') return a('Request again', 'requested');
    return '';
  }

  function render(sys, o) {
    o = o || {};
    var K = AIAE.accessKit, action = o.action || 'design-access-set';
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
        ${o.editable === false ? '' : h`<td class="p-access__act">${actionsFor(it, action)}</td>`}
      </tr>`;
    });
    return h`<section class="p-access" data-tour="${o.tour || 'access-register'}" aria-labelledby="p-access-h">
      <header class="p-access__head">
        <div><h2 id="p-access-h">Access register</h2>
          <p>Every tool and service access this system needs, by owner and the gate that first uses it. ${c.verified} of ${c.total} are verified grants.</p></div>
        ${K.registerAccepted(sys) ? ui().statusChip({ label: 'Register accepted with the architecture', tone: 'success', icon: 'check' }) : ui().statusChip({ label: 'Accepted when the system architecture is approved', tone: 'neutral' })}
      </header>
      ${ui().banner({ tone: 'info', title: 'A ticket or setup claim is not a verified grant', body: 'AIAE records who owns each access and verifies the grant (identity, scope and expiry) before the stage that needs it. Missing access holds only the affected work. Design approval does not grant data access or permission to deploy infrastructure.' })}
      <div class="p-access__scroll"><table class="p-access__table">
        <thead><tr><th scope="col">Access</th><th scope="col">Owner</th><th scope="col">First needed</th><th scope="col">Status</th><th scope="col">Scope and expiry</th>${o.editable === false ? '' : h`<th scope="col"><span class="sr-only">Actions</span></th>`}</tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </section>`;
  }

  W.accessRegister = { render: render, GATE_LABEL: GATE_LABEL };
})();
