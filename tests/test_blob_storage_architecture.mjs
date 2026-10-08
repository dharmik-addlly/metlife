import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function loadStorage() {
  const html = fs.readFileSync(new URL('../05_aiae_blob_storage_architecture.html', import.meta.url), 'utf8');
  const start = html.indexOf('const storageModel =');
  const end = html.indexOf('const storageNodeById =');
  assert(start >= 0 && end > start, 'storageModel is embedded before its lookup map');
  const sandbox = {};
  vm.runInNewContext(`${html.slice(start, end)};globalThis.model=storageModel;`, sandbox);
  return { html, model: structuredClone(sandbox.model) };
}

test('regional account, containers, paths, and database links are exact', () => {
  const { model } = loadStorage();
  assert.equal(model.accountPattern, 'aiae-{region}-{environment}');
  assert.deepEqual(model.containers.map(item => item.id), [
    'ingress-quarantine', 'project-content', 'delivery-evidence', 'audit-archive'
  ]);
  assert.deepEqual(model.databaseLinks.map(link => link.table).sort(),
    ['artifact_links', 'artifacts', 'audits', 'holds', 'pipeline_runs', 'workflow_runs'].sort());
  const paths = Object.fromEntries(model.containers.map(item => [item.id, item.objectPattern]));
  assert.equal(paths['project-content'], '{project_id}/{artifact_type}/{artifact_key}/v{version_no}/{object_id}');
  assert.equal(paths['delivery-evidence'], '{project_id}/{release_id}/{evidence_type}/{object_id}');
  assert.equal(paths['audit-archive'], '{year}/{month}/{project_id}/{object_id}');
  for (const [container, path] of Object.entries(paths)) {
    assert.equal(/filename|email|customer|lead|consent|(?:^|[_{/])name(?:[}_/]|$)|descriptive/i.test(path), false, `${container} key is opaque`);
  }
});

test('flows cover authorization, integrity, evidence, retrieval, and deletion', () => {
  const { model } = loadStorage();
  assert.deepEqual(model.flows.map(flow => flow.id), ['upload', 'retrieval', 'evidence', 'deletion']);
  for (const flow of model.flows) {
    assert(flow.steps.length >= 5, `${flow.id} has complete connected steps`);
    for (const step of flow.steps) {
      for (const key of ['id', 'title', 'actor', 'input', 'output', 'checks', 'databaseWrites', 'failure', 'latency']) {
        assert(step[key], `${flow.id}.${step.id}.${key} is documented`);
      }
      assert.match(step.latency, /synchronous|asynchronous/i);
    }
  }
  const text = id => JSON.stringify(model.flows.find(flow => flow.id === id)).toLowerCase();
  for (const phrase of ['authorize', 'direct', 'quarantine', 'checksum', 'malware', 'file type', 'promot', 'immutable', 'extract', 'artifact']) assert(text('upload').includes(phrase), `upload includes ${phrase}`);
  for (const phrase of ['session', 'region', 'membership', 'classification', 'purpose', 'audit', 'short-lived', 'read-only']) assert(text('retrieval').includes(phrase), `retrieval includes ${phrase}`);
  for (const phrase of ['pending', 'hold', 'dependency', 'background', 'delet', 'verif', 'tombstone', 'derived']) assert(text('deletion').includes(phrase), `deletion includes ${phrase}`);
});

test('controls and failure routes are complete and fail regionally closed', () => {
  const { model } = loadStorage();
  const controls = JSON.stringify(model.controls).toLowerCase();
  for (const phrase of ['regional separation', 'encryption', 'private endpoint', 'short-lived', 'scan', 'retention', 'legal hold', 'versioning', 'backup', 'reconciliation', 'restore']) {
    assert(controls.includes(phrase), `controls include ${phrase}`);
  }
  assert(controls.includes('no cross-region fallback'));
  assert.deepEqual(model.failureRoutes.map(route => route.id), [
    'orphan-blob', 'missing-blob', 'failed-scan', 'checksum-mismatch',
    'duplicate-request', 'audit-failure', 'regional-failure'
  ]);
  assert(model.failureRoutes.every(route => route.detect && route.response && route.owner));
});

test('storage page exposes compact nodes, flow controls, modals, and safe routes', () => {
  const { html } = loadStorage();
  for (const id of ['flow-tabs', 'storage-modal', 'container-grid', 'flow-steps']) assert.match(html, new RegExp(`id=["']${id}["']`));
  for (const attribute of ['data-storage-node', 'data-flow']) assert(html.includes(attribute));
  for (const signature of ['function renderFlow(flowId)', 'function openStorageNode(id, initial = false)', 'function closeStorageModal()']) {
    assert(html.includes(signature), `${signature} exists`);
  }
  assert(html.includes('URLSearchParams'));
  assert(html.includes('history.replaceState'));
  assert.match(html, /storageNodeById\.has\(requestedNode\)/);
  assert.match(html, /event\.key !== 'Tab'/);
  assert.match(html, /@media print/);
  assert.match(html, /why blob storage/i);
});
