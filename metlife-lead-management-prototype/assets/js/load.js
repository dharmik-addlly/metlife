/* Self-contained Prototype V2 runtime, copied from the AIAE preview. */
(function () {
  'use strict';
  var revision = new URL(document.currentScript.src).search;
  var base = document.currentScript.src.replace(/load\.js(\?.*)?$/, '');
  var files = [
  "core.js",
  "product-loading.js",
  "a11y.js",
  "widgets/icons.js",
  "data/markets.js",
  "data/people.js",
  "data/workspaces.js",
  "data/agents.js",
  "data/glossary.js",
  "data/coach.js",
  "data/templates.js",
  "data/documents.js",
  "data/japan-documents.js",
  "data/systems.js",
  "data/context.js",
  "data/understanding.js",
  "data/requirements.js",
  "data/preview-fixtures.js",
  "data/data-design.js",
  "data/design.js",
  "data/access.js",
  "data/prototype-screens.js",
  "data/plan.js",
  "data/budget.js",
  "data/build.js",
  "data/boards.js",
  "data/test.js",
  "data/test-reference.js",
  "data/uat.js",
  "data/golive.js",
  "data/golive-reference.js",
  "data/delivery.js",
  "data/ops.js",
  "data/changes.js",
  "data/synthetic-data.js",
  "data/workflow.js",
  "data/delivery-runtime.js",
  "data/delivery-build.js",
  "data/assistant.js",
  "data/admin.js",
  "data/s1-tour.js",
  "data/tour-steps.js",
  "data/japan-reference.js",
  "model.js",
  "jobs.js",
  "components.js",
  "widgets/context-help.js",
  "chat.js",
  "widgets/charts.js",
  "widgets/diagram.js",
  "widgets/doc-viewer.js",
  "shell.js",
  "tour.js",
  "data/japan-dataset.js",
  "data/japan-email-catalog.js",
  "data/japan-interface-labels.js",
  "widgets/japan-storage.js",
  "widgets/japan-prototype.js",
  "pages/prototype.js",
  "boot.js"
];
  window.AIAE_LOAD = {base:base, page:'prototype', files:files, loaded:[], failed:[]};
  files.forEach(function (file) {
    var script=document.createElement('script');
    script.src=base+file+revision; script.async=false;
    script.onload=function(){window.AIAE_LOAD.loaded.push(file);};
    script.onerror=function(){window.AIAE_LOAD.failed.push(file);console.error('Failed to load '+file);window.metlifeStartupError();};
    document.body.appendChild(script);
  });
})();
