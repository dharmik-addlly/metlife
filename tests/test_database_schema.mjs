import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const htmlPath = new URL('../03_aiae_database_schema.html', import.meta.url);

function loadArtifact() {
  const html = fs.readFileSync(htmlPath, 'utf8');
  const start = html.indexOf('const F =');
  const endMarker = 'const tableByName =';
  const end = html.indexOf(endMarker);
  assert(start >= 0, 'field/model source is embedded');
  assert(end > start, 'table index follows schemaModel');
  const sandbox = {};
  vm.runInNewContext(`${html.slice(start, end)};globalThis.model=schemaModel;`, sandbox);
  return { html, model: structuredClone(sandbox.model) };
}

test('canonical schema catalogue is complete and intentionally scoped', () => {
  const { model } = loadArtifact();
  assert.equal(model.tables.length, 34);
  assert.deepEqual(model.domains.map(({ id }) => id), [
    'access', 'projects', 'collaboration', 'artifacts', 'definition',
    'governance', 'delivery', 'monitoring', 'operations', 'langgraph'
  ]);
  assert.deepEqual(model.tables.slice(0, 5).map(({ name }) => name), [
    'regions', 'users', 'user_auth', 'sessions', 'project_members'
  ]);

  const tableByName = new Map(model.tables.map(table => [table.name, table]));
  assert.equal(tableByName.size, model.tables.length, 'table names are unique');
  for (const required of ['projects', 'project_versions', 'workflow_runs', 'artifacts',
    'artifact_links', 'requirements', 'data_mappings', 'work_items', 'agents',
    'approvals', 'pipeline_runs', 'uat_reviews', 'releases', 'monitor_configs',
    'metrics', 'observations', 'issues', 'audits', 'checkpoint_migrations',
    'checkpoints', 'checkpoint_blobs', 'checkpoint_writes']) {
    assert(tableByName.has(required), `Missing ${required}`);
  }
  for (const forbidden of ['passwords', 'sso_links', 'project_state', 'files', 'file_versions',
    'file_links', 'contexts', 'context_items', 'requirement_versions', 'mappings',
    'mapping_fields', 'designs', 'plans', 'tasks', 'task_links', 'agent_versions',
    'guardrails', 'decisions', 'builds', 'test_runs', 'test_results', 'uat_runs',
    'feedback', 'handovers', 'monitor_connections', 'monitor_contracts', 'signals',
    'signal_fields', 'findings', 'incidents', 'improvements', 'jobs', 'job_attempts',
    'outbox', 'notifications', 'events', 'guardrail_checks', 'store', 'store_migrations',
    'store_vectors', 'vector_migrations', 'leads', 'consents',
    'journeys', 'followups', 'handoffs_to_sales']) {
    assert.equal(tableByName.has(forbidden), false, `Removed or forbidden table ${forbidden}`);
  }

  assert.equal(model.tables.filter(table => table.owner === 'AIAE').length, 30);
  assert.equal(model.tables.filter(table => table.owner === 'LangGraph PostgresSaver').length, 4);
  assert.equal(model.tables.filter(table => table.owner === 'LangGraph PostgresStore').length, 0);

  const domainIds = new Set(model.domains.map(domain => domain.id));
  for (const table of model.tables) {
    assert(domainIds.has(table.domain), `${table.name} has a known domain`);
    for (const key of ['purpose', 'scope', 'mutability', 'owner', 'constraints', 'indexes', 'rls', 'retention']) {
      assert(table[key] && table[key].length !== 0, `${table.name}.${key} is documented`);
    }
    const fieldNames = new Set();
    for (const field of table.fields) {
      assert(field.name && field.type, `${table.name} field has a name and PostgreSQL type`);
      assert.equal(typeof field.nullable, 'boolean', `${table.name}.${field.name} has nullability`);
      assert(field.purpose && field.validation, `${table.name}.${field.name} is documented and validated`);
      assert(!fieldNames.has(field.name), `${table.name}.${field.name} is unique`);
      fieldNames.add(field.name);
      if (field.references) {
        const [targetTable, targetField] = field.references.split('.');
        assert(tableByName.has(targetTable), `${table.name}.${field.name} target table resolves`);
        assert(tableByName.get(targetTable).fields.some(item => item.name === targetField),
          `${table.name}.${field.name} target field resolves`);
      }
    }
    assert(table.fields.some(field => field.key.includes('PK')), `${table.name} has a primary key`);
    if (table.scope === 'project') {
      const names = new Set(table.fields.map(field => field.name));
      assert(names.has('project_id'), `${table.name} has a project boundary`);
      assert.equal(names.has('region_id'), false, `${table.name} derives region through projects`);
      assert(table.indexes.some(index => index.includes('project_id')), `${table.name} indexes project_id`);
    }
  }
});

test('authentication stores only hashes and limits local credentials', () => {
  const { html, model } = loadArtifact();
  const userAuth = model.tables.find(table => table.name === 'user_auth');
  const names = userAuth.fields.map(field => field.name);
  assert(names.includes('auth_type'));
  assert(names.includes('password_hash'));
  assert(names.includes('tenant_id'));
  assert(names.includes('subject_id'));
  assert(!names.includes('password'));
  assert(!names.includes('raw_password'));
  for (const table of model.tables) {
    for (const field of table.fields) {
      assert(!/^(password|secret|access_token|refresh_token)$/.test(field.name), `${table.name}.${field.name} is not a raw credential`);
    }
  }
  for (const phrase of ['Argon2id', 'development', 'break-glass', 'Microsoft Entra ID', 'immutable subject ID', 'token hash']) {
    assert(html.includes(phrase), `Authentication copy includes ${phrase}`);
  }
  const localLoginCopy = [...html.matchAll(/[^.]{0,90}(?:password login|username\/password)[^.]{0,120}/gi)].map(match => match[0]);
  assert(localLoginCopy.length > 0, 'local login restriction is visible');
  assert(localLoginCopy.every(copy => /development|break-glass/i.test(copy)), 'every local login mention is restricted');
});

test('partitions, DDL, and performance contracts are explicit', () => {
  const { html, model } = loadArtifact();
  assert.equal('guardrails' in model, false, 'guardrail rules are stored as versioned policies, not a duplicate catalogue');
  for (const tableName of ['observations', 'audits']) {
    const table = model.tables.find(item => item.name === tableName);
    assert.match(table.partition, /monthly/i);
    assert(table.partitionKey, `${tableName} declares its parent partition key`);
  }
  assert(model.latencyTargets.length >= 6);
  assert(model.latencyTargets.every(item => /target/i.test(item.qualifier)));

  const ddl = model.globalDdl.join('\n');
  for (const pattern of [
    /ENABLE ROW LEVEL SECURITY/i,
    /active project membership/i,
    /append-only audit/i,
    /workflow_runs_claim_idx/i,
    /approvals_pending_idx/i,
    /USING btree/i,
    /USING brin/i,
    /PARTITION BY RANGE/i
  ]) assert.match(ddl, pattern);
  assert.match(html, /initial engineering targets/i);
  assert.match(html, /not (?:an )?externally committed service level/i);
  assert.match(html, /PARTITION BY RANGE \(\$\{table\.partitionKey\}\)/);
});

test('PostgreSQL 16 defaults and platform policy scope are executable', () => {
  const { html, model } = loadArtifact();
  assert(html.includes("'gen_random_uuid()'"));
  assert.equal(html.includes('uuid_generate_v7()'), false);
  const policies = model.tables.find(table => table.name === 'policies');
  const projectId = policies.fields.find(field => field.name === 'project_id');
  assert.equal(policies.scope, 'regional');
  assert.equal(projectId.nullable, true);
  assert.match(policies.rls, /platform administrator|active project membership/i);
});

test('native LangGraph persistence is complete and isolated from AIAE workflow state', () => {
  const { html, model } = loadArtifact();
  const byName = new Map(model.tables.map(table => [table.name, table]));
  const fields = name => byName.get(name).fields.map(field => field.name);
  assert.deepEqual(fields('checkpoint_migrations'), ['v']);
  assert.deepEqual(fields('checkpoints'), [
    'thread_id', 'checkpoint_ns', 'checkpoint_id', 'parent_checkpoint_id', 'type', 'checkpoint', 'metadata'
  ]);
  assert.deepEqual(fields('checkpoint_blobs'), [
    'thread_id', 'checkpoint_ns', 'channel', 'version', 'type', 'blob'
  ]);
  assert.deepEqual(fields('checkpoint_writes'), [
    'thread_id', 'checkpoint_ns', 'checkpoint_id', 'task_id', 'task_path', 'idx', 'channel', 'type', 'blob'
  ]);
  assert(fields('workflow_runs').includes('thread_id'));
  assert(fields('workflow_runs').includes('current_node'));
  assert.match(byName.get('workflow_runs').purpose, /business-facing|AIAE-visible/i);
  assert.match(html, /PostgresSaver\.setup\(\)/);
  assert.match(html, /framework-managed/i);
  assert.equal(byName.has('store_vectors'), false);
  assert.equal(byName.has('vector_migrations'), false);
  assert.equal(byName.has('store'), false);
  assert.equal(byName.has('store_migrations'), false);
});

test('SSE is transient and policy outcomes reuse the append-only audit', () => {
  const { html, model } = loadArtifact();
  const byName = new Map(model.tables.map(table => [table.name, table]));
  for (const removed of ['events', 'notifications', 'outbox', 'guardrails', 'guardrail_checks']) {
    assert.equal(byName.has(removed), false);
  }
  const auditFields = byName.get('audits').fields.map(field => field.name);
  assert(auditFields.includes('policy_id'));
  assert.equal(auditFields.includes('guardrail_code'), false);
  assert(auditFields.includes('details'));
  assert.match(html, /Server-Sent Events|SSE/);
  assert.match(html, /Redis/i);
  assert.match(html, /REST/i);
});

test('page exposes compact interactions and safe deep links', () => {
  const { html } = loadArtifact();
  for (const id of ['schema-search', 'domain-links', 'table-modal', 'ddl-output']) {
    assert.match(html, new RegExp(`id=["']${id}["']`));
  }
  for (const signature of ['function tableDdl(table)', 'function openTable(name, initial = false)',
    'function closeTable()', "function filterTables(query, domain = 'all')", 'function setTableInUrl(name)']) {
    assert(html.includes(signature), `${signature} exists`);
  }
  assert(html.includes('URLSearchParams'));
  assert(html.includes('history.replaceState'));
  assert.match(html, /tableByName\.has\(requestedName\)/);
  assert.match(html, /@media print/);
  assert.match(html, /@media \(max-width: 640px\)/);
});
