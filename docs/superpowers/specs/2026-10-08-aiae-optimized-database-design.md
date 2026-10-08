# AIAE Optimized Database Design

**Date:** 2026-10-08
**Status:** Implemented and verified
**Replaces:** The 57-table catalogue in `03_aiae_database_schema.html` and `04_aiae_database_er_diagram.html`

## Objective

Recreate the AIAE database catalogue and ER diagram as a smaller production-oriented model with no duplicate state, no circular current-version relationships, and explicit ownership of framework-managed LangGraph persistence. The model must still cover authentication, conversation, artifacts, governed delivery, monitoring, audit, resumability, and project context.

## Architecture Boundaries

- Each regional deployment has an isolated PostgreSQL database and Blob account.
- `regions` identifies deployment policy, but project child tables do not repeat `region_id`; region is derived through `projects.region_id`.
- AIAE owns 30 business tables and their migrations.
- LangGraph owns four required checkpoint tables. AIAE never changes their columns or writes them directly.
- `workflow_runs.thread_id` is the bridge between AIAE execution records and LangGraph checkpoints.
- Large user files and generated evidence live in Blob Storage. Database rows hold immutable location, checksum, classification, and lifecycle metadata.

## Final Table Set

### AIAE-owned tables (30)

`regions`, `users`, `user_auth`, `sessions`, `project_members`, `projects`, `project_versions`, `conversations`, `messages`, `workflow_runs`, `artifacts`, `artifact_links`, `holds`, `requirements`, `data_mappings`, `work_items`, `agents`, `policies`, `approvals`, `repositories`, `changes`, `pipeline_runs`, `uat_reviews`, `releases`, `deployments`, `monitor_configs`, `metrics`, `observations`, `issues`, `audits`.

### LangGraph checkpoint tables (required, 4)

`checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`.

The optimized deployment has 34 tables. LangGraph Store, vector memory, persisted notifications, and transactional event tables are intentionally excluded.

## Consolidation Decisions

- `passwords` and `sso_links` become `user_auth`, using type-specific check constraints.
- `project_state` is removed. Current project stage is derived from authoritative records and may be cached outside the normalized schema.
- The custom `checkpoints`, `jobs`, and `job_attempts` model becomes `workflow_runs`; native LangGraph tables retain execution state and pending writes.
- `files` and `file_versions` become version rows in `artifacts`, keyed by `(artifact_key, version_no)`.
- `contexts`, `designs`, and `handovers` become typed artifacts with validated `details` JSONB.
- `file_links` and `context_items` become `artifact_links`.
- `requirements` and `requirement_versions` become version rows in one `requirements` table.
- `mappings` and `mapping_fields` become `data_mappings`; bounded field rules use validated JSONB.
- `plans`, `tasks`, and `task_links` become hierarchical `work_items`.
- `agents` and `agent_versions` become version rows in one `agents` table.
- G01-G19 rules stay in versioned `policies`; outcomes are recorded in append-only `audits`, so no guardrail catalogue/check table is required.
- `approvals` and `decisions` become one append-only `approvals` row containing request and decision fields.
- `builds`, `test_runs`, and `test_results` become hierarchical `pipeline_runs`.
- `uat_runs` and `feedback` become hierarchical `uat_reviews`.
- `monitor_connections`, `monitor_contracts`, `signals`, and `signal_fields` become versioned `monitor_configs`.
- `findings`, `incidents`, and `improvements` become hierarchical `issues` with type-specific validated details.
- Notifications and persistent UI events are removed. REST handles commands and Redis-backed Server-Sent Events stream transient progress to the browser.

## Normalization Rules

- Store a fact once. Child tables use `project_id`; they do not repeat `region_id`.
- Do not store `active_version_id`, `current_version_id`, counts, or other rebuildable state in authoritative tables.
- Versioned rows use a stable logical key, `version_no`, `status`, and predecessor reference where needed.
- JSONB is permitted only for bounded type-specific configuration, contracts, or provider payloads validated by application schemas.
- Foreign keys, ownership, lifecycle state, timestamps, query predicates, metrics, and audit fields remain typed columns.
- Immutable evidence is append-only; correction creates a new version or compensating event.

## LangGraph Runtime Requirements

- Use `PostgresSaver` or `AsyncPostgresSaver` and call `setup()` during controlled migration/bootstrap.
- Every persisted invocation supplies `thread_id`; `checkpoint_ns` supports subgraphs and `checkpoint_id` supports resume or replay.
- Native tables preserve parent checkpoint history, channel blobs, task paths, and pending writes.
- `workflow_runs` stores AIAE-visible status, graph/version, current node, interrupt/approval state, retry summary, and artifact references.
- Checkpoint state contains artifact IDs and small raw state, never uploaded binaries or large generated packages.
- Use strict MessagePack deserialization, least-privilege database credentials, encryption at rest, retention cleanup, and regional backup policy.
- Cross-thread project memory uses AIAE-owned messages, artifacts, requirements, and audit records; LangGraph Store and all vector dependencies are excluded.

## Performance

- Index every foreign key used for project filtering.
- Cursor-index messages by `(conversation_id, created_at DESC, id DESC)`.
- Index pending approvals, runnable workflow records, and active memberships with partial indexes.
- Partition `observations` by month and index `(project_id, metric_id, observed_at DESC)` plus BRIN on `observed_at`.
- Partition `audits` by month and index `(project_id, occurred_at DESC)` plus BRIN on `occurred_at`.
- Keep LangGraph's native primary keys and indexes unchanged.

## Diagram And Interaction

- `03_aiae_database_schema.html` remains the canonical searchable field catalogue and generated DDL view.
- `04_aiae_database_er_diagram.html` renders compact domain bands and clickable tables, matching the existing simple diagram style.
- Framework tables appear in separate LangGraph bands and are marked native/managed.
- Each table modal lists every field, description, validation rule, key, reference, indexes, retention, and ownership.
- The page must work offline, at mobile and desktop widths, without overlapping nodes or horizontal page overflow.

## Verification

- Structural tests assert exactly 30 AIAE tables and 4 required checkpoint tables.
- Every foreign-key target and ER endpoint resolves.
- Removed table names do not remain in the canonical models or generated DDL.
- No project child table except `projects` repeats `region_id`.
- LangGraph native table columns match the upstream PostgresSaver contract represented in the page.
- Browser tests cover filtering, focus mode, table modals, deep links, mobile layout, and runtime errors.
