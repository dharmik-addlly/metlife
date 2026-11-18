/* Retired Hand over route. AIAE's own work ends with the Test stage: once final testing is done and the evidence report is ready,
 * the same report page shows the handover link. Earlier handover records (sys.golive, gates, documents) are kept unchanged. */
(function () {
  'use strict';
  var A = window.AIAE;
  function render(ctx) {
    return A.ui.emptyState({
      illustration: 'documents', boxed: true,
      title: 'Handover now starts from the evidence report',
      body: 'When final testing is done and the evidence report is ready, the same page shows the handover link. There is no separate Hand over stage. Earlier handover records are kept unchanged.',
      actions: [
        { label: 'Open the evidence report', href: ctx.nav.href('test', { sys: ctx.sys.id, view: 'evidence' }), variant: 'primary' },
        { label: 'Open overview', href: ctx.nav.href('system', { sys: ctx.sys.id, view: 'overview' }), variant: 'secondary' }
      ]
    });
  }
  A.page('go-live', {
    requiresSystem: true, coach: false,
    title: function () { return 'Hand over moved to the evidence report'; },
    subtitle: function () { return 'The handover link is shown on the Test evidence report.'; },
    views: { readiness: { render: render } },
    defaultView: function () { return 'readiness'; },
    actions: {}
  });
})();
