/* AIAE Lead Management — script loader. The only <script> tag in each page.
 * Injects the ordered manifest with async=false so scripts run in order and work from file://.
 * Do not edit without updating docs/CONTRACT.md §1. */
(function () {
  'use strict';
  var self = document.currentScript;
  var base = self.src.replace(/load\.js(\?.*)?$/, '');
  var revision = '20261216-9';
  var page = (document.body && document.body.getAttribute('data-page')) || 'index';
  if (page === 'go-live') {
    var handoverRoute = new URL('test.html', window.location.href);
    handoverRoute.search = window.location.search;
    handoverRoute.hash = window.location.hash;
    if (/^#\??[^#]*=/.test(handoverRoute.hash)) {
      var handoverParams = new URLSearchParams(handoverRoute.hash.replace(/^#\??/, ''));
      handoverParams.set('view', 'handover');
      handoverRoute.hash = handoverParams.toString();
    }
    handoverRoute.searchParams.set('view', 'handover');
    window.location.replace(handoverRoute.href);
    return;
  }
  var files = [
    'core.js', 'a11y.js', 'widgets/icons.js',
    'data/markets.js', 'data/people.js', 'data/workspaces.js', 'data/agents.js', 'data/glossary.js',
    'data/coach.js', 'data/templates.js', 'data/documents.js', 'data/japan-documents.js', 'data/systems.js',
    'data/context.js', 'data/understanding.js', 'data/requirements.js', 'data/preview-fixtures.js', 'data/data-design.js', 'data/design.js', 'data/access.js',
    'data/prototype-screens.js', 'data/plan.js', 'data/budget.js', 'data/build.js', 'data/boards.js', 'data/test.js', 'data/test-reference.js',
    'data/uat.js', 'data/golive.js', 'data/golive-reference.js', 'data/delivery.js', 'data/ops.js', 'data/changes.js', 'data/india.js',
    'data/synthetic-data.js', 'data/workflow.js', 'data/delivery-runtime.js', 'data/delivery-build.js', 'data/assistant.js', 'data/admin.js', 'data/tour-steps.js',
    'data/japan-reference.js', 'data/source-workbook-previews.js', 'model.js', 'data/project-audit.js', 'jobs.js', 'components.js', 'widgets/context-help.js', 'chat.js',
    'widgets/charts.js', 'widgets/diagram.js', 'widgets/doc-viewer.js', 'widgets/flow-lanes.js',
    'widgets/mapping-canvas.js', 'widgets/erd.js', 'widgets/architecture.js', 'widgets/access-register.js',
    'widgets/prototype-player.js', 'widgets/diff-viewer.js', 'widgets/code-editor.js',
    'widgets/stage-versions.js', 'shell.js', 'tour.js'
  ];
  // Domain models stay shared because approval dependencies span stages. Rendering widgets are page-scoped.
  var widgetPages = {
    'data/source-workbook-previews.js':['data'],
    'widgets/diagram.js':['data','design','prototype','build','test'],
    'widgets/flow-lanes.js':['data'],
    'widgets/mapping-canvas.js':['data'],
    'widgets/erd.js':['data'],
    'widgets/architecture.js':['design','build','test'],
    'widgets/access-register.js':['design'],
    'widgets/prototype-player.js':['design','prototype'],
    'widgets/diff-viewer.js':['build','test','change'],
    'widgets/code-editor.js':['build','test']
  };
  files = files.filter(function (file) { return !widgetPages[file] || widgetPages[file].indexOf(page) !== -1; });
  var PAGE_KEYS = ['index', 'systems', 'new-system', 'system', 'workspace', 'approvals', 'admin', 'boards', 'context',
    'requirements', 'data', 'cases', 'interactive-prototype', 'synthetic-data', 'design', 'plan', 'budget', 'build', 'test', 'go-live', 'enterprise', 'uat', 'acceptance', 'operations', 'change', 'prototype', 'improvements'];
  if (['improvements','system','systems'].includes(page)) files.push('data/improvements.js');
  if (page === 'system') files.push('pages/improvements.js');
  if (page === 'data' || page === 'cases') files.push('pages/test-cases.js');
  if (page === 'test') files.push('widgets/handover.js', 'data/uat-responses.js', 'widgets/uat-responses.js');
  if (page === 'build' || page === 'test') files.push('../vendor/jszip/jszip.min.js', 'widgets/delivery-code.js', 'data/delivery-artifacts.js');
  if (page === 'prototype') files.push('widgets/japan-prototype.js');
  if (page === 'test') files.push('../vendor/sheetjs/xlsx.full.min.js');
  if (page === 'new-system') files.push('../vendor/jszip/jszip.min.js');
  if (PAGE_KEYS.indexOf(page) !== -1) files.push('pages/' + page + '.js');
  files.push('boot.js');
  window.AIAE_LOAD = { base: base, page: page, revision: revision, files: files, loaded: [], failed: [] };
  files.forEach(function (f) {
    var s = document.createElement('script');
    s.src = base + f + '?v=' + revision;
    s.async = false;
    s.onload = function () { window.AIAE_LOAD.loaded.push(f); };
    s.onerror = function () { window.AIAE_LOAD.failed.push(f); console.error('AIAE: failed to load ' + f); };
    document.body.appendChild(s);
  });
})();
