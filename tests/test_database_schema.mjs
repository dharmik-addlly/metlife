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
  assert.equal(model.tables.length, 57);
  assert.deepEqual(model.domains.map(({ id }) => id), [
    'access', 'projects', 'memory', 'files', 'requirements', 'design',
    'agents', 'approvals', 'delivery', 'monitoring', 'operations'
  ]);
  assert.deepEqual(model.tables.slice(0, 6).map(({ name }) => name), [
    'regions', 'users', 'passwords', 'sso_links', 'sessions', 'project_members'
  ]);

  const tableByName = new Map(model.tables.map(table => [table.name, table]));
  assert.equal(tableByName.size, model.tables.length, 'table names are unique');
  for (const required of ['projects', 'project_versions', 'project_state', 'files',
    'file_versions', 'requirements', 'requirement_versions', 'approvals', 'decisions',
    'builds', 'test_runs', 'releases', 'monitor_contracts', 'metrics', 'observations',
    'incidents', 'improvements', 'jobs', 'outbox', 'audits']) {
    assert(tableByName.has(required), `Missing ${required}`);
  }
  for (const forbidden of ['leads', 'consents', 'journeys', 'followups', 'handoffs_to_sales']) {
    assert.equal(tableByName.has(forbidden), false, `Forbidden application table ${forbidden}`);
  }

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
    assert(table.fields.some(field => field.key === 'PK'), `${table.name} has a primary key`);
    if (table.scope === 'project') {
      const names = new Set(table.fields.map(field => field.name));
      const directBoundary = names.has('region_id') && names.has('project_id');
      assert(directBoundary || (table.parentBoundary && table.indexes.some(index => index.includes(table.parentBoundary))),
        `${table.name} has an indexed project boundary`);
    }
  }
});

test('authentication stores only hashes and limits local credentials', () => {
  const { html, model } = loadArtifact();
  const passwords = model.tables.find(table => table.name === 'passwords');
  const names = passwords.fields.map(field => field.name);
  assert(names.includes('password_hash'));
  assert(names.includes('hash_method'));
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

test('guardrails, partitions, DDL, and performance contracts are explicit', () => {
  const { html, model } = loadArtifact();
  assert.deepEqual(model.guardrails.map(item => item.id), Array.from({ length: 19 }, (_, index) => `G${String(index + 1).padStart(2, '0')}`));
  assert.equal(new Set(model.guardrails.map(item => item.id)).size, 19);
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
    /jobs_worker_claim_idx/i,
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
