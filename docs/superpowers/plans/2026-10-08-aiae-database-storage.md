# AIAE Database and Storage Artifacts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build three separate, self-contained HTML artifacts that document the complete AIAE platform PostgreSQL schema, its ER relationships, and its regional Azure Blob Storage architecture.

**Architecture:** The schema page owns the canonical 57-table catalogue and generates human-readable details and PostgreSQL DDL from structured data embedded in the page. The ER and Blob pages carry only the relationship and storage subsets they render; structural tests cross-check those subsets against the schema catalogue so the separate files cannot drift silently. All pages use the compact interaction patterns established by the existing AIAE HTML artifacts: domain navigation, focus mode, clickable nodes, accessible modals, deep links, and print-safe layouts.

**Tech Stack:** HTML5, CSS, vanilla JavaScript, PostgreSQL 16 DDL, Node.js built-in test runner, headless Chrome DevTools Protocol.

**Spec:** `docs/superpowers/specs/2026-10-08-aiae-database-storage-design.md`

## Global Constraints

- Model only the AIAE platform database; never define production lead, customer consent, journey, follow-up, or sales-handoff tables.
- Use exactly these deliverables: `03_aiae_database_schema.html`, `04_aiae_database_er_diagram.html`, and `05_aiae_blob_storage_architecture.html`.
- Keep every deliverable self-contained, offline-capable, and free of third-party runtime dependencies.
- Use short plural table names and UUID primary keys.
- Ordinary production access uses Microsoft Entra ID SSO; username/password is limited to development and approved break-glass users.
- Password values are represented only by Argon2id hashes; session values are represented only by one-way token hashes.
- Project-owned data is region- and project-bound, and all user-facing schema detail names the RLS behavior.
- Store large files and immutable evidence in regional Blob Storage; PostgreSQL stores metadata, relationships, lifecycle state, and checksums.
- Use four Blob containers exactly: `ingress-quarantine`, `project-content`, `delivery-evidence`, and `audit-archive`.
- Show initial engineering latency targets from the spec and label them as targets, not committed service levels.
- Partition `observations` and `audits`; provide the required B-tree, BRIN, partial, and worker-claim indexes.
- Treat approvals, decisions, guardrail checks, file versions, and audits as immutable or append-only.
- Use ASCII in source files. Display arrows with HTML entities or CSS, not source Unicode.
- Use compact operational layouts, cards only for repeated records or framed tools, no nested cards, and no page-level horizontal overflow.
- Clicking a table, entity, container, or flow step opens a modal; detailed fields and DDL do not remain expanded on the main canvas.
- Preserve unrelated working-tree changes and deletions.

## Review Focus

- A deep link containing an unknown table, entity, or container ID must leave the page usable and must not open an empty modal; Task 1, Task 2, and Task 3 browser assertions cover this.
- Long field descriptions and DDL identifiers must wrap inside the modal at 320 px without horizontal page overflow; Task 4 checks geometry on every page.
- A diagram relationship referencing a missing or misspelled table must fail the structural suite; Task 2 cross-validates every endpoint against the schema catalogue.
- A local-password field or copy that implies ordinary production password access must fail the schema contract; Task 1 asserts allowed fields and authentication wording.
- A Blob key containing a filename, email address, customer identifier, or descriptive business text must fail the storage contract; Task 3 validates every path template and prohibited token.

---

## File Structure

- `03_aiae_database_schema.html` - canonical schema model, searchable domain/table UI, table modal, generated DDL, performance and security summaries.
- `04_aiae_database_er_diagram.html` - domain-grouped ER graph, relationships, table detail modal, focus mode, and deep links.
- `05_aiae_blob_storage_architecture.html` - storage accounts, containers, object paths, upload/retrieval/deletion flows, controls, and detail modal.
- `tests/test_database_schema.mjs` - schema completeness, security, DDL, field, index, partition, and forbidden-table contracts.
- `tests/test_database_er_diagram.mjs` - entity/relationship completeness and cross-page schema consistency.
- `tests/test_blob_storage_architecture.mjs` - storage container, path, lifecycle, security, and database-reference contracts.
- `tests/browser_database_artifacts.mjs` - responsive rendering, interactions, deep links, modals, print mode, and runtime exception checks for all three pages.

### Task 1: Canonical PostgreSQL Schema Page

**Files:**
- Create: `03_aiae_database_schema.html`
- Create: `tests/test_database_schema.mjs`

**Interfaces:**
- Consumes: The table, field, authentication, performance, RLS, and retention decisions in the approved spec.
- Produces: An embedded `const schemaModel={...};` object with `domains`, `tables`, `guardrails`, `latencyTargets`, and `globalDdl` properties. Each table has `name`, `domain`, `purpose`, `scope`, `mutability`, `fields`, `constraints`, `indexes`, `rls`, `retention`, and optional `partition` properties. Task 2 parses this object to validate ER entity names. Task 3 relies on the exact table names `files`, `file_versions`, `file_links`, and `holds`.

- [ ] **Step 1: Write the failing schema contract tests**

Create tests that parse `schemaModel` from the HTML and assert:

```javascript
assert.equal(model.tables.length, 57);
assert.deepEqual(model.domains.map(domain => domain.id), [
  'access', 'projects', 'memory', 'files', 'requirements', 'design',
  'agents', 'approvals', 'delivery', 'monitoring', 'operations'
]);
assert.deepEqual(model.tables.slice(0, 6).map(table => table.name), [
  'regions', 'users', 'passwords', 'sso_links', 'sessions', 'project_members'
]);
for (const required of ['projects', 'project_versions', 'project_state', 'files',
  'file_versions', 'requirements', 'requirement_versions', 'approvals', 'decisions',
  'builds', 'test_runs', 'releases', 'monitor_contracts', 'metrics', 'observations',
  'incidents', 'improvements', 'jobs', 'outbox', 'audits']) {
  assert(tableByName.has(required), `Missing ${required}`);
}
for (const forbidden of ['leads', 'consents', 'journeys', 'followups', 'handoffs_to_sales']) {
  assert.equal(tableByName.has(forbidden), false);
}
```

Also assert that:

- Every field has a PostgreSQL type, nullability, purpose, and validation description.
- Every primary and foreign key target resolves.
- Every table name and field name is unique in its scope.
- Project-scoped tables expose `region_id` and `project_id` directly or name an indexed parent boundary.
- `passwords` contains `password_hash` and `hash_method`, but no `password`, `raw_password`, or reversible credential field.
- The page says Argon2id, development, break-glass, Microsoft Entra ID, immutable subject ID, and token hash.
- G01 through G19 appear exactly once in the seed catalogue.
- `observations` and `audits` are monthly partitioned.
- DDL includes row-level security, active-membership policy, append-only audit protection, worker claim index, partial pending-approval index, B-tree and BRIN indexes.
- The IDs `schema-search`, `domain-links`, `table-modal`, and `ddl-output` exist.
- Search and deep-link code use `URLSearchParams`, `history.replaceState`, and safe unknown-ID handling.

- [ ] **Step 2: Run the schema tests and verify RED**

Run: `node --test tests/test_database_schema.mjs`

Expected: FAIL because `03_aiae_database_schema.html` and `schemaModel` do not exist.

- [ ] **Step 3: Implement the schema model and page shell**

Create `03_aiae_database_schema.html` with the eleven domains and these 57 tables:

```text
regions, users, passwords, sso_links, sessions, project_members,
projects, project_versions, project_state,
conversations, messages, checkpoints,
files, file_versions, file_links, holds, contexts, context_items,
requirements, requirement_versions, mappings, mapping_fields,
designs, plans, tasks, task_links,
agents, agent_versions, policies, guardrails, guardrail_checks,
approvals, decisions,
repositories, changes, builds, test_runs, test_results, uat_runs, feedback,
handovers, releases, deployments,
monitor_connections, monitor_contracts, signals, signal_fields, metrics,
observations, findings, incidents, improvements,
jobs, job_attempts, outbox, notifications, audits
```

Use an operational header, table count, authentication/storage/performance summary band, domain navigation, search field, unframed domain sections, and compact table rows. Keep details out of the main page.

- [ ] **Step 4: Implement table details and DDL generation**

Implement these browser functions:

```javascript
function tableDdl(table) -> string
function openTable(name, initial = false) -> void
function closeTable() -> void
function filterTables(query, domain = 'all') -> void
function setTableInUrl(name) -> void
```

The modal must show purpose, scope, mutability, owner, fields, keys, constraints, indexes, RLS, retention, partition behavior, and generated DDL. Include global DDL for extensions, reusable update timestamp behavior, RLS session variables, partition templates, append-only protections, and G01-G19 seed rows.

- [ ] **Step 5: Add unknown deep-link and authentication safety tests**

Extend the structural test to assert that deep-link lookup verifies `tableByName.has(requestedName)` before opening. Assert all password-login copy contains either `development` or `break-glass`, and no schema field matches `/^(password|secret|access_token|refresh_token)$/`.

- [ ] **Step 6: Run schema tests and verify GREEN**

Run: `node --test tests/test_database_schema.mjs`

Expected: all schema contract tests PASS.

- [ ] **Step 7: Commit Task 1**

```bash
git add 03_aiae_database_schema.html tests/test_database_schema.mjs
git commit -m "feat: add AIAE database schema artifact"
```

### Task 2: ER Diagram Page

**Files:**
- Create: `04_aiae_database_er_diagram.html`
- Create: `tests/test_database_er_diagram.mjs`

**Interfaces:**
- Consumes: Task 1 `schemaModel.tables[].name`, domain IDs, field names, and foreign-key targets.
- Produces: An embedded `const erModel={domains,entities,relationships};` where every entity ID equals a Task 1 table name and every relationship is `{from,to,fromField,toField,cardinality,label}`. Task 4 uses DOM attributes `data-entity`, `data-domain`, `data-from`, and `data-to` for browser QA.

- [ ] **Step 1: Write the failing ER structural tests**

Parse `schemaModel` from Task 1 and `erModel` from the new page. Assert:

```javascript
const schemaNames = new Set(schema.tables.map(table => table.name));
assert.equal(er.entities.length, 57);
for (const entity of er.entities) assert(schemaNames.has(entity.id));
for (const edge of er.relationships) {
  assert(schemaNames.has(edge.from));
  assert(schemaNames.has(edge.to));
  assert(fieldExists(edge.from, edge.fromField));
  assert(fieldExists(edge.to, edge.toField));
}
```

Also assert:

- All eleven schema domains appear.
- Authentication shows both `passwords -> users` and `sso_links -> users`.
- Project ownership, file metadata, version anchors, approvals, release lineage, monitoring, and audit relationships are present.
- Application customer data is one external boundary label, not an entity.
- `entity-modal`, All/Focus controls, domain links, deep-link handling, keyboard focus trapping, and print CSS exist.
- Unknown entity IDs are checked before modal opening.

- [ ] **Step 2: Run ER tests and verify RED**

Run: `node --test tests/test_database_er_diagram.mjs`

Expected: FAIL because the ER page and model do not exist.

- [ ] **Step 3: Implement the ER model and compact graph**

Create a domain-banded graph with compact entity nodes. Each node shows only table name, primary key, and up to three major foreign keys. Render relationship paths in a background SVG using measured DOM positions after layout. Provide All and Focus modes and collapsible domain sections.

Do not attempt to show every field or label every line. Mark ownership lines, version lines, and evidence links with distinct restrained styles. Keep the PostgreSQL-to-Blob link visible from `file_versions` to an external Blob boundary.

- [ ] **Step 4: Implement entity modal and route-safe deep links**

Implement:

```javascript
function openEntity(id, initial = false) -> void
function setDomainMode(mode, domainId) -> void
function layoutRelationships() -> void
```

The modal shows the entity purpose, key fields, incoming/outgoing relationships, cardinality, governing version, and related schema-page deep link. `?entity=<id>&domain=<id>&view=focus` opens the canonical entity; unknown values are ignored without throwing.

- [ ] **Step 5: Run ER tests and verify GREEN**

Run: `node --test tests/test_database_er_diagram.mjs`

Expected: all ER and schema cross-consistency tests PASS.

- [ ] **Step 6: Commit Task 2**

```bash
git add 04_aiae_database_er_diagram.html tests/test_database_er_diagram.mjs
git commit -m "feat: add AIAE database ER diagram"
```

### Task 3: Blob Storage Architecture Page

**Files:**
- Create: `05_aiae_blob_storage_architecture.html`
- Create: `tests/test_blob_storage_architecture.mjs`

**Interfaces:**
- Consumes: Task 1 table names `files`, `file_versions`, `file_links`, `holds`, `jobs`, and `audits`; spec container names and object path templates.
- Produces: An embedded `const storageModel={accountPattern,containers,flows,controls,databaseLinks,failureRoutes};`. Task 4 uses `data-storage-node`, `data-flow`, and `storage-modal`.

- [ ] **Step 1: Write the failing Blob storage contract tests**

Assert:

```javascript
assert.equal(storage.accountPattern, 'aiae-{region}-{environment}');
assert.deepEqual(storage.containers.map(item => item.id), [
  'ingress-quarantine', 'project-content', 'delivery-evidence', 'audit-archive'
]);
assert.equal(storage.databaseLinks.map(link => link.table).sort(),
  ['audits', 'file_links', 'file_versions', 'files', 'holds', 'jobs'].sort());
```

Also assert:

- Project content uses `{project_id}/{file_type}/{file_id}/v{version_no}/{object_id}`.
- Delivery evidence uses `{project_id}/{release_id}/{evidence_type}/{object_id}`.
- Archive uses `{year}/{month}/{project_id}/{object_id}`.
- Paths contain no filename, email, customer, lead, consent, name, or descriptive-text token.
- Upload includes authorize, direct quarantine upload, checksum, malware/type scan, promotion, immutable database record, and async extraction/indexing.
- Retrieval includes session, region, membership, classification, purpose, audit, and short-lived read grant.
- Deletion includes pending state, hold/dependency checks, background deletion, verification, tombstone, and derived-copy cleanup.
- Failure routes cover orphan Blob, missing Blob, failed scan, checksum mismatch, duplicate request, audit failure, and regional failure.
- Encryption, private networking, no cross-region fallback, retention, legal hold, versioning, and backup controls appear.
- Unknown storage deep links are ignored safely.

- [ ] **Step 2: Run Blob tests and verify RED**

Run: `node --test tests/test_blob_storage_architecture.mjs`

Expected: FAIL because the Blob architecture page and model do not exist.

- [ ] **Step 3: Implement the storage account and container view**

Create a compact regional storage diagram with PostgreSQL metadata on the left, the regional storage account in the center, and approved workers/consumers on the right. Show the four containers as repeated items with purpose, allowed content, immutability, retention, and object pattern. Do not display fake customer files.

- [ ] **Step 4: Implement upload, retrieval, evidence, and deletion flows**

Use tabs or a segmented control for the four flows. Each flow is a connected sequence of small steps; clicking a step opens `storage-modal` with actor, input, output, security checks, database writes, failure behavior, and latency mode (`synchronous` or `asynchronous`).

Add controls sections for regional separation, encryption, private endpoints, scanning, short-lived grants, legal holds, lifecycle rules, reconciliation, and restore safety.

- [ ] **Step 5: Run Blob tests and verify GREEN**

Run: `node --test tests/test_blob_storage_architecture.mjs`

Expected: all Blob storage tests PASS.

- [ ] **Step 6: Commit Task 3**

```bash
git add 05_aiae_blob_storage_architecture.html tests/test_blob_storage_architecture.mjs
git commit -m "feat: add AIAE blob storage architecture"
```

### Task 4: Cross-Artifact Browser QA and Final Integration

**Files:**
- Create: `tests/browser_database_artifacts.mjs`
- Modify: `03_aiae_database_schema.html`
- Modify: `04_aiae_database_er_diagram.html`
- Modify: `05_aiae_blob_storage_architecture.html`

**Interfaces:**
- Consumes: Task 1 `data-table`, Task 2 `data-entity`/relationship paths, and Task 3 `data-storage-node`/flow controls.
- Produces: One repeatable Chrome CDP browser suite that serves all pages from an ephemeral local HTTP server and optionally writes screenshots when `AIAE_SCREENSHOT_DIR` is set.

- [ ] **Step 1: Write the failing browser QA harness**

Create a Node test runner using built-in `http`, `child_process`, and WebSocket support. For each page at 1440x1000, 1024x768, 768x900, 390x844, and 320x700, assert:

```javascript
assert.equal(document.documentElement.scrollWidth > innerWidth, false);
assert.equal(clippedInteractiveLabels, 0);
assert.equal(runtimeExceptions.length, 0);
```

Add page-specific checks:

- Schema: 57 table controls; search `password` finds `passwords`; domain focus works; every table modal opens; DDL contains `CREATE TABLE`; unknown `?table=` stays closed.
- ER: 57 entity controls; every non-root entity has a rendered incoming relationship or documented external status; domain focus works; every entity modal opens; unknown `?entity=` stays closed.
- Blob: four containers; all four flow modes render; every storage node modal opens; object paths fit mobile; unknown `?node=` stays closed.
- All pages: Escape and close button work, Tab stays inside an open modal, deep links open valid records, closing removes the query parameter, and print mode exposes all domains/sections.
- Capture one desktop, one mobile, and one mobile-modal screenshot per page when the screenshot directory is provided.

- [ ] **Step 2: Run browser QA and verify RED**

Run: `node tests/browser_database_artifacts.mjs`

Expected: FAIL on one or more missing browser contracts or layout defects not covered by structural tests.

- [ ] **Step 3: Fix only the observed browser and integration failures**

Adjust responsive grid constraints, modal overflow, line layout, query cleanup, print styles, or accessible labels as identified by Step 2. Do not add new schema scope during this task.

- [ ] **Step 4: Run the complete structural suite**

Run:

```bash
node --test tests/test_database_schema.mjs tests/test_database_er_diagram.mjs tests/test_blob_storage_architecture.mjs
```

Expected: all structural tests PASS with zero failures.

- [ ] **Step 5: Run browser QA and inspect screenshots**

Run:

```bash
mkdir -p /tmp/aiae-database-artifacts
AIAE_SCREENSHOT_DIR=/tmp/aiae-database-artifacts node tests/browser_database_artifacts.mjs
```

Expected: all viewport, modal, deep-link, print, interaction, and runtime checks PASS. Inspect all generated screenshots for unreadable line crossings, clipped text, blank content, or incoherent overlap.

- [ ] **Step 6: Run final static checks**

Run:

```bash
git diff --check
rg -n -i "CREATE TABLE (leads|consents|journeys|followups)|plaintext password|cross-region fallback" 03_aiae_database_schema.html 04_aiae_database_er_diagram.html 05_aiae_blob_storage_architecture.html
```

Expected: `git diff --check` exits 0. The prohibited-content search returns no schema definition or unsafe claim; descriptive exclusion text is reviewed manually and is permitted.

- [ ] **Step 7: Commit Task 4**

```bash
git add 03_aiae_database_schema.html 04_aiae_database_er_diagram.html 05_aiae_blob_storage_architecture.html tests/browser_database_artifacts.mjs
git commit -m "test: verify AIAE database artifacts"
```

- [ ] **Step 8: Start a local server and verify all URLs**

Start an available localhost port with `python3 -m http.server`, then verify all three pages return HTTP 200. Keep the server running and report the exact URLs.

Expected URLs use this form:

```text
http://127.0.0.1:<port>/03_aiae_database_schema.html
http://127.0.0.1:<port>/04_aiae_database_er_diagram.html
http://127.0.0.1:<port>/05_aiae_blob_storage_architecture.html
```

## Completion Contract

- The three standalone HTML files exist and open locally.
- The schema page contains all 57 approved AIAE tables and implementation-ready DDL.
- Both authentication methods are represented securely and production password use is restricted.
- The ER diagram has no unresolved or dangling relationship.
- The Blob page explains why storage is needed, how it is organized, and how every lifecycle flow behaves.
- Structural and browser suites pass from a fresh run.
- Desktop and mobile screenshots have been inspected.
- A localhost server is running and all three URLs return HTTP 200.
- No unrelated working-tree change or deletion is restored, modified, staged, or committed.
