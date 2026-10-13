const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('../india_prototype/node_modules/playwright-core');

const url = new URL('./MetLife-AIAE-Technical-Data-Architecture.html', `file://${path.resolve(__dirname)}/`).href;
let browser;

before(async () => {
  browser = await chromium.launch({ channel: 'chrome', headless: true });
});

after(async () => {
  await browser.close();
});

test('contains the required technical documentation and agent flow views', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  assert.equal(await page.locator('.page-head').count(), 0);
  assert.equal(await page.getByText('Platform data architecture', { exact: true }).count(), 0);
  assert.equal(await page.getByText('Platform baseline · Version 1', { exact: true }).count(), 0);
  assert.equal(await page.title(), 'MetLife AIAE Technical Data Architecture');
  assert.deepEqual(await page.locator('[data-view]').allTextContents(), [
    'Data Flow', 'Agent Flow', 'ER Diagram', 'Processing Flow', 'Storage & Outputs',
  ]);
  assert.equal(await page.locator('[data-dfd-level]').count(), 0);
  assert.equal(await page.getByText('ARB Review', { exact: true }).count(), 0);
  assert.equal(await page.getByText('Data Mapping', { exact: true }).count(), 0);
  const logo = page.locator('.brand img');
  assert.match(await logo.getAttribute('src'), /^data:image\/png;base64,/);
  assert.ok(await logo.evaluate(image => image.complete && image.naturalWidth > 0));
  await page.close();
});

test('shows a colored blueprint-aligned agent diagram with subagents and decision paths', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  await page.locator('[data-view="agents"]').click();

  assert.equal(await page.locator('#detail-panel').isVisible(), false);
  assert.equal(await page.locator('.architecture-shell').evaluate(element => element.classList.contains('wide-view')), true);
  assert.equal(await page.locator('.agent-stage-group').count(), 8);
  assert.ok(await page.locator('.agent-node.lead').count() >= 8);
  assert.ok(await page.locator('.agent-node.subagent').count() >= 20);
  assert.equal(await page.locator('.agent-decision-node').count(), 8);
  assert.ok(await page.locator('.agent-approve-path').count() >= 7);
  assert.equal(await page.locator('.agent-return-path').count(), 8);
  assert.equal(await page.locator('#agent-map').getAttribute('data-zoom'), '1');
  const diagram = await page.locator('#agent-map').innerText();
  const contextStage = await page.locator('[data-agent-group="context"]').innerText();
  assert.match(diagram, /Users talk to AIAE as one assistant/i);
  assert.match(contextStage, /Intake & Understanding[\s\S]*Request Intake[\s\S]*Clarification[\s\S]*Discovery/i);
  assert.match(diagram, /Data Mapping & Feasibility[\s\S]*Database \/ Schema Design/i);
  assert.match(diagram, /Architecture[\s\S]*HTML Prototype[\s\S]*Architecture Review[\s\S]*Security Review/i);
  assert.match(diagram, /Coding[\s\S]*Frontend[\s\S]*Backend \/ API[\s\S]*Data \/ Integration[\s\S]*AI \/ LLM[\s\S]*DevOps/i);
  assert.match(diagram, /Code Review[\s\S]*Vulnerability Review[\s\S]*Code Quality[\s\S]*Correctness Review[\s\S]*Dependency Review[\s\S]*IaC Review/i);
  assert.match(diagram, /Technical Monitoring[\s\S]*Business Performance/i);
  assert.match(diagram, /Approve[\s\S]*Request changes/i);

  await page.locator('[data-agent-zoom-in]').click();
  assert.equal(await page.locator('#agent-zoom-value').innerText(), '110%');
  assert.equal(await page.locator('#agent-map').getAttribute('data-zoom'), '1.1');
  await page.locator('[data-agent-reset]').click();
  assert.equal(await page.locator('#agent-zoom-value').innerText(), '100%');
  for (let index = 0; index < 8; index += 1) await page.locator('[data-agent-zoom-in]').click();
  assert.equal(await page.locator('#agent-zoom-value').innerText(), '175%');
  assert.equal(await page.locator('#agent-map').getAttribute('data-zoom'), '1.75');
  assert.equal(await page.locator('[data-agent-zoom-in]').isDisabled(), true);
  await page.locator('[data-agent-reset]').click();
  await page.locator('[data-agent-fit]').click();
  const fittedMapBox = await page.locator('#agent-map').boundingBox();
  const agentScrollBox = await page.locator('#agent-scroll').boundingBox();
  assert.ok(fittedMapBox && agentScrollBox);
  assert.ok(fittedMapBox.width <= agentScrollBox.width + 2);
  await page.close();
});

test('shows one complete DFD with components and named data flows', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  assert.ok(await page.locator('.dfd-node').count() >= 19);
  assert.ok(await page.locator('.dfd-node[data-type="external"]').count() >= 5);
  assert.ok(await page.locator('.dfd-node[data-type="process"]').count() >= 12);
  assert.ok(await page.locator('.dfd-node[data-type="store"]').count() >= 4);
  assert.ok(await page.locator('.dfd-flow-path').count() >= 20);
  assert.ok(await page.locator('.dfd-flow-row:not(.header)').count() >= 20);
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Source Intake and Extraction' }).count(), 1);
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Conversation and Clarification' }).count(), 1);
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Create System and Project' }).count(), 1);
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Connect and Validate Repository' }).count(), 1);
  await page.locator('#flow-register-summary').click();
  assert.match(await page.locator('#flow-lines').innerText(), /F01[\s\S]*Company sign-in[\s\S]*Create system and project[\s\S]*Register system configuration[\s\S]*Connect repository[\s\S]*Validate repository access[\s\S]*Clarification question[\s\S]*Clarification response[\s\S]*Release authorization[\s\S]*Request recommendation approval/i);
  assert.equal(await page.getByText('Named data flows', { exact: true }).count(), 0);
  assert.equal(await page.getByText('End-to-end flow register', { exact: true }).count(), 1);
  assert.equal(await page.locator('button.dfd-node').count(), 0);
  await page.close();
});

test('shows the complete technical and business monitoring improvement loop', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  for (const name of [
    'Connect Technical Monitoring',
    'Connect Business Monitoring',
    'Analyse Health and Outcomes',
    'Create Suggested Change',
  ]) {
    assert.equal(await page.locator('.dfd-node').filter({ hasText: name }).count(), 1);
  }
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Technical Monitoring Sources' }).count(), 1);
  assert.equal(await page.locator('.dfd-node').filter({ hasText: 'Business Outcome Database' }).count(), 1);

  await page.locator('#flow-register-summary').click();
  const flows = await page.locator('#flow-lines').innerText();
  assert.match(flows, /Connect technical monitoring[\s\S]*Read logs, metrics and traces[\s\S]*Connect business monitoring[\s\S]*Read business outcomes[\s\S]*Analyse combined evidence[\s\S]*Request recommendation approval/i);
  assert.match(flows, /traces[\s\S]*logs[\s\S]*metrics[\s\S]*journey progress[\s\S]*handoff[\s\S]*conversion[\s\S]*drop-off/i);
  const documentSource = await page.content();
  assert.match(documentSource, /integration_id/i);
  assert.doesNotMatch(documentSource, /connection_id|monitoring_connections/i);
  await page.close();
});

test('uses the full content width for the data flow without a side detail panel', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  assert.equal(await page.locator('#detail-panel').isVisible(), false);
  assert.equal(await page.locator('.architecture-shell').evaluate(element => element.classList.contains('wide-view')), true);
  const shellBox = await page.locator('.architecture-shell').boundingBox();
  const viewBox = await page.locator('.view-area').boundingBox();
  const diagramBox = await page.locator('#dfd-scroll').boundingBox();
  assert.ok(shellBox && viewBox && diagramBox);
  assert.ok(Math.abs(shellBox.width - viewBox.width) < 3);
  assert.ok(diagramBox.width > 1250);

  await page.locator('[data-view="erd"]').click();
  assert.equal(await page.locator('#detail-panel').isVisible(), true);
  await page.close();
});

test('keeps the end-to-end flow register collapsed until requested', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  const register = page.locator('#flow-register');
  const summary = page.locator('#flow-register-summary');
  assert.equal(await register.getAttribute('open'), null);
  assert.match(await summary.innerText(), /End-to-end flow register[\s\S]*Show 49 flow steps/i);
  assert.equal(await page.locator('#flow-lines').isVisible(), false);

  await summary.click();
  assert.notEqual(await register.getAttribute('open'), null);
  assert.equal(await page.locator('#flow-lines').isVisible(), true);
  assert.equal(await page.locator('.dfd-flow-row:not(.header)').count(), 49);
  await page.close();
});

test('zooms only the data flow diagram canvas', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  const canvas = page.locator('#dfd-map');
  assert.equal(await page.locator('#dfd-zoom-value').innerText(), '100%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1');

  await page.locator('[data-dfd-zoom-in]').click();
  assert.equal(await page.locator('#dfd-zoom-value').innerText(), '110%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1.1');
  assert.equal(await page.locator('.architecture-shell').evaluate(element => getComputedStyle(element).transform), 'none');
  assert.equal(await page.locator('body').evaluate(element => getComputedStyle(element).zoom), '1');

  await page.locator('[data-dfd-fit]').click();
  const fittedZoom = Number(await canvas.getAttribute('data-zoom'));
  assert.ok(fittedZoom >= 0.5 && fittedZoom <= 1);

  await page.locator('[data-dfd-reset]').click();
  assert.equal(await page.locator('#dfd-zoom-value').innerText(), '100%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1');
  assert.ok(await page.locator('.dfd-flow-path').count() >= 20);
  await page.close();
});

test('provides a normalized classic ER diagram with external Blob Storage', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  await page.locator('[data-view="erd"]').click();
  assert.equal(await page.locator('.erd-table').count(), 28);
  assert.ok(await page.locator('.erd-connector').count() >= 36);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'BLOB_STORAGE' }).count(), 1);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'SOURCE_CATEGORIES' }).count(), 1);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'ARTIFACT_OBJECTS' }).count(), 1);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'MESSAGE_ARTIFACTS' }).count(), 0);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'CHECKPOINT_BLOBS' }).count(), 1);
  for (const entity of ['ACCESS_ASSIGNMENTS', 'SYSTEM_VERSIONS', 'EVIDENCE_LINKS', 'TOOL_INVOCATIONS', 'TEST_RUNS', 'TEST_RESULTS', 'RELEASES']) {
    assert.equal(await page.locator('.erd-table').filter({ hasText: entity }).count(), 1);
  }
  await page.locator('.erd-table').filter({ hasText: /^SYSTEMS/ }).click();
  const detail = await page.locator('#detail-panel').innerText();
  assert.match(detail, /Field definition/i);
  assert.match(detail, /workspace_id[\s\S]*UUID[\s\S]*Workspace that owns the system/i);
  assert.match(detail, /working_version_id[\s\S]*live_version_id/i);
  assert.match(detail, /lifecycle_template_key/i);
  assert.doesNotMatch(detail, /\blifecycle\b[\s\S]*JSONB/i);
  assert.doesNotMatch(detail, /working_version\s+[\s\S]*INTEGER|live_version\s+[\s\S]*INTEGER/i);
  assert.match(detail, /Primary key[\s\S]*Foreign key/i);
  await page.locator('.erd-table').filter({ hasText: /^ACCESS_ASSIGNMENTS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /user_id[\s\S]*workspace_id[\s\S]*system_id[\s\S]*role_key[\s\S]*is_primary[\s\S]*assigned_by_id/i);
  assert.match(await page.locator('#detail-panel').innerText(), /exactly one scope/i);
  await page.locator('.erd-table').filter({ hasText: /^CONVERSATIONS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /system_version_id[\s\S]*resolution_summary[\s\S]*resolved_at/i);
  await page.locator('.erd-table').filter({ hasText: /^WORK_ITEMS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /title[\s\S]*description[\s\S]*acceptance_criteria/i);
  await page.locator('.erd-table').filter({ hasText: /^ARTIFACTS/ }).click();
  const artifactDetail = await page.locator('#detail-panel').innerText();
  assert.match(artifactDetail, /origin_message_id[\s\S]*source_category_id[\s\S]*ingestion_method[\s\S]*original_filename[\s\S]*extraction_status/i);
  assert.doesNotMatch(artifactDetail, /container_name|object_key|blob_version_id|checksum_sha256|size_bytes/i);
  await page.locator('.erd-table').filter({ hasText: /^ARTIFACT_OBJECTS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /artifact_id[\s\S]*container_name[\s\S]*object_key[\s\S]*blob_version_id[\s\S]*checksum_sha256[\s\S]*promoted_from_id[\s\S]*retention_until/i);
  await page.locator('.erd-table').filter({ hasText: /^EVIDENCE_LINKS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /work_item_id[\s\S]*artifact_id[\s\S]*artifact_object_id[\s\S]*locator_type[\s\S]*locator_value[\s\S]*excerpt_hash/i);
  await page.locator('.erd-table').filter({ hasText: /^EXECUTIONS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /parent_execution_id[\s\S]*agent_key[\s\S]*step_key[\s\S]*input_artifact_id[\s\S]*output_artifact_id[\s\S]*result_summary/i);
  await page.locator('.erd-table').filter({ hasText: /^INTEGRATIONS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /provider_key[\s\S]*endpoint_ref[\s\S]*scope_text[\s\S]*config_artifact_id[\s\S]*monitor_type[\s\S]*source_kind[\s\S]*read_only[\s\S]*freshness_limit_minutes/i);
  await page.locator('.erd-table').filter({ hasText: /^APPROVALS/ }).click();
  const approvalDetail = await page.locator('#detail-panel').innerText();
  assert.match(approvalDetail, /approval_group_id[\s\S]*system_version_id[\s\S]*gate_key[\s\S]*required_role_key[\s\S]*approver_id[\s\S]*evidence_artifact_id[\s\S]*status[\s\S]*comment[\s\S]*decided_at/i);
  const approvalFields = await page.locator('#detail-panel .field-dictionary code').allTextContents();
  assert.equal(approvalFields.includes('decided_by_id'), false);
  assert.equal(approvalFields.includes('required_role'), false);
  assert.equal(approvalFields.includes('decision'), false);
  await page.locator('.erd-table').filter({ hasText: /^MESSAGES/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /sequence_no[\s\S]*created_at/i);
  assert.doesNotMatch(await page.locator('#detail-panel').innerText(), /attachment_artifact_ids/i);
  await page.locator('.erd-table').filter({ hasText: /^BLOB_STORAGE/ }).click();
  const blobDetail = await page.locator('#detail-panel').innerText();
  assert.match(blobDetail, /External object storage[\s\S]*not a PostgreSQL table[\s\S]*immutable_bytes/i);
  assert.doesNotMatch(blobDetail, /checksum_sha256|content_type|size_bytes/i);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'MONITORING_CONNECTIONS' }).count(), 0);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'WORKSPACE_MEMBERS' }).count(), 0);
  assert.equal(await page.locator('.erd-table').filter({ hasText: 'SYSTEM_MEMBERS' }).count(), 0);
  for (const entity of ['MONITORING_OBSERVATIONS', 'RECOMMENDATIONS', 'RECOMMENDATION_EVIDENCE']) {
    assert.equal(await page.locator('.erd-table').filter({ hasText: entity }).count(), 1);
  }
  await page.locator('.erd-table').filter({ hasText: /^MONITORING_OBSERVATIONS/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /integration_id[\s\S]*release_id[\s\S]*observation_type[\s\S]*source_record_ref/i);
  assert.doesNotMatch(await page.locator('#detail-panel').innerText(), /live_version/i);
  await page.locator('.erd-table').filter({ hasText: /^RELEASES/ }).click();
  assert.match(await page.locator('#detail-panel').innerText(), /package_ref[\s\S]*package_digest/i);
  assert.match(await page.locator('#view-erd').innerText(), /Blob contains immutable bytes only[\s\S]*PostgreSQL stores the governed pointer and integrity metadata/i);
  const jsonbOwners = await page.locator('.erd-table').evaluateAll(tables => tables
    .filter(table => [...table.querySelectorAll('.erd-type')].some(type => type.textContent.trim() === 'JSONB'))
    .map(table => table.dataset.entity));
  assert.deepEqual(jsonbOwners, ['checkpoints']);
  assert.match(await page.locator('#view-erd').innerText(), /JSONB is limited to package-managed LangGraph checkpoint state/i);
  await page.close();
});

test('provides accessible ER diagram zoom controls and restores the default scale', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  await page.locator('[data-view="erd"]').click();

  const canvas = page.locator('#erd-canvas');
  const zoomValue = page.locator('#erd-zoom-value');
  assert.equal(await zoomValue.innerText(), '100%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1');

  await page.locator('[data-erd-zoom-in]').click();
  assert.equal(await zoomValue.innerText(), '110%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1.1');

  await page.locator('[data-erd-zoom-out]').click();
  assert.equal(await zoomValue.innerText(), '100%');

  await page.locator('[data-erd-fit]').click();
  const fittedZoom = Number(await canvas.getAttribute('data-zoom'));
  assert.ok(fittedZoom >= 0.5 && fittedZoom <= 1);

  await page.locator('[data-erd-reset]').click();
  assert.equal(await zoomValue.innerText(), '100%');
  assert.equal(await canvas.getAttribute('data-zoom'), '1');
  assert.equal(await page.locator('.erd-connector').count() >= 16, true);
  await page.close();
});

test('pans both zoomed diagrams without moving the surrounding page', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);

  async function expectDragPan(scrollerSelector, zoomButtonSelector) {
    for (let index = 0; index < 5; index += 1) await page.locator(zoomButtonSelector).click();
    const scroller = page.locator(scrollerSelector);
    await scroller.evaluate(element => element.scrollTo({ left: 220, top: 160 }));
    const before = await scroller.evaluate(element => ({ left: element.scrollLeft, top: element.scrollTop }));
    const pageBefore = await page.evaluate(() => ({ x: scrollX, y: scrollY }));
    const box = await scroller.boundingBox();
    assert.ok(box);
    const startX = box.x + box.width * 0.55;
    const startY = box.y + Math.min(box.height * 0.5, 300);
    await page.mouse.move(startX, startY);
    await page.mouse.down();
    await page.mouse.move(startX - 120, startY - 60, { steps: 6 });
    await page.mouse.up();
    const after = await scroller.evaluate(element => ({ left: element.scrollLeft, top: element.scrollTop }));
    const pageAfter = await page.evaluate(() => ({ x: scrollX, y: scrollY }));
    assert.ok(after.left > before.left || after.top > before.top);
    assert.deepEqual(pageAfter, pageBefore);
  }

  await expectDragPan('#dfd-scroll', '[data-dfd-zoom-in]');
  await page.locator('[data-view="erd"]').click();
  await expectDragPan('#erd-scroll', '[data-erd-zoom-in]');
  await page.locator('[data-view="processing"]').click();
  await expectDragPan('#process-scroll', '[data-process-zoom-in]');
  await page.close();
});

test('provides one complete ARB-style processing architecture flow', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  await page.locator('[data-view="processing"]').click();
  assert.equal(await page.locator('#detail-panel').isVisible(), false);
  assert.equal(await page.locator('.architecture-shell').evaluate(element => element.classList.contains('wide-view')), true);
  assert.equal(await page.locator('[data-process]').count(), 0);
  assert.equal(await page.locator('.process-lane').count(), 4);
  assert.equal(await page.locator('.process-node').count(), 20);
  assert.equal(await page.locator('.process-gate').count(), 10);
  assert.equal(await page.locator('.process-control-item').count(), 5);
  const flowText = await page.locator('#process-map').innerText();
  assert.match(flowText, /Foundation & Intake[\s\S]*Access and authenticate[\s\S]*Authorize request[\s\S]*Create workspace and system[\s\S]*Connect repository and integrations[\s\S]*Classify incoming sources[\s\S]*Scan, extract and register[\s\S]*Clarify and create context/i);
  assert.match(flowText, /Define & Govern[\s\S]*Define requirements and acceptance[\s\S]*Design data and mappings[\s\S]*Design architecture and experience[\s\S]*Create delivery plan and test scenarios/i);
  assert.match(flowText, /Build & Release[\s\S]*Run governed agent work[\s\S]*Build, review and package[\s\S]*Test in sandbox[\s\S]*Run business UAT[\s\S]*Deploy, verify and hand over/i);
  assert.match(flowText, /Operate & Improve[\s\S]*Monitor technical health[\s\S]*Measure business outcomes[\s\S]*Correlate evidence and recommend change/i);
  assert.match(flowText, /Context approval[\s\S]*Requirements approval[\s\S]*Data design approval[\s\S]*Solution design approval[\s\S]*Delivery plan approval[\s\S]*Code approval[\s\S]*UAT release approval[\s\S]*UAT acceptance[\s\S]*Go-live approval[\s\S]*Improvement approval/i);
  assert.match(flowText, /Approve[\s\S]*Continue with the approved version/i);
  assert.match(flowText, /Request changes[\s\S]*Open a recorded conversation[\s\S]*new version/i);
  assert.match(flowText, /Monitor technical health[\s\S]*logs, metrics and traces[\s\S]*Measure business outcomes[\s\S]*journey, handoff, conversion and drop-off/i);
  assert.match(flowText, /Authorization[\s\S]*Orchestration[\s\S]*Tool Broker[\s\S]*Checkpoint and resume[\s\S]*Versioning and audit/i);

  assert.equal(await page.locator('#process-map').getAttribute('data-zoom'), '1');
  for (let index = 0; index < 8; index += 1) await page.locator('[data-process-zoom-in]').click();
  assert.equal(await page.locator('#process-zoom-value').innerText(), '175%');
  assert.equal(await page.locator('#process-map').getAttribute('data-zoom'), '1.75');
  assert.equal(await page.locator('[data-process-zoom-in]').isDisabled(), true);
  await page.locator('[data-process-reset]').click();
  assert.equal(await page.locator('#process-zoom-value').innerText(), '100%');
  const unusedBottom = await page.locator('#process-map').evaluate(element => {
    const finalBand = element.querySelector('.process-control-band');
    return element.offsetHeight - finalBand.offsetTop - finalBand.offsetHeight;
  });
  assert.ok(unusedBottom < 30);
  await page.locator('[data-process-fit]').click();
  const fittedMapBox = await page.locator('#process-map').boundingBox();
  const processScrollBox = await page.locator('#process-scroll').boundingBox();
  assert.ok(fittedMapBox && processScrollBox);
  assert.ok(fittedMapBox.width <= processScrollBox.width + 2);
  await page.close();
});

test('summarizes technical storage and grouped governed outputs', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto(url);
  await page.locator('[data-view="storage"]').click();
  assert.equal(await page.locator('#detail-panel').isVisible(), false);
  assert.equal(await page.locator('.architecture-shell').evaluate(element => element.classList.contains('wide-view')), true);
  assert.equal(await page.locator('.storage-row:not(.header)').count(), 6);
  assert.equal(await page.locator('.output-row:not(.header)').count(), 5);
  assert.equal(await page.locator('.category-section').count(), 0);
  const storageText = await page.locator('#view-storage').innerText();
  assert.match(storageText, /AIAE Database[\s\S]*File Storage[\s\S]*Agent State Database[\s\S]*Code Repository and Package Registry[\s\S]*Secret Manager[\s\S]*Connected Business Systems/i);
  assert.match(storageText, /ingress-quarantine[\s\S]*system-content[\s\S]*delivery-evidence/i);
  assert.match(storageText, /immutable file bytes only/i);
  assert.match(storageText, /file pointer, checksum, type, size, status and retention live once in PostgreSQL/i);
  assert.match(storageText, /separate schema on the same PostgreSQL service/i);
  assert.match(storageText, /Approved project documents[\s\S]*Build package[\s\S]*Test, release and handover evidence[\s\S]*Monitoring results[\s\S]*Improvement request/i);
  await page.close();
});

test('keeps all five views usable without page overflow on mobile', async () => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.goto(url);
  const failures = await page.evaluate(() => {
    const failures = [];
    for (const button of document.querySelectorAll('[data-view]')) {
      button.click();
      if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 2) {
        failures.push(button.dataset.view);
      }
    }
    return failures;
  });
  assert.deepEqual(failures, []);
  await page.locator('[data-view="processing"]').click();
  assert.equal(await page.locator('#process-scroll').isVisible(), true);
  assert.ok(await page.locator('#process-scroll').evaluate(element => element.scrollWidth > element.clientWidth));
  await page.close();
});
