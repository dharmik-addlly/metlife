#!/usr/bin/env node
'use strict';

// Usage: node metlife-lead-nurture-aiae/dev/capture-full-pages.js [output-directory] [step ...]
// Requires Node 22+ and Chrome or Edge. Uses the local, seeded AIAE prototype.
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const additionalScreens = require('./capture-scenarios');

const width = 1365;
const height = 681;
const root = path.resolve(__dirname, '..');
// Keep the numbered walkthrough and publish the same captures beside the related scenarios.
const walkthrough = [
  ['01_Sign_in', 'index.html?view=sign-in&sim=signedout', '#login-form, [data-tour="login-form"]', 'Workspace/Sign_in'],
  ['02_Workspace', 'systems.html?ws=ws-jp-digital-sales&at=synthetic.review', 'main a[href*="sys=jp-newsletter"]', 'Workspace/Projects_overview'],
  ['03_Input', 'new-system.html?step=start', '[data-tour="start-checklist"]', 'Workspace/Project_setup_inputs'],
  ['04_Input - 1', 'new-system.html?step=start', '[data-tour="start-checklist"] [data-action="wz-clear"]', 'Workspace/Project_setup_sample_inputs'],
  ['05_Approvers', 'new-system.html?step=people', '[data-tour="approvers"]', 'Workspace/Project_setup_approvers'],
  ['06_Repository', 'new-system.html?step=repository', '[data-tour="repo-card"]', 'Workspace/Project_setup_repository'],
  ['07_Clarification_questions', 'context.html?view=conversation&at=setup.created', '[data-tour="clarification-form"]', 'Context/Clarification_questions'],
  ['08_Review', 'context.html?view=analysis&at=context.documents', '[data-tour="context-package"]', 'Context/Review_overview'],
  ['09_Context_package', 'context.html?view=package&at=context.documents', '[data-tour="context-gate"]', 'Context/Context_package'],
  ['10_Requirements', 'requirements.html?view=review&at=requirements.review', '[data-tour="requirements-list"]', 'Requirements/Requirements_list'],
  ['12_Field_mapping', 'data.html?view=mapping&at=data.mapping', '#data-mapping-panel-excel table', 'Data_design/Field_mapping_table'],
  ['14_Data_flow', 'data.html?view=flow&at=data.mapping', '[data-tour="lead-flow"]'],
  ['15_ER_diagram', 'data.html?view=model&at=data.model', '[data-tour="erd"]', 'Data_design/ER_diagram'],
  ['16_Infrastructure_architecture', 'design.html?view=architecture&at=design.done&kind=infra', '.architecture-modern[data-kind="infrastructure"] .d-canvas', 'Solution_design/Infrastructure_architecture'],
  ['17_AI_architecture', 'design.html?view=architecture&at=design.done&kind=ai', '.architecture-modern[data-kind="ai"] .d-canvas', 'Solution_design/AI_architecture'],
  ['18_Test_cases', 'cases.html?view=cases&at=design.done', '[data-action="cases-toggle-feature"]', 'Test_cases/Test_cases_list'],
  ['19_Interactive_prototype', 'interactive-prototype.html?view=prototype&at=synthetic.approved&surface=admin', '.prototype-launch img[src*="admin-prototype"]', 'Interactive_preview/Admin_Portal_tab_hover'],
  ['20_Synthetic_Test_data', 'synthetic-data.html?view=data&at=synthetic.review', '[data-tour="synthetic-preview"]', 'Synthetic_test_data/Generated_dataset'],
  ['22_Implementation_plan', 'plan.html?view=plan&at=plan.review', '[data-tour="requirement-plan"]', 'Implementation_plan/Plan_overview'],
  ['23_Implementation_plan - 1', 'plan.html?view=plan&at=plan.review&task=T-01', '.s-task-review__details', 'Implementation_plan/Task_details'],
  ['24_Implementation_plan - 2', 'plan.html?view=plan&at=plan.review&task=T-01', '.s-task-review--split', 'Implementation_plan/Task_conversation'],
  ['25_Build', 'build.html?view=build&at=build.running&delivery=building', '[data-tour="build-page-intro"]', 'Build/Build_in_progress'],
  ['26_Application_testing', 'test.html?view=final&at=test.fixed&delivery=passed', '[data-tour="final-testing"]', 'Application_testing/Testing_overview'],
  ['27_Application_testing - 1', 'test.html?view=evidence&at=test.evidence&delivery=evidence', '[data-result-rows] tr', 'Application_testing/Test_evidence_overview'],
  ['28_Handover', 'test.html?view=handover&at=test.evidence&delivery=handover', '[data-tour="handover-package"] [data-tour="handover-uat"]', 'Handover/00_Handover_pack'],
];
const screenshots = [
  ...walkthrough.map(([name, url, selector, groupedName]) => ({ name, url, selector, groupedName })),
  ...additionalScreens.map(([name, url, selector, actions]) => ({ name, url, selector, actions })),
].map((screen, index) => ({ ...screen, step: index + 1 }));

function route({ step, url }) {
  const [page, query] = url.split('?');
  const params = new URLSearchParams({ capture: step, coach: '0' });
  for (const [key, value] of new URLSearchParams(query)) params.set(key, value);
  if (page === 'new-system.html') {
    params.set('ws', 'ws-jp-digital-sales');
    params.set('u', '1');
  }
  if (params.has('at')) {
    if (!params.has('sys')) params.set('sys', 'jp-newsletter');
    params.set('u', '1');
    params.set('preview', '1');
    params.set('freeze', '1');
  }
  return `${page}?${params}`;
}

// Serialized for the existing smoke runner's browser-side evaluation.
async function prepareScreenshot(scenarios) {
  const params = new URL(location.href).searchParams;
  const step = Number(params.get('capture'));
  const { name, selector, actions } = scenarios[step];
  const planConversation = name === '24_Implementation_plan - 2';
  const planDetails = name === '23_Implementation_plan - 1' || planConversation;
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const visible = selector => Array.from(document.querySelectorAll(selector)).find(element => element.checkVisibility());
  const waitFor = async (selector, enabled = false) => {
    for (let attempt = 0; attempt < 80; attempt++) {
      const element = visible(selector);
      if (element && (!enabled || !element.disabled)) return element;
      await pause(75);
    }
    throw new Error(`Expected ${enabled ? 'enabled control' : 'visible content'} ${selector}`);
  };
  const click = async selector => (await waitFor(selector, true)).click();
  if (name === '04_Input - 1') await click('[data-action="wz-samples"]');
  if (planConversation) await click('[data-action="shell-task-conversation"]');
  for (const [target, value] of actions || []) {
    if (target === 'aiae-admin') {
      await waitFor('main');
      AIAE.store.session().userId = value || 'p-admin';
      AIAE.rerender();
    } else if (target === 'aiae-saved-project') {
      await waitFor('main');
      AIAE.preview = false;
      AIAE.jobs.stopTimers();
      AIAE.rerender();
    } else if (target === 'portal-sign-in') {
      await waitFor('form[data-kind="login"], .jp-app');
      const login = visible('form[data-kind="login"]');
      if (login) {
        login.elements.email.value = value;
        login.elements.password.value = 'Demo123!';
        login.requestSubmit();
      }
    } else if (target === 'portal-screen') {
      const [screen, id] = value.split(':');
      AIAE.japanPrototype.go(AIAE.ctx(), screen, id);
    } else if (target === 'portal-scenario-lead') {
      const context = AIAE.ctx();
      const lead = AIAE.japanPrototype.state(context).leads.find(item => item.scenario === value && item.id.startsWith('JP-'));
      if (!lead) throw new Error(`Missing sample lead for ${value}`);
      AIAE.japanPrototype.go(context, 'lead', lead.id);
    } else if (target === 'portal-application-details') {
      const context = AIAE.ctx();
      const application = AIAE.japanPrototype.state(context).applications.find(item => item.outcome === 'Pending');
      if (!application) throw new Error('Missing a pending sample application');
      AIAE.japanPrototype.go(context, 'applications', application.lead);
    } else if (target === 'portal-demo-user') {
      if (visible('[data-command="member-select"][data-id="capture-user@example.test"]')) continue;
      if (!visible('form[data-kind="member-create"]')) await click('[data-command="member-new"]');
      const form = await waitFor('form[data-kind="member-create"]');
      form.elements.name.value = 'Sample workspace user';
      form.elements.email.value = 'capture-user@example.test';
      form.elements.password.value = 'Screenshot-Demo-2026';
      form.elements.role.value = 'Viewer';
      form.elements.access.value = 'Active';
      form.requestSubmit();
    } else if (target === 'aiae-uat-response') {
      await waitFor('.uat-responses-page');
      const context = AIAE.ctx();
      const model = AIAE.uatResponses;
      const sample = AIAE.deliveryBuild.sample(context.sys);
      const rows = AIAE.workflow.businessUat(context.sys);
      if (!rows.length || !sample) throw new Error('The sample handover has no Business UAT cases');
      AIAE.preview = false;
      context.sys.deliveryFinal = sample.final;
      context.sys.gates.uatRelease.status = 'approved';
      AIAE.deliveryArtifacts.handoverAvailable = () => true;
      AIAE.workflow.businessUat = () => rows;
      AIAE.jobs.stopTimers();
      AIAE.rerender();
      if (value === 'upload') continue;
      const file = await waitFor('#uat-response-file');
      const [first, second] = model.source(context.sys).rows;
      const csv = `Test case,Result,Actual result,Tested by\n${first.testCase},Failed,The sample result needs follow-up,Demo tester\n${second.testCase},Passed,The expected result was reproduced,Demo tester`;
      const transfer = new DataTransfer();
      transfer.items.add(new File([csv], 'sample-uat-results.csv', { type: 'text/csv' }));
      file.files = transfer.files;
      file.form.requestSubmit();
      await waitFor('.uat-response-report');
    } else if (target === 'aiae-log-sample') {
      const form = await waitFor('[data-form="imp-import"]');
      const transfer = new DataTransfer();
      transfer.items.add(new File([value], 'sample-lead-management.log', { type: 'text/plain' }));
      form.elements.file.files = transfer.files;
      form.requestSubmit();
      await waitFor('[data-tour="improvement-artifact"]');
    } else if (value === undefined) {
      await click(target);
    } else {
      const field = await waitFor(target, true);
      if (field.matches('input[type="checkbox"]')) {
        if (field.checked !== value) field.click();
      } else {
        field.value = value;
        field.dispatchEvent(new Event(field.matches('select') ? 'change' : 'input', { bubbles: true }));
      }
    }
    await window.AIAE?.productLoading?.idle();
    await frame();
  }
  await waitFor(selector);
  if (params.has('tourId') && AIAE.tour.activeStep()?.id !== params.get('tourId')) {
    throw new Error(`The walkthrough did not open ${params.get('tourId')}`);
  }
  await document.fonts.ready;
  await frame();
  await frame();

  // Let scrollable content and sticky footers take their natural place in the image.
  document.getElementById('s-tour')?.style.setProperty('display', 'none', 'important');
  if (name === '10_Requirements') document.querySelector('.s-col').style.height = 'auto';
  // Keep approval bars at the end of the content even if Chrome's capture triggers a re-render.
  const captureStyle = document.createElement('style');
  captureStyle.textContent = `
    .delivery-decision,
    .p-plan-review, [data-tour="context-gate"], [data-tour="synthetic-decision"], [data-tour="prototype-decision"] {
      position: static !important;
    }
    .delivery-result-table, .jp-lead-config {
      max-height: none !important;
    }
    .jp-lead-config {
      position: static !important;
    }`;
  if (planDetails) {
    const drawer = document.querySelector('.s-drawer');
    Object.assign(drawer.style, { position: 'static', width: planConversation ? '600px' : '400px', height: 'auto', animation: 'none' });
    for (const panel of drawer.querySelectorAll('.s-task-review, .s-ask')) panel.style.height = 'auto';
  }
  captureStyle.textContent += `
    :is(dialog[open], .s-drawer, .c-popover) { animation: none !important; transition: none !important; }
    dialog[open] { position: absolute !important; top: 65px !important; bottom: auto !important;
      max-height: none !important; height: auto !important; overflow: visible !important; }
    dialog[open] :is(.c-overlay__body, .jp-sheet__body) { max-height: none !important; overflow: visible !important; }
    dialog[open] .delivery-code { height: 680px; }`;
  document.head.append(captureStyle);
  const canvas = document.querySelector('main .d-canvas');
  const world = canvas?.querySelector('.d-world');
  if (world) {
    const scale = Math.min(1, (canvas.clientWidth - 96) / world.offsetWidth);
    canvas.style.setProperty('height', `${Math.ceil(world.offsetHeight * scale) + 160}px`, 'important');
  }
  for (const element of document.querySelectorAll('main *, .s-sidebar, .s-drawer, .s-drawer *, dialog[open] *')) {
    const style = getComputedStyle(element);
    if ((style.position === 'sticky' && style.bottom !== 'auto') ||
        (style.position === 'fixed' && element.matches('footer, .c-gatebar'))) {
      element.style.setProperty('position', 'static', 'important');
    }
    if (!['auto', 'scroll'].includes(style.overflowY)) continue;
    if (element.scrollHeight <= element.clientHeight + 1) continue;
    element.style.setProperty('height', 'auto', 'important');
    element.style.setProperty('max-height', 'none', 'important');
    element.style.setProperty('overflow-y', 'visible', 'important');
    element.scrollTop = 0;
  }
  if (world) await click('main .d-canvas [data-action="diagram-fit"]');
  window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
  await frame();
  const dialog = document.querySelector('dialog[open]');
  if (dialog) {
    const backdrop = getComputedStyle(dialog, '::backdrop').backgroundColor;
    document.body.style.minHeight = `${Math.ceil(dialog.getBoundingClientRect().bottom) + 20}px`;
    const pageHeight = document.documentElement.scrollHeight;
    captureStyle.textContent += `
      dialog[open]::backdrop { background: transparent !important; }
      body::after { content: ''; position: absolute; z-index: 9999; pointer-events: none;
        inset: 0 0 auto; height: ${pageHeight}px; background: ${backdrop}; }`;
  }
  if (selector.includes('.prototype-launch')) {
    const launchButton = document.querySelector('.prototype-launch:hover .c-btn');
    if (!launchButton || Number(getComputedStyle(launchButton).opacity) < 0.99) {
      throw new Error('The prototype launch button is not visible on hover');
    }
  }
  if (world) {
    const viewport = canvas.querySelector('.d-canvas__viewport').getBoundingClientRect();
    const bounds = world.getBoundingClientRect();
    if (bounds.bottom > viewport.bottom + 1 || bounds.right > viewport.right + 1) {
      throw new Error('The diagram extends outside its capture area');
    }
  }
  if (name === '10_Requirements') {
    const content = document.querySelector('.req-review-content');
    if (content.scrollHeight > content.clientHeight + 1) throw new Error('The requirements table is still clipped');
  }
  const resultTable = visible('.delivery-result-table');
  if (resultTable && resultTable.scrollHeight > resultTable.clientHeight + 1) {
    throw new Error('The test results table is still clipped');
  }
  const decisionSelector = {
    '08_Review': '[data-tour="context-gate"]',
    '20_Synthetic_Test_data': '[data-tour="synthetic-decision"]',
    '26_Application_testing': '[data-tour="test-review"]',
    '27_Application_testing - 1': '[data-tour="test-review"]',
    '28_Handover': '[data-tour="handover-decision"]',
  }[name];
  if (decisionSelector) {
    const footer = await waitFor(decisionSelector);
    if (footer.getBoundingClientRect().top < footer.previousElementSibling.getBoundingClientRect().bottom - 1) {
      throw new Error('The approval footer overlaps the page content');
    }
  }
  if (planDetails) {
    const content = document.querySelector('.s-task-review__details .s-ask__body');
    if (content.scrollHeight > content.clientHeight + 1) throw new Error('The task details are still clipped');
  }
  return true;
}

function capture(output, selected) {
  const staging = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-full-pages-'));
  try {
    const scenarios = Object.fromEntries(selected.map(({ step, name, selector, actions }) => [step, { name, selector, actions }]));
    const run = spawnSync(process.execPath, [
      path.join(__dirname, 'smoke.js'), '--acknowledge-setup', '--port', '0', '--width', String(width), '--height', String(height),
      '--shots', staging, '--full-page', '--hover', '.prototype-launch',
      '--eval', `(${prepareScreenshot})(${JSON.stringify(scenarios)})`,
      ...selected.map(route),
    ], { cwd: root, encoding: 'utf8', timeout: 30_000 + selected.length * 16_000, maxBuffer: 16 * 1024 * 1024 });
    if (run.error) throw run.error;
    if (!run.stdout.trim()) throw new Error(run.stderr.trim() || 'The browser returned no screenshots');
    const report = JSON.parse(run.stdout);
    if (report.length !== selected.length) throw new Error(report.at(-1)?.fatal || 'The browser stopped before capturing every selected step');
    const failures = report.flatMap((entry, index) => {
      if (entry.screenshot && entry.eval === true && !entry.errors.length) return [];
      return `${selected[index].name}: ${entry.eval?.evalError || entry.errors?.join('; ') || 'No screenshot was captured'}`;
    });
    const files = selected.flatMap(({ name, groupedName }, index) => {
      const entry = report[index];
      if (!entry.screenshot || entry.eval !== true || entry.errors.length) return [];
      const png = fs.readFileSync(path.resolve(root, entry.screenshot));
      const actualWidth = png.readUInt32BE(16);
      const actualHeight = png.readUInt32BE(20);
      if (actualWidth !== width || actualHeight < height) throw new Error(`${name}: unexpected PNG size ${actualWidth}x${actualHeight}`);
      const names = groupedName ? [name, groupedName] : [name];
      return names.map(name => ({ name: `${name}.png`, png, actualHeight }));
    });
    fs.mkdirSync(output, { recursive: true });
    for (const file of files) {
      const destination = path.join(output, file.name);
      fs.mkdirSync(path.dirname(destination), { recursive: true });
      fs.writeFileSync(destination, file.png);
      console.log(`${file.name} (${width}x${file.actualHeight})`);
    }
    console.log(`Saved ${files.length} full-page screenshots to ${output}`);
    if (failures.length) throw new Error(failures.join('\n'));
  } finally {
    fs.rmSync(staging, { recursive: true, force: true });
  }
}

if (process.argv.includes('--help')) {
  console.log('Usage: node metlife-lead-nurture-aiae/dev/capture-full-pages.js [output-directory] [step ...]\nUse --list for screenshot numbers.');
} else if (process.argv.includes('--list')) {
  for (const { step, name, groupedName } of screenshots) {
    console.log(`${step} ${name}`);
    if (groupedName) console.log(`${step} ${groupedName}`);
  }
} else {
  try {
    const steps = process.argv.slice(3).map(Number);
    if (steps.some(step => !Number.isInteger(step) || step < 1 || step > screenshots.length)) {
      throw new Error(`Screenshot steps must be integers from 1 to ${screenshots.length}`);
    }
    const selected = steps.length ? screenshots.filter(({ step }) => steps.includes(step)) : screenshots;
    const output = path.resolve(process.argv[2] || 'prototype_screenshots_full_page');
    // Keep each browser invocation within the Windows command-line length limit.
    const failures = [];
    for (let offset = 0; offset < selected.length; offset += 28) {
      try { capture(output, selected.slice(offset, offset + 28)); }
      catch (error) { failures.push(error.message); }
    }
    if (failures.length) throw new Error(failures.join('\n'));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
