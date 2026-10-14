# AIAE Database Schema and Alembic Design

Date: 2026-10-14
Status: Proposed for implementation

## 1. Objective

Create the first version of the AIAE backend database model and apply it to the configured PostgreSQL database.

The implementation will:

- represent the approved AIAE entity and data-flow design as SQLAlchemy models;
- follow the existing lead-nurturing repository pattern of one model file per table;
- use the existing `model/database/v1/base.py` `Base` and `GUID` definitions;
- expose all model classes and table-name references from `model/database/v1/__init__.py`;
- use Alembic to create and evolve AIAE-owned tables;
- preserve LangGraph ownership of checkpoint tables; and
- keep file bytes in external Blob Storage while PostgreSQL stores their metadata and references.

Success means that the schema tests pass, Alembic can generate valid PostgreSQL SQL, the initial migration applies successfully, and PostgreSQL contains the expected 23 AIAE-owned tables.

## 2. Ownership Boundary

### AIAE-owned PostgreSQL tables

Alembic will manage these 23 tables:

1. `users`
2. `workspaces`
3. `access_assignments`
4. `systems`
5. `system_versions`
6. `conversations`
7. `messages`
8. `work_items`
9. `approvals`
10. `source_categories`
11. `artifacts`
12. `artifact_objects`
13. `evidence_links`
14. `integrations`
15. `executions`
16. `tool_invocations`
17. `test_runs`
18. `test_results`
19. `releases`
20. `monitoring_observations`
21. `recommendations`
22. `recommendation_evidence`
23. `audit_events`

### LangGraph-owned PostgreSQL tables

Application Alembic migrations will not create or alter these tables:

- `checkpoint_migrations`
- `checkpoints`
- `checkpoint_blobs`
- `checkpoint_writes`

They are created and upgraded by LangGraph through `PostgresSaver.setup()`.

### External storage

Blob Storage is not represented as a PostgreSQL table. The `artifact_objects` table stores the container, object key, provider version, checksum, content type, size, retention date, and storage status required to locate and verify an external object.

## 3. Model Layout

The following files will be created under `aiae_development/backend/model/database/v1/`:

| File | Model class | Table |
|---|---|---|
| `user.py` | `User` | `users` |
| `workspace.py` | `Workspace` | `workspaces` |
| `access_assignment.py` | `AccessAssignment` | `access_assignments` |
| `system.py` | `System` | `systems` |
| `system_version.py` | `SystemVersion` | `system_versions` |
| `conversation.py` | `Conversation` | `conversations` |
| `message.py` | `Message` | `messages` |
| `work_item.py` | `WorkItem` | `work_items` |
| `approval.py` | `Approval` | `approvals` |
| `source_category.py` | `SourceCategory` | `source_categories` |
| `artifact.py` | `Artifact` | `artifacts` |
| `artifact_object.py` | `ArtifactObject` | `artifact_objects` |
| `evidence_link.py` | `EvidenceLink` | `evidence_links` |
| `integration.py` | `Integration` | `integrations` |
| `execution.py` | `Execution` | `executions` |
| `tool_invocation.py` | `ToolInvocation` | `tool_invocations` |
| `test_run.py` | `TestRun` | `test_runs` |
| `test_result.py` | `TestResult` | `test_results` |
| `release.py` | `Release` | `releases` |
| `monitoring_observation.py` | `MonitoringObservation` | `monitoring_observations` |
| `recommendation.py` | `Recommendation` | `recommendations` |
| `recommendation_evidence.py` | `RecommendationEvidence` | `recommendation_evidence` |
| `audit_event.py` | `AuditEvent` | `audit_events` |

Every class will inherit from the existing `Base`. UUID primary keys will use the existing cross-database `GUID` type and `uuid.uuid4` defaults.

`v1/__init__.py` will import `Base`, `GUID`, and all 23 model classes. It will expose:

- `AIAE_TABLE_NAMES`: the 23 Alembic-managed table names;
- `LANGGRAPH_TABLE_NAMES`: the four package-managed checkpoint table names; and
- `EXTERNAL_STORAGE_BOUNDARIES`: a reference containing `blob_storage`.

The registry ensures that importing `model.database.v1` loads all model metadata before Alembic reads `Base.metadata`.

## 4. Data Domains and Relationships

### Access and workspace scope

- `users` stores company identity references and account state.
- `workspaces` stores the regional or environment workspace boundary.
- `access_assignments` grants a user a role at either workspace or system scope.
- A check constraint requires exactly one of `workspace_id` and `system_id` on each access assignment.

### System lifecycle

- A workspace contains many `systems`.
- A system contains immutable `system_versions` with optional parent-version lineage.
- A system can point to one working version and one live version.
- `conversations` belong to an exact system version and contain ordered `messages`.
- `work_items` belong to an exact system version and can have parent-child relationships.
- `approvals` record a decision request for an exact system version, subject, role, approver, evidence artifact, status, comment, and timestamps.

The circular link between `systems` and `system_versions` will use named deferred foreign-key creation so table creation and downgrade remain deterministic.

### Source files and evidence

- `source_categories` defines accepted source types, extensions, extraction method, and whether human review is required.
- `artifacts` records a source or generated item and the version, work item, message, category, owner, revision, classification, scan state, and extraction state associated with it.
- `artifact_objects` records each externally stored object version and its integrity metadata.
- `evidence_links` connects a work item to the exact artifact object and locator used as evidence.

This separates a logical artifact from its stored binary versions and prevents file bytes from being stored in PostgreSQL.

### Execution and integrations

- `integrations` records repository, data, monitoring, or tool connections without storing credentials directly.
- `executions` records agent or workflow runs against an exact system version, including parent execution, input/output artifacts, hashes, correlation ID, and LangGraph checkpoint references.
- `tool_invocations` records each external operation performed during an execution.
- Integration credentials are represented only by `secret_ref`; secret values must not be stored in application tables or migration files.

### Testing and release

- `test_runs` records a test cycle for an exact system version and environment.
- `test_results` records each scenario result and its evidence.
- `releases` connects the deployed package, exact system version, deployment execution, runbook, owner, health state, and release time.

### Monitoring and improvement

- `monitoring_observations` stores technical or business observations from an approved integration and release.
- `recommendations` records a proposed technical or business change.
- `recommendation_evidence` is a composite-key link between recommendations and their supporting observations.
- Recommendations remain proposals; changing a system still follows versioning, testing, and approval.

### Audit

- `audit_events` records who performed an important action, in which workspace or system, against which subject, and under which correlation ID.
- Audit records reference business entities but do not duplicate their full payloads.

## 5. Database Rules

The schema will use PostgreSQL-native types where the ER design requires them:

- `UUID` for identifiers;
- timezone-aware timestamps for recorded times;
- `CITEXT` for case-insensitive email storage;
- `TEXT[]` for allowed source extensions;
- `NUMERIC` for measured monitoring values;
- `BYTEA` and `JSONB` only in LangGraph-managed checkpoint tables, not AIAE application models.

Important database rules include:

- unique company identity per tenant in `users`;
- unique workspace key;
- unique system key within a workspace;
- unique version number within a system;
- unique message sequence within a conversation;
- unique artifact-object location and provider version;
- one recommendation-observation pair in `recommendation_evidence`;
- named foreign keys and constraints for stable migration behavior; and
- indexes for common scope, status, version, correlation, time-window, and parent-child lookups.

Database defaults will be limited to values that remain correct when records are created outside the ORM, such as current timestamps and boolean defaults. Business statuses will remain explicit strings so application workflows control state changes.

## 6. Alembic Design

The backend will receive:

- `alembic.ini`;
- `alembic/env.py`;
- `alembic/script.py.mako`;
- an initial revision under `alembic/versions/`; and
- Alembic plus a synchronous PostgreSQL migration driver in `pyproject.toml`.

`alembic/env.py` will:

1. add the backend directory to the import path;
2. import the complete `model.database.v1` registry;
3. set `target_metadata` to `Base.metadata`;
4. read the database URL from the existing AIAE database configuration;
5. convert the async SQLAlchemy URL to the synchronous migration driver; and
6. support online migration execution and offline SQL generation.

The initial migration will:

1. enable the PostgreSQL `citext` extension if it is not already available;
2. create the 23 application tables in dependency order;
3. add deferred circular foreign keys after both related tables exist;
4. create required indexes and constraints; and
5. provide a complete downgrade in reverse dependency order.

The migration will not import live ORM table objects inside the revision. The revision remains an immutable description of the schema at that point in time.

## 7. Failure Handling

- Alembic will run each supported PostgreSQL migration transactionally.
- A failed upgrade must leave the previous migration revision intact.
- Missing `citext` installation permission will be reported clearly rather than silently changing the email type.
- Database URLs and passwords must not be printed by tests, migration scripts, or verification commands.
- Migration application will stop if the configured database cannot be reached; offline SQL generation and model tests can still be completed independently.
- LangGraph checkpoint setup remains a separate startup or deployment action and is not coupled to the application migration transaction.

## 8. Verification

Automated tests will verify:

- importing `model.database.v1` registers exactly the 23 expected AIAE tables;
- `AIAE_TABLE_NAMES` matches `Base.metadata.tables`;
- LangGraph table names are documented but absent from AIAE metadata;
- Blob Storage is documented but absent from AIAE metadata;
- every declared foreign-key target resolves;
- critical uniqueness and check constraints exist;
- primary and composite keys match the ER design;
- sensitive integration values use references rather than credential columns; and
- Alembic can produce PostgreSQL upgrade SQL for the initial revision.

Database verification after `alembic upgrade head` will confirm:

- the database is at the expected Alembic revision;
- all 23 AIAE tables exist;
- the four checkpoint tables were not created by the AIAE revision; and
- representative constraints, indexes, and PostgreSQL types exist.

## 9. Out of Scope

This change does not include:

- API endpoints or service-layer CRUD operations;
- seed or demonstration data;
- LangGraph checkpoint table creation;
- Blob Storage container provisioning;
- repository, identity, monitoring, or secret-manager connections;
- application workflow behavior; or
- production deployment configuration.

Those capabilities can build on this schema without changing its ownership boundaries.
