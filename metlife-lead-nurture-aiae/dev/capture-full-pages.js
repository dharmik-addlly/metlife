#!/usr/bin/env node
'use strict';

// Usage: node metlife-lead-nurture-aiae/dev/capture-full-pages.js [output-directory] [step ...]
// Requires Node 22+ and Chrome or Edge. Uses the local, seeded AIAE prototype.
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const width = 1365;
const height = 681;
const root = path.resolve(__dirname, '..');
const screenshots = [
  ['01_Sign_in', 'index.html?view=sign-in&sim=signedout', '#login-form, [data-tour="login-form"]'],
  ['02_Workspace', 'systems.html?ws=ws-jp-digital-sales&at=synthetic.review', 'main a[href*="sys=jp-newsletter"]'],
  ['03_Input', 'new-system.html?step=start', '[data-tour="start-checklist"]'],
  ['04_Input - 1', 'new-system.html?step=start', '[data-tour="start-checklist"] [data-action="wz-clear"]'],
  ['05_Approvers', 'new-system.html?step=people', '[data-tour="approvers"]'],
  ['06_Repository', 'new-system.html?step=repository', '[data-tour="repo-card"]'],
  ['07_Clarification_questions', 'context.html?view=conversation&at=setup.created', '[data-tour="clarification-form"]'],
  ['08_Review', 'context.html?view=analysis&at=context.ready', '[data-tour="understanding"]'],
  ['09_Context_package', 'context.html?view=package&at=context.documents', '[data-tour="context-gate"]'],
  ['10_Requirements', 'requirements.html?view=review&at=requirements.review', '[data-tour="requirements-list"]'],
  ['11_Source_systems', 'data.html?view=sources&at=data.sources', '[data-tour="source-grid"]'],
  ['12_Field_mapping', 'data.html?view=mapping&at=data.mapping', '[data-map-host] .d-canvas'],
  ['13_Field_mapping - 1', 'data.html?view=mapping&at=data.mapping&panel=excel', '#data-mapping-panel-excel table'],
  ['14_Data_flow', 'data.html?view=flow&at=data.mapping', '[data-tour="lead-flow"]'],
  ['15_ER_diagram', 'data.html?view=model&at=data.model', '[data-tour="erd"]'],
  ['16_Infrastructure_architecture', 'design.html?view=architecture&at=design.done&kind=infra', '.architecture-modern[data-kind="infrastructure"] .d-canvas'],
  ['17_AI_architecture', 'design.html?view=architecture&at=design.done&kind=ai', '.architecture-modern[data-kind="ai"] .d-canvas'],
  ['18_Test_cases', 'cases.html?view=cases&at=design.done', '[data-action="cases-open-view"]'],
  ['19_Interactive_prototype', 'interactive-prototype.html?view=prototype&at=design.done', '[data-tour="prototype-workspace"]'],
  ['20_Synthetic_Test_data', 'synthetic-data.html?view=data&at=synthetic.review', '[data-tour="synthetic-preview"]'],
  ['21_Synthetic_test_data - 1', 'synthetic-data.html?view=data&at=synthetic.review&source=uploaded', '[data-tour="synthetic-upload"]'],
  ['22_Implementation_plan', 'plan.html?view=plan&at=plan.review', '[data-tour="requirement-plan"]'],
  ['23_Implementation_plan - 1', 'plan.html?view=plan&at=plan.review&task=T-01', '.s-task-review__details'],
  ['24_Implementation_plan - 2', 'plan.html?view=plan&at=plan.review&task=T-01', '.s-task-review--split'],
  ['25_Build', 'build.html?view=build&at=build.running&delivery=building', '[data-tour="build-page-intro"]'],
  ['26_Application_testing', 'test.html?view=final&at=test.fixed&delivery=passed', '[data-tour="final-testing"]'],
  ['27_Application_testing - 1', 'test.html?view=final&at=test.fixed&delivery=passed', '[data-result-rows] tr'],
  ['28_Handover', 'test.html?view=handover&at=test.evidence&delivery=handover', '[data-tour="handover-package"]'],
];

function route([name, url]) {
  const [page, query] = url.split('?');
  const params = new URLSearchParams({ capture: name.slice(0, 2), coach: '0' });
  for (const [key, value] of new URLSearchParams(query)) params.set(key, value);
  if (page === 'new-system.html') {
    params.set('ws', 'ws-jp-digital-sales');
    params.set('u', '1');
  }
  if (params.has('at')) {
    params.set('sys', 'jp-newsletter');
    params.set('u', '1');
    params.set('preview', '1');
    params.set('freeze', '1');
  }
  return `${page}?${params}`;
}

// Serialized for the existing smoke runner's browser-side evaluation.
async function prepareScreenshot(selectors) {
  const step = Number(new URL(location.href).searchParams.get('capture'));
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
  const click = selector => {
    const button = document.querySelector(selector);
    if (!button || button.disabled) throw new Error(`Missing enabled control ${selector}`);
    button.click();
  };
  if (step === 4) click('[data-action="wz-samples"]');
  if (step === 24) click('[data-action="shell-task-conversation"]');
  await document.fonts.ready;
  await frame();
  await frame();

  const selector = selectors[step - 1];
  const anchor = document.querySelector(selector);
  if (!anchor?.getClientRects().length) throw new Error(`Expected visible screen content ${selector}`);

  // Let scrollable content and sticky footers take their natural place in the image.
  document.getElementById('s-tour')?.style.setProperty('display', 'none', 'important');
  if (step === 10) document.querySelector('.s-col').style.height = 'auto';
  // Keep approval bars at the end of the content even if Chrome's capture triggers a re-render.
  const captureStyle = document.createElement('style');
  captureStyle.textContent = `
    .p-plan-review, [data-tour="understanding-decision"], [data-tour="synthetic-decision"] {
      position: static !important;
    }`;
  if (step === 23 || step === 24) {
    captureStyle.textContent += '.p-plan-taskgrid { grid-template-columns: minmax(0, 1fr) !important; }';
    const drawer = document.querySelector('.s-drawer');
    Object.assign(drawer.style, { position: 'static', width: step === 24 ? '600px' : '400px', height: 'auto', animation: 'none' });
    for (const panel of drawer.querySelectorAll('.s-task-review, .s-ask')) panel.style.height = 'auto';
  }
  document.head.append(captureStyle);
  const canvas = document.querySelector('main .d-canvas');
  const world = canvas?.querySelector('.d-world');
  if (world) {
    const scale = Math.min(1, (canvas.clientWidth - 96) / world.offsetWidth);
    canvas.style.setProperty('height', `${Math.ceil(world.offsetHeight * scale) + 160}px`, 'important');
  }
  for (const element of document.querySelectorAll('main *, .s-sidebar, .s-drawer, .s-drawer *')) {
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
  if (world) click('main .d-canvas [data-action="diagram-fit"]');
  window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
  await frame();
  if (step === 19) {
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
  if (step === 10) {
    const content = document.querySelector('.req-review-content');
    if (content.scrollHeight > content.clientHeight + 1) throw new Error('The requirements table is still clipped');
  }
  if (step === 8 || step === 20) {
    const footer = document.querySelector(step === 8 ? '[data-tour="understanding-decision"]' : '[data-tour="synthetic-decision"]');
    if (!footer?.getClientRects().length || footer.getBoundingClientRect().top < footer.previousElementSibling.getBoundingClientRect().bottom - 1) {
      throw new Error('The approval footer overlaps the page content');
    }
  }
  if (step === 23 || step === 24) {
    const content = document.querySelector('.s-task-review__details .s-ask__body');
    if (content.scrollHeight > content.clientHeight + 1) throw new Error('The task details are still clipped');
  }
  return true;
}

function capture(output, selected) {
  const staging = fs.mkdtempSync(path.join(os.tmpdir(), 'aiae-full-pages-'));
  try {
    const selectors = screenshots.map(([, , selector]) => selector);
    const run = spawnSync(process.execPath, [
      path.join(__dirname, 'smoke.js'), '--port', '0', '--width', String(width), '--height', String(height),
      '--shots', staging, '--full-page', '--hover', '.prototype-launch',
      '--eval', `(${prepareScreenshot})(${JSON.stringify(selectors)})`,
      ...selected.map(route),
    ], { cwd: root, encoding: 'utf8', timeout: 180_000, maxBuffer: 8 * 1024 * 1024 });
    if (run.error) throw run.error;
    if (!run.stdout.trim()) throw new Error(run.stderr.trim() || 'The browser returned no screenshots');
    const report = JSON.parse(run.stdout);
    if (report.length !== selected.length) throw new Error(report.at(-1)?.fatal || 'The browser stopped before capturing every selected step');
    const failures = report.flatMap((entry, index) => {
      if (entry.screenshot && entry.eval === true && !entry.errors.length) return [];
      return `${selected[index][0]}: ${entry.eval?.evalError || entry.errors?.join('; ') || 'No screenshot was captured'}`;
    });
    if (failures.length) throw new Error(failures.join('\n'));
    const files = selected.map(([name], index) => {
      const entry = report[index];
      const png = fs.readFileSync(path.resolve(root, entry.screenshot));
      const actualWidth = png.readUInt32BE(16);
      const actualHeight = png.readUInt32BE(20);
      if (actualWidth !== width || actualHeight < height) throw new Error(`${name}: unexpected PNG size ${actualWidth}x${actualHeight}`);
      return { name: `${name}.png`, png, actualHeight };
    });
    fs.mkdirSync(output, { recursive: true });
    for (const file of files) {
      fs.writeFileSync(path.join(output, file.name), file.png);
      console.log(`${file.name} (${width}x${file.actualHeight})`);
    }
    console.log(`Saved ${files.length} full-page screenshots to ${output}`);
  } finally {
    fs.rmSync(staging, { recursive: true, force: true });
  }
}

if (process.argv.includes('--help')) {
  console.log('Usage: node metlife-lead-nurture-aiae/dev/capture-full-pages.js [output-directory] [step ...]');
} else {
  try {
    const steps = process.argv.slice(3).map(Number);
    if (steps.some(step => !Number.isInteger(step) || step < 1 || step > screenshots.length)) {
      throw new Error(`Screenshot steps must be integers from 1 to ${screenshots.length}`);
    }
    const selected = steps.length ? screenshots.filter(([name]) => steps.includes(Number(name.slice(0, 2)))) : screenshots;
    capture(path.resolve(process.argv[2] || 'prototype_screenshots_full_page'), selected);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
