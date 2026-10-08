# AIAE Platform Database and Blob Storage Design

**Date:** 2026-10-08  
**Status:** Approved conversational design, pending written-spec review  
**References:**

- `AIAE Lead Nurturing Platform – Regional Pilot Blueprint.html`
- `METLIFE_AIAE_UI_PROTOTYPE.html`

## 1. Objective

Create an implementation-ready data design for the AIAE platform itself. The design must cover the complete lifecycle shown in the blueprint and prototype while remaining small enough to understand and operate.

The implementation will produce three separate standalone pages:

1. `03_aiae_database_schema.html` - searchable PostgreSQL schema, fields, constraints, indexes, ownership, retention, and expandable DDL.
2. `04_aiae_database_er_diagram.html` - compact relationship diagram with clickable table details.
3. `05_aiae_blob_storage_architecture.html` - regional Blob containers, object paths, upload and retrieval flows, lifecycle rules, and failure handling.

## 2. Scope Boundaries

### Included

- Authentication through username/password and Microsoft Entra ID SSO.
- Regional and project access controls.
- Project setup, conversation history, context, and saved execution progress.
- Uploaded sources and generated artifacts.
- Requirements, mappings, designs, prototypes, plans, and tasks.
- Agent versions, policies, guardrails, and controlled tool execution evidence.
- Human approval requests and decisions.
- Repository changes, builds, tests, UAT, handover, releases, and deployments.
- Monitoring contracts, approved signal definitions, metrics, observations, findings, incidents, and improvements.
- Jobs, retries, notifications, outbox messages, retention holds, and immutable audit history.
- Regional Azure Blob Storage for large files and immutable evidence.

### Excluded

- Production lead records.
- Customer contact details, consent records, journeys, follow-ups, and sales handoffs.
- Application-owned operational tables.
- Secrets, credentials, access tokens, or raw session tokens.
- Unapproved copies of source-system data.
- Cross-region analytics or replication.

The application database described in the blueprint remains separate. AIAE may store approved metadata, aggregates, and evidence references, but not unrestricted application records.

## 3. Architecture

Each region and environment has its own PostgreSQL database and Azure Blob Storage account. A record never moves to another region through ordinary application behavior.

```text
Browser
  -> Regional AIAE API
      -> Regional PostgreSQL
      -> Regional Azure Blob Storage
      -> Regional job queue and workers
      -> Approved identity, repository, build, and monitoring services
```

PostgreSQL is the system of record for identity links, project metadata, relationships, workflow state, approvals, and audit references. Blob Storage holds large binary or immutable content. Background workers perform extraction, indexing, scans, reports, and retention work.

## 4. Naming and Data Conventions

- Table names use short plural nouns: `users`, `projects`, `files`, `approvals`, `builds`, `metrics`, and `audits`.
- Primary keys use UUIDv7-compatible `uuid` values.
- Foreign keys use `<table-singular>_id`.
- Project-owned records include `region_id` and `project_id`.
- Mutable rows include `version_no`, `created_at`, `updated_at`, and optimistic concurrency through `lock_version` where concurrent edits are possible.
- Immutable rows never update after insertion. Corrections create a new version or compensating event.
- Timestamps use `timestamptz` in UTC. User-facing timezones are stored separately as IANA timezone names.
- Enumerated workflow values use checked text columns unless a value is truly permanent.
- JSONB is allowed only for small bounded provider payloads, result details, and display metadata.
- Human-readable filenames and sensitive text never appear in Blob object keys.
- Soft deletion is used only when policy requires recovery or a two-stage purge. Otherwise records use explicit status and retention timestamps.

## 5. Authentication and Access

### Authentication modes

1. **Microsoft Entra ID SSO** is the normal company sign-in method.
2. **Username/password** is enabled only for local development and specifically approved break-glass administrators.

Both methods resolve to the same `users` row. Login method never grants project permission by itself.

### Authentication tables

#### `users`

Stores the platform account and lifecycle state.

Key fields: `id`, `region_id`, `username`, `email`, `display_name`, `status`, `user_type`, `last_login_at`, `created_at`, `updated_at`.

Constraints:

- Case-insensitive unique username within a region.
- Case-insensitive unique email within a region when present.
- `user_type` is `employee`, `service`, `break_glass`, or `development`.
- Ordinary production employees must have an active SSO link.

#### `passwords`

Stores one local credential per eligible user.

Key fields: `user_id`, `password_hash`, `hash_method`, `changed_at`, `failed_count`, `locked_until`, `expires_at`, `must_change`.

Controls:

- Argon2id hashes only.
- No plaintext, reversible encryption, password hint, or previous password value.
- Local password rows are rejected for ordinary production users.
- Authentication failures use generic responses and are recorded in `audits`.

#### `sso_links`

Links a user to Microsoft Entra ID.

Key fields: `id`, `user_id`, `provider`, `tenant_id`, `subject_id`, `provider_email`, `linked_at`, `last_login_at`, `status`.

Constraints:

- Unique `(provider, tenant_id, subject_id)`.
- Provider identity is matched by immutable subject/object ID, not email alone.

#### `sessions`

Stores revocable authenticated sessions.

Key fields: `id`, `user_id`, `auth_method`, `token_hash`, `issued_at`, `expires_at`, `last_seen_at`, `revoked_at`, `ip_hash`, `user_agent_hash`.

Controls:

- Only a one-way token hash is stored.
- Expired and revoked sessions cannot be reused.
- Password and SSO sessions follow the same authorization path after authentication.

#### `project_members`

Grants a user or service identity a role in one project.

Key fields: `id`, `region_id`, `project_id`, `user_id`, `role`, `granted_by`, `granted_at`, `expires_at`, `revoked_at`.

Constraints:

- One active membership per `(project_id, user_id, role)`.
- Permission removal takes effect independently of active sessions.

## 6. Core Schema

### 6.1 Regional projects

#### `regions`

Approved regional deployment identifiers, timezone, residency code, and status.

#### `projects`

Stable project identity, region, name, owner, purpose, lifecycle status, active working version, active released version, and retention class.

#### `project_versions`

Immutable project scope snapshots. Stores version number, source version, status, change reason, created by, and timestamps.

#### `project_state`

Compact read model for the current screen: current stage, open task, pending approval count, open finding count, last activity time, and current version references. It is updated transactionally from authoritative records and may be rebuilt.

### 6.2 Conversations and saved progress

#### `conversations`

Project conversation threads with title, type, status, created by, and last-message timestamp.

#### `messages`

Immutable conversation messages with sender type, user or agent identity, message body, source version, and created time. Messages use cursor pagination by `(conversation_id, created_at, id)`.

#### `checkpoints`

Saved orchestration progress: workflow name, workflow version, project version, current node, status, state checksum, resume token hash, and last successful step. Large state snapshots are stored as file versions.

### 6.3 Files and project memory

#### `files`

Stable logical artifact identity. Fields include project, type, title, classification, owner, current version, status, retention class, and deletion state.

#### `file_versions`

Immutable physical object version. Fields include Blob account/container/key, Blob version ID, checksum, byte size, content type, scan result, extraction status, encryption key version, source file version, created by, and retention date.

#### `file_links`

Links a file version to a requirement, design, approval, test, release, finding, incident, or other governed record. Links include purpose and display order.

#### `holds`

Legal, investigation, or regulatory holds. A hold prevents automated deletion of the linked file version or audit partition.

#### `contexts`

Versioned context packages derived from approved sources and conversations. Stores project version, status, summary, policy version, checksum, and approval reference.

#### `context_items`

Connects context packages to source file versions, conversation messages, requirements, facts, assumptions, open questions, and citations.

### 6.4 Requirements and mappings

#### `requirements`

Stable requirement identity, category, owner, status, and current version.

#### `requirement_versions`

Immutable requirement text, rationale, acceptance rule, source links, project version, author, and superseded version.

#### `mappings`

Versioned mapping set for one project version, including status, source-system label, target contract, and owner.

#### `mapping_fields`

Source field, target field, transformation, validation, required state, classification, owner, and permitted purpose.

### 6.5 Design and planning

#### `designs`

Versioned architecture, schema, prototype, or decision record. Stores type, version, status, based-on project version, checksum, and current file version.

#### `plans`

Versioned implementation or change plan with scope, status, risk level, base version, proposed version, and approval status.

#### `tasks`

Plan tasks with owner type, status, sequence, required agent version, input/output contract, attempt count, and completion evidence.

#### `task_links`

Explicit task dependencies and invalidation relationships.

### 6.6 Agents, policy, and guardrails

#### `agents`

Stable agent identity, purpose, owner, region scope, status, and current version.

#### `agent_versions`

Immutable model, prompt, workflow, tools, input/output contract, time/cost limits, fallback configuration, and approval status.

#### `policies`

Immutable platform or project policy versions, effective dates, owner, activation decision, and parent platform policy. Project policies cannot weaken platform policies.

#### `guardrails`

The G01-G19 catalogue: name, group, check description, enforcement point, failure behavior, and owner.

#### `guardrail_checks`

Immutable execution results linking the guardrail, policy version, governed action, status, evidence, failure route, and timestamp.

### 6.7 Approvals

#### `approvals`

Approval request for an exact subject and version. Fields include type, subject kind, subject ID, subject version, required role, status, due date, policy version, requested by, and requested time.

#### `decisions`

Immutable human decisions. Fields include approval, authenticated reviewer, reviewer role, decision, reason, decided version, evidence link, timestamp, and next review date.

Controls:

- A decision cannot approve a different or superseded subject version.
- Agent identities cannot create human decisions.
- Rejected, revised, deferred, and expired decisions remain visible.
- A new subject version requires a new approval unless an explicit carry-forward rule is allowed and audited.

### 6.8 Build, test, and release

#### `repositories`

Provider, repository identity, default branch, regional connection, secret reference, and connection status. No credential value is stored.

#### `changes`

Managed change record linking project version, proposal, branch, commit, scope, status, and base release.

#### `builds`

Build job, commit, pipeline, image digest, package manifest, scanner status, start/end times, and immutable evidence file.

#### `test_runs`

Test execution identity, type, environment, build, image digest, status, totals, start/end times, and evidence file.

#### `test_results`

Scenario result linked to requirement version, expected outcome, actual outcome, status, duration, evidence, and defect reference.

#### `uat_runs`

UAT environment, exact image, project version, status, start/end times, business owner, and evidence package.

#### `feedback`

UAT or reviewer feedback with source, severity, status, resolution, affected version, and retest evidence.

#### `handovers`

Versioned receiving owner, runbook, support route, rollback version, known issues, evidence package, and acceptance status.

#### `releases`

Immutable approved release identity, project version, image digest, approval, status, release window, rollback release, and monitoring contract.

#### `deployments`

Environment deployment attempt, release, status, regional target, start/end times, failure reason, rollback result, and evidence.

### 6.9 Monitoring and improvement

#### `monitor_connections`

Read-only connection between an AIAE project and an approved released application. Stores purpose, owner, live release, status, and expiry.

#### `monitor_contracts`

Versioned monitoring agreement with mode, baseline window, comparison window, timezone, retention rule, redaction rule, owners, and approval.

#### `signals`

Approved source metadata: source type, source owner, endpoint reference, read scope, status, and contract version.

#### `signal_fields`

Permitted field name, purpose, classification, redaction, validation, retention, and approval. No unrestricted source schema is copied.

#### `metrics`

Versioned technical, business, agent, or guardrail metric definition with description, unit, target, warning threshold, breach threshold, dimensions, and owner.

#### `observations`

Time-partitioned metric values with project, contract, metric, window, observed value, sample size, confidence method, affected version, and evidence file. It stores permitted aggregates, not raw lead records.

#### `findings`

Normal, watch, inconclusive, backlog, or closed finding with observed/expected values, variance, affected requirement/version, owner, evidence, and status.

#### `incidents`

Severity, impact, root cause status, containment, recovery status, owner, timestamps, release, and evidence links.

#### `improvements`

Evidence-backed proposal with hypothesis, expected effect, risk, scope version, source finding, status, approval, resulting change, and measured outcome.

### 6.10 Platform operations

#### `jobs`

Asynchronous operation with type, project, priority, status, idempotency key, available time, attempt limit, timeout, and payload reference.

#### `job_attempts`

Immutable attempt start/end, worker, status, error class, retry decision, and evidence reference.

#### `outbox`

Transactional messages waiting for approved external delivery. Workers claim rows with `FOR UPDATE SKIP LOCKED`.

#### `notifications`

Recipient, channel, template, approval or incident reference, status, attempt count, and sent time. Sensitive evidence is never copied into notification payloads.

#### `audits`

Append-only action history: region, project, actor, actor type, action, subject, subject version, policy version, request correlation, result, timestamp, and evidence reference. Updates and deletes are denied to application roles.

## 7. Relationships and Integrity

- `regions` owns users, projects, and regional service configuration.
- `projects` owns all project lifecycle records.
- `project_versions` is the version anchor for requirements, mappings, designs, plans, builds, tests, approvals, releases, and improvements.
- `files` and `file_versions` are the single metadata model for Blob objects.
- `file_links` attaches evidence without duplicating Blob metadata.
- `approvals` and `decisions` govern exact immutable subject versions.
- `guardrail_checks` links every enforced control to policy and evidence.
- `releases` link the same image digest that passed testing and UAT.
- Monitoring records link to an approved connection, contract version, released version, and evidence.
- Deletion of a project is blocked while releases, unresolved incidents, active holds, or retained audit requirements exist.

Foreign keys use restrictive deletion by default. Cascades are limited to temporary child data whose lifecycle cannot outlive its parent, such as unsubmitted drafts.

## 8. Performance and Latency

### Service targets

- Common indexed metadata query: database p95 below 50 ms.
- Project overview API: p95 below 200 ms.
- Approval queue API: p95 below 200 ms.
- Conversation page API: p95 below 250 ms.
- Project search API: p95 below 500 ms.
- Monitoring ingestion acknowledgement: below 1 second.
- Large file transfer: direct client-to-Blob transfer using a short-lived, narrowly scoped upload grant.

These are initial engineering targets, not externally committed service levels.

### Indexing

- Project-owned tables begin important composite indexes with `(region_id, project_id)`.
- `project_members` has an active membership partial index.
- `approvals` has partial indexes for pending requests by project, role, and due date.
- `messages` uses `(conversation_id, created_at DESC, id DESC)` for cursor pagination.
- `requirements` and other current-version lookups use `(project_id, current_version_id)`.
- `jobs` uses `(status, available_at, priority)` for worker claims.
- `audits` and `observations` use monthly time partitions, B-tree project/time indexes, and BRIN time indexes for long ranges.
- Selective JSONB fields may use GIN indexes only after query evidence demonstrates need.
- Vector search, if approved, uses a separate chunk table and HNSW index. It is not part of synchronous writes.

### Read and write behavior

- `project_state` prevents dashboard screens from joining the full lifecycle.
- API list endpoints use keyset pagination.
- Monitoring writes are batched and idempotent.
- Slow extraction, indexing, evidence generation, and retention work run as jobs.
- External calls occur after transaction commit through `outbox`.
- Connection pooling is required; transactions remain short.
- Authorization checks use indexed region, project, and user values.
- Historical partitions can be archived without blocking active tables.

## 9. Row-Level Security

The API sets verified session variables for region and user. PostgreSQL row-level security checks both regional scope and active project membership.

Rules:

- A user can access a project only through an active `project_members` row.
- Service identities receive explicit project and operation scope.
- Cross-region IDs are rejected even if a UUID is known.
- Break-glass access requires an active approval, expiry time, and audit reason.
- Background workers process only the project and operation encoded in the claimed job.
- Audit and approval decision rows are append-only for application roles.

## 10. Blob Storage Design

Each region and environment has a separate account:

```text
aiae-{region}-{environment}
├── ingress-quarantine
├── project-content
│   └── {project_id}/{file_type}/{file_id}/v{version_no}/{object_id}
├── delivery-evidence
│   └── {project_id}/{release_id}/{evidence_type}/{object_id}
└── audit-archive
    └── {year}/{month}/{project_id}/{object_id}
```

### Container purpose

- `ingress-quarantine`: newly uploaded objects before checksum, malware, type, size, and policy validation.
- `project-content`: approved uploaded sources, extracted text, context packages, designs, plans, prototypes, and generated project artifacts.
- `delivery-evidence`: immutable build, scan, test, UAT, handover, release, monitoring, and incident evidence.
- `audit-archive`: encrypted exports of closed database partitions when policy permits archival.

### Blob metadata

Blob metadata contains only opaque identifiers and operational controls: `region_id`, `project_id`, `file_id`, `file_version_id`, classification code, checksum, retention class, and encryption key version. Descriptive and sensitive metadata stays in PostgreSQL.

### Upload flow

```text
Create upload session
-> authorize region, project, type, size, and purpose
-> issue short-lived write-only grant for one quarantine key
-> upload directly to Blob
-> verify checksum and content length
-> malware and file-type scan
-> validate classification and destination
-> promote server-side to final container
-> insert immutable file_versions row
-> queue extraction and optional indexing
-> make version available to authorized project users
```

### Retrieval flow

```text
Request file version
-> verify session, region, project membership, classification, and purpose
-> audit access decision
-> issue short-lived read-only grant for one Blob version
-> stream directly from regional Blob Storage
```

### Retention and deletion

1. Retention policy marks a version `delete_pending`.
2. Active holds, open incidents, release dependencies, and approval evidence are checked.
3. A background job deletes the exact Blob version.
4. Blob deletion is verified.
5. PostgreSQL records a tombstone and deletion evidence.
6. Search chunks and derived copies are deleted in the same governed job.

Backups remain in-region. Deleted source content cannot be restored into active search or context through backup recovery.

## 11. Failure Handling

- Upload without database completion: orphan cleanup deletes unreferenced quarantine objects after a short grace period.
- Database record without promoted Blob: version remains unavailable and a reconciliation job repairs or closes it.
- Failed scan: object stays quarantined, access is denied, and the owner receives a notification.
- Checksum mismatch: promotion is rejected and the upload session closes as failed.
- Duplicate request: idempotency key returns the existing operation.
- Concurrent review: optimistic locking rejects stale updates.
- Approval version mismatch: decision is rejected and a fresh request is required.
- Audit write failure: the governed action stops.
- Job timeout: evidence and cleanup still run; retries remain bounded.
- Monitoring overload: ingestion batches are back-pressured without dropping approval or incident records.
- Regional service failure: no fallback to another region is permitted.

## 12. HTML Experience

### Schema page

- Compact domain navigation.
- Search by table, field, purpose, or relationship.
- One table list per domain with purpose and key relationships.
- Clicking a table opens a modal containing every field, PostgreSQL type, nullability, default, validation, key, index, ownership, RLS rule, and retention behavior.
- Expandable implementation-ready PostgreSQL DDL.
- Clear labels for immutable, partitioned, derived, and Blob-backed records.
- No nested cards or permanently expanded field catalogues.

### ER diagram page

- Full lifecycle shown as domain bands.
- Only primary and major foreign keys appear on the canvas.
- Relationship lines identify one-to-one, one-to-many, and optional links.
- Clickable tables open complete details in a modal.
- All and domain-focus modes.
- Authentication, project memory, delivery, monitoring, operations, and Blob metadata remain visually distinct.
- Application lead data appears only as an external boundary, not as AIAE tables.

### Blob architecture page

- Regional storage account and four containers.
- Separate upload, retrieval, evidence, and deletion flows.
- Clickable container and object-path details.
- Explicit PostgreSQL-to-Blob metadata relationship.
- Encryption, network, retention, scan, hold, and deletion controls.
- Desktop and mobile layouts without horizontal page overflow.

## 13. Verification

Automated structural tests will verify:

- Every required table appears once.
- Every field used by a relationship exists.
- Primary and foreign keys resolve.
- All project-owned tables carry region and project boundaries directly or through a documented parent.
- The schema contains both authentication methods and no plaintext credential field.
- G01-G19 guardrail records and evidence relationships are present.
- Approval decisions are immutable and version-bound.
- Blob-backed records include checksum, scan, retention, classification, and deletion controls.
- No AIAE table models production leads, customer consent, journeys, or follow-ups.
- Performance-critical indexes and partitions are represented.

Browser tests will verify:

- Search, domain focus, table modals, DDL expansion, and deep links.
- Diagram relationship rendering and clickable entities.
- Blob flow details and container navigation.
- Keyboard navigation, focus trapping, and modal close behavior.
- No clipped text, incoherent overlap, or page-level overflow at desktop and mobile sizes.
- Print mode includes all domains and details.
- No runtime exceptions.

## 14. Final Design Decisions

- Model only the AIAE platform database.
- Keep application customer data outside AIAE.
- Use normalized PostgreSQL with a compact current-state projection.
- Use simple table names and explicit version tables only where history matters.
- Use Microsoft Entra ID SSO for ordinary production access.
- Restrict password authentication to development and approved break-glass administrators.
- Store all passwords as Argon2id hashes and all session tokens as hashes.
- Store files and evidence in regional Blob Storage, with metadata in PostgreSQL.
- Make approvals, guardrail checks, and audit events immutable and version-bound.
- Partition high-volume observations and audits.
- Keep long-running work asynchronous and idempotent.
- Produce separate schema, ER diagram, and Blob architecture pages.
