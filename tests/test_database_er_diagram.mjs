import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

function loadSchema() {
  const html = fs.readFileSync(new URL('../03_aiae_database_schema.html', import.meta.url), 'utf8');
  const start = html.indexOf('const F =');
  const end = html.indexOf('const tableByName =');
  const sandbox = {};
  vm.runInNewContext(`${html.slice(start, end)};globalThis.model=schemaModel;`, sandbox);
  return structuredClone(sandbox.model);
}

function loadEr() {
  const html = fs.readFileSync(new URL('../04_aiae_database_er_diagram.html', import.meta.url), 'utf8');
  const start = html.indexOf('const F =');
  const end = html.indexOf('const entityById =');
  assert(start >= 0 && end > start, 'schemaModel and erModel are embedded before the lookup map');
  const sandbox = {};
  vm.runInNewContext(`${html.slice(start, end)};globalThis.model=erModel;`, sandbox);
  return { html, model: structuredClone(sandbox.model) };
}

function loadEmbeddedSchema() {
  const html = fs.readFileSync(new URL('../04_aiae_database_er_diagram.html', import.meta.url), 'utf8');
  const start = html.indexOf('const F =');
  const end = html.indexOf('const erModel =');
  assert(start >= 0 && end > start, 'ER page embeds its complete field catalogue');
  const sandbox = {};
  vm.runInNewContext(`${html.slice(start, end)};globalThis.model=schemaModel;`, sandbox);
  return structuredClone(sandbox.model);
}

test('ER entities and relationship fields resolve against the schema', () => {
  const schema = loadSchema();
  const embedded = loadEmbeddedSchema();
  const { model: er } = loadEr();
  const schemaNames = new Set(schema.tables.map(table => table.name));
  const tableByName = new Map(schema.tables.map(table => [table.name, table]));
  assert.equal(er.entities.length, 34);
  assert.equal(new Set(er.entities.map(entity => entity.id)).size, 34);
  for (const entity of er.entities) assert(schemaNames.has(entity.id), `${entity.id} exists in schema`);
  for (const edge of er.relationships) {
    assert(schemaNames.has(edge.from), `${edge.from} endpoint exists`);
    assert(schemaNames.has(edge.to), `${edge.to} endpoint exists`);
    assert(tableByName.get(edge.from).fields.some(field => field.name === edge.fromField), `${edge.from}.${edge.fromField} exists`);
    assert(tableByName.get(edge.to).fields.some(field => field.name === edge.toField), `${edge.to}.${edge.toField} exists`);
    assert(edge.cardinality && edge.label, 'edge cardinality and label are documented');
  }
  assert.deepEqual(er.domains.map(domain => domain.id), schema.domains.map(domain => domain.id));
  assert.deepEqual(embedded.tables.map(table => table.name), schema.tables.map(table => table.name));
  for (const table of embedded.tables) {
    const canonical = tableByName.get(table.name);
    assert.equal(table.fields.length, canonical.fields.length, `${table.name} includes every field`);
    for (const field of table.fields) {
      assert(field.type && field.purpose && field.validation, `${table.name}.${field.name} has complete detail`);
    }
  }
});

test('ER covers authentication, ownership, evidence, lifecycle, and operations', () => {
  const { model: er } = loadEr();
  const has = (from, to, fromField = '') => er.relationships.some(edge => edge.from === from && edge.to === to && (!fromField || edge.fromField === fromField));
  for (const relationship of [
    ['user_auth', 'users', 'user_id'],
    ['projects', 'regions', 'region_id'],
    ['project_members', 'projects', 'project_id'],
    ['artifacts', 'projects', 'project_id'],
    ['requirements', 'project_versions', 'project_version_id'],
    ['approvals', 'users', 'reviewer_user_id'],
    ['releases', 'project_versions', 'project_version_id'],
    ['releases', 'releases', 'rollback_release_id'],
    ['monitor_configs', 'releases', 'release_id'],
    ['observations', 'metrics', 'metric_id'],
    ['issues', 'observations', 'observation_id'],
    ['audits', 'policies', 'policy_id'],
    ['workflow_runs', 'checkpoints', 'thread_id'],
    ['checkpoint_blobs', 'checkpoints', 'thread_id'],
    ['checkpoint_writes', 'checkpoints', 'thread_id']
  ]) assert(has(...relationship), `Missing ${relationship.join(' -> ')}`);
  assert(er.relationships.some(edge => edge.label === 'evidence'), 'evidence lineage is represented');
  assert.equal(er.entities.some(entity => ['events', 'guardrail_checks', 'store', 'store_migrations', 'store_vectors', 'vector_migrations'].includes(entity.id)), false);
});

test('application records remain outside the AIAE entity catalogue', () => {
  const { model: er } = loadEr();
  assert.equal(er.entities.some(entity => /lead|customer|consent|journey/i.test(entity.id)), false);
});

test('diagram exposes classic table boxes, field details, search, zoom, and safe deep links', () => {
  const { html } = loadEr();
  for (const id of ['er-search', 'zoom-out', 'zoom-reset', 'zoom-in', 'diagram-viewport', 'entity-modal', 'relationship-layer']) {
    assert.match(html, new RegExp(`id=["']${id}["']`));
  }
  for (const signature of ['function openEntity(id, initial = false)', 'function filterEntities(query)', 'function setZoom(nextZoom)', 'function layoutRelationships()']) {
    assert(html.includes(signature), `${signature} exists`);
  }
  for (const attribute of ['data-entity', 'data-field', 'data-domain', 'data-from', 'data-to']) assert(html.includes(attribute));
  for (const label of ['PostgreSQL type', 'Nullability', 'Purpose', 'Validation']) assert(html.includes(label));
  assert.equal(html.includes('id="view-focus"'), false);
  assert.equal(html.includes('id="er-domain-links"'), false);
  assert.equal(html.includes('data-external-boundary='), false);
  assert(html.includes('URLSearchParams'));
  assert(html.includes('history.replaceState'));
  assert.match(html, /entityById\.has\(requestedEntity\)/);
  assert.match(html, /event\.key !== 'Tab'/);
  assert.match(html, /@media print/);
});
