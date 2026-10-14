# AIAE Database Schema Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build, migrate, and verify the 23-table AIAE PostgreSQL application schema represented by the approved ER diagram.

**Architecture:** Each table is one SQLAlchemy model module inheriting the existing `Base`; `model.database.v1` is the single model registry used by Alembic. AIAE Alembic owns only application tables, LangGraph owns its four checkpoint tables, and external object bytes remain in Blob Storage with references in `artifact_objects`.

**Tech Stack:** Python 3.14.7, SQLAlchemy 2.x, PostgreSQL, Alembic 1.x, psycopg 3, asyncpg, `unittest`, uv, Ruff

**Spec:** `docs/superpowers/specs/2026-10-14-aiae-database-schema-design.md`

## Global Constraints

- Use the existing `aiae_development/backend/model/database/v1/base.py` `Base`, `GUID`, and `_utcnow` definitions.
- Create one model file per AIAE table and use the exact 23 AIAE table names from the approved design.
- Use the exact SQL types, string lengths, and foreign-key targets in `docs/aiae/data-flows/generate_aiae_technical_docx.py` under `erd_document_entities`; do not copy the superseded 12-table schema from `docs/aiae/AIAE_Minimal_Database_Schema.md`.
- Do not create or alter `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, or `checkpoint_writes` in application models or Alembic.
- Do not create a PostgreSQL table for Blob Storage; persist only object metadata in `artifact_objects`.
- Do not introduce JSON or JSONB fields into AIAE-owned models.
- Store integration credentials only as secret-manager references in `secret_ref`.
- Use named constraints and indexes so migration behavior is deterministic.
- Never print or commit the configured database password.
- Preserve unrelated workspace changes, including the existing modified `lead_nurturing` repository.

## Review Focus

- Access scope with both or neither of `workspace_id` and `system_id` must be rejected by `ck_access_assignments_exactly_one_scope` in Task 1.
- System/version circular references must resolve in metadata and generate valid upgrade SQL in Tasks 2 and 7.
- Duplicate identity, version, message sequence, work-item revision, source key, and blob object version must be blocked by named unique constraints in Tasks 1-3.
- The central registry must include exactly 23 AIAE tables while excluding all LangGraph and external-storage names in Task 6.
- An asyncpg URL containing a real password must be converted to psycopg without masking or logging the password in Task 7.

---

## File Map

### Existing files to modify

- `aiae_development/backend/model/database/v1/__init__.py`: central model registry and ownership-name constants.
- `aiae_development/backend/pyproject.toml`: Alembic and synchronous PostgreSQL migration dependencies.
- `aiae_development/backend/uv.lock`: resolved dependency lock.

### Model files to create

- `model/database/v1/user.py`
- `model/database/v1/workspace.py`
- `model/database/v1/access_assignment.py`
- `model/database/v1/system.py`
- `model/database/v1/system_version.py`
- `model/database/v1/conversation.py`
- `model/database/v1/message.py`
- `model/database/v1/work_item.py`
- `model/database/v1/approval.py`
- `model/database/v1/source_category.py`
- `model/database/v1/artifact.py`
- `model/database/v1/artifact_object.py`
- `model/database/v1/evidence_link.py`
- `model/database/v1/integration.py`
- `model/database/v1/execution.py`
- `model/database/v1/tool_invocation.py`
- `model/database/v1/test_run.py`
- `model/database/v1/test_result.py`
- `model/database/v1/release.py`
- `model/database/v1/monitoring_observation.py`
- `model/database/v1/recommendation.py`
- `model/database/v1/recommendation_evidence.py`
- `model/database/v1/audit_event.py`

### Migration files to create

- `aiae_development/backend/alembic.ini`
- `aiae_development/backend/alembic/README`
- `aiae_development/backend/alembic/env.py`
- `aiae_development/backend/alembic/script.py.mako`
- `aiae_development/backend/alembic/versions/20261014_01_create_aiae_application_schema.py`

### Test files to create

- `aiae_development/backend/tests/test_database_models.py`
- `aiae_development/backend/tests/test_alembic_schema.py`

---

### Task 1: Identity, Workspace, and Access Models

**Files:**
- Create: `aiae_development/backend/model/database/v1/user.py`
- Create: `aiae_development/backend/model/database/v1/workspace.py`
- Create: `aiae_development/backend/model/database/v1/access_assignment.py`
- Create: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: `Base`, `GUID`, and `_utcnow` from `model.database.v1.base`.
- Produces: `User`, `Workspace`, and `AccessAssignment` SQLAlchemy models.

- [ ] **Step 1: Write failing identity and access metadata tests**

Add `DatabaseModelTests` cases that import the three modules and assert:

- exact table names and exact column-name sets;
- `users` has `uq_users_tenant_object` over `tenant_id, object_id` and `uq_users_tenant_email` over `tenant_id, email`;
- `workspaces.workspace_key` is unique;
- `access_assignments` contains named foreign keys to users, workspaces, and systems; and
- `ck_access_assignments_exactly_one_scope` implements `(workspace_id IS NOT NULL) <> (system_id IS NOT NULL)`.

Column contracts:

```text
users: id, tenant_id, object_id, email, status, last_login_at
workspaces: id, workspace_key, region_code, environment, status
access_assignments: id, user_id, workspace_id, system_id, role_key,
                    is_primary, status, assigned_by_id, assigned_at
```

- [ ] **Step 2: Run the focused tests and verify they fail because model modules do not exist**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Expected: FAIL with missing model-module imports.

- [ ] **Step 3: Implement `User`, `Workspace`, and `AccessAssignment`**

Use `Column` declarations matching the lead-nurturing repository. Use PostgreSQL `CITEXT` for `email`, timezone-aware `DateTime`, UUID defaults, explicit nullability, named foreign keys, the two identity unique constraints, and the exact-one-scope check. Do not add profile, token, password, settings, or JSON columns.

- [ ] **Step 4: Run the focused model tests**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Expected: all Task 1 tests PASS.

- [ ] **Step 5: Run Ruff on the new files**

Run: `.venv/bin/ruff check model/database/v1/user.py model/database/v1/workspace.py model/database/v1/access_assignment.py tests/test_database_models.py`

Expected: no violations.

- [ ] **Step 6: Commit Task 1**

```bash
git add aiae_development/backend/model/database/v1/{user,workspace,access_assignment}.py aiae_development/backend/tests/test_database_models.py
git commit -m "feat: add AIAE identity and access models"
```

### Task 2: System Lifecycle and Human Decision Models

**Files:**
- Create: `aiae_development/backend/model/database/v1/system.py`
- Create: `aiae_development/backend/model/database/v1/system_version.py`
- Create: `aiae_development/backend/model/database/v1/conversation.py`
- Create: `aiae_development/backend/model/database/v1/message.py`
- Create: `aiae_development/backend/model/database/v1/work_item.py`
- Create: `aiae_development/backend/model/database/v1/approval.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: Task 1 table names as string foreign-key targets.
- Produces: `System`, `SystemVersion`, `Conversation`, `Message`, `WorkItem`, and `Approval`.

- [ ] **Step 1: Add failing lifecycle metadata tests**

Assert exact columns and these rules:

```text
systems: id, workspace_id, created_by_id, system_key, market_code, status,
         current_stage, lifecycle_template_key, working_version_id, live_version_id
system_versions: id, system_id, version_no, based_on_id, status, created_by_id, created_at
conversations: id, system_id, system_version_id, created_by_id, stage_key, view_key,
               status, resolution_summary, resolved_at
messages: id, conversation_id, sender_id, sender_type, sequence_no, body,
          message_kind, created_at
work_items: id, system_version_id, parent_id, item_revision, item_type, item_key,
            title, description, acceptance_criteria, status
approvals: id, approval_group_id, system_id, system_version_id, gate_key,
           subject_type, subject_id, required_role_key, approver_id,
           evidence_artifact_id, requested_by_id, status, comment,
           requested_at, decided_at
```

Verify named unique constraints for workspace/system key, system/version number, conversation/message sequence, and version/type/key/revision. Verify self-references for `system_versions.based_on_id` and `work_items.parent_id`. Verify `systems.working_version_id` and `systems.live_version_id` use named `use_alter=True` foreign keys so the metadata cycle can be sorted.

- [ ] **Step 2: Run lifecycle tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_database_models.DatabaseModelTests -v`

Expected: FAIL for missing lifecycle model modules.

- [ ] **Step 3: Implement the six lifecycle models**

Use nullable references only where the ER diagram marks optional values: version lineage, working/live version pointers, optional view/resolution fields, non-user message sender, approval approver/evidence/comment/decision time, and work-item parent. Keep approval subjects polymorphic through `subject_type` plus `subject_id`; do not invent a foreign key for `subject_id`.

- [ ] **Step 4: Run model tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Run: `.venv/bin/ruff check model/database/v1 tests/test_database_models.py`

Expected: both commands pass.

- [ ] **Step 5: Commit Task 2**

```bash
git add aiae_development/backend/model/database/v1 aiae_development/backend/tests/test_database_models.py
git commit -m "feat: add AIAE lifecycle models"
```

### Task 3: Source, Artifact, Blob Reference, and Evidence Models

**Files:**
- Create: `aiae_development/backend/model/database/v1/source_category.py`
- Create: `aiae_development/backend/model/database/v1/artifact.py`
- Create: `aiae_development/backend/model/database/v1/artifact_object.py`
- Create: `aiae_development/backend/model/database/v1/evidence_link.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: lifecycle table names from Task 2.
- Produces: `SourceCategory`, `Artifact`, `ArtifactObject`, and `EvidenceLink`.

- [ ] **Step 1: Add failing artifact-domain tests**

Assert exact columns:

```text
source_categories: id, category_key, label, description, allowed_extensions,
                   extraction_strategy, requires_human_review, active, created_at
artifacts: id, system_id, introduced_in_version_id, work_item_id, origin_message_id,
           source_category_id, created_by_id, kind, ingestion_method,
           original_filename, media_type, file_extension, scan_status,
           extraction_status, artifact_revision, classification, uploaded_at
artifact_objects: id, artifact_id, container_name, object_key, blob_version_id,
                  checksum_sha256, content_type, size_bytes, storage_status,
                  promoted_from_id, retention_until, created_at
evidence_links: id, system_id, work_item_id, artifact_id, artifact_object_id,
                locator_type, locator_value, evidence_role, excerpt_hash, created_at
```

Verify `allowed_extensions` is PostgreSQL `TEXT[]`, category keys are unique, artifact objects have a named unique constraint over `container_name, object_key, blob_version_id`, and `artifact_objects.promoted_from_id` is a self-reference. Assert no table named `blob_storage` exists in metadata.

- [ ] **Step 2: Run tests and verify missing-model failure**

Run: `.venv/bin/python -m unittest tests.test_database_models.DatabaseModelTests -v`

Expected: FAIL for missing artifact-domain modules.

- [ ] **Step 3: Implement the four artifact-domain models**

Use `ARRAY(Text)` only for source extensions. Keep binary content out of all columns. Store immutable object identity and integrity values in `ArtifactObject`; `Artifact` remains the logical item and revision record.

- [ ] **Step 4: Run model tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Run: `.venv/bin/ruff check model/database/v1 tests/test_database_models.py`

Expected: both commands pass.

- [ ] **Step 5: Commit Task 3**

```bash
git add aiae_development/backend/model/database/v1 aiae_development/backend/tests/test_database_models.py
git commit -m "feat: add AIAE artifact and evidence models"
```

### Task 4: Integration, Execution, Testing, and Release Models

**Files:**
- Create: `aiae_development/backend/model/database/v1/integration.py`
- Create: `aiae_development/backend/model/database/v1/execution.py`
- Create: `aiae_development/backend/model/database/v1/tool_invocation.py`
- Create: `aiae_development/backend/model/database/v1/test_run.py`
- Create: `aiae_development/backend/model/database/v1/test_result.py`
- Create: `aiae_development/backend/model/database/v1/release.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: user, system-version, work-item, and artifact foreign-key targets from Tasks 1-3.
- Produces: `Integration`, `Execution`, `ToolInvocation`, `TestRun`, `TestResult`, and `Release`.

- [ ] **Step 1: Add failing delivery-domain tests**

Assert exact columns:

```text
integrations: id, system_id, integration_type, provider_key, endpoint_ref,
              scope_text, config_artifact_id, secret_ref, monitor_type,
              source_kind, source_name, read_only, freshness_limit_minutes,
              last_checked_at, check_status, status
executions: id, parent_execution_id, system_id, system_version_id, run_type,
            agent_key, step_key, status, input_artifact_id, output_artifact_id,
            result_summary, input_hash, output_hash, thread_id, checkpoint_id,
            correlation_id, started_at, completed_at
tool_invocations: id, execution_id, integration_id, tool_key, operation,
                  request_hash, response_hash, status, started_at, completed_at
test_runs: id, system_version_id, execution_id, run_kind, environment_key,
           dataset_artifact_id, evidence_artifact_id, status, started_at, completed_at
test_results: id, test_run_id, scenario_work_item_id, status, expected_summary,
              actual_summary, evidence_artifact_id, executed_at
releases: id, system_id, system_version_id, deployment_execution_id, package_ref,
          package_digest, status, health_status, runbook_artifact_id,
          operations_owner_id, released_at
```

Verify `executions.parent_execution_id` self-references `executions.id`; all checkpoint linkage is by scalar `thread_id` and `checkpoint_id` without foreign keys to LangGraph tables; and `integrations` contains `secret_ref` but no credential, password, token, or secret-value column.

- [ ] **Step 2: Run tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_database_models.DatabaseModelTests -v`

Expected: FAIL for missing delivery-domain modules.

- [ ] **Step 3: Implement the six delivery-domain models**

Add named indexes for execution correlation/thread lookup, version/status test lookup, and release system/version lookup. Do not add relationships or foreign keys to package-owned checkpoint tables.

- [ ] **Step 4: Run model tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Run: `.venv/bin/ruff check model/database/v1 tests/test_database_models.py`

Expected: both commands pass.

- [ ] **Step 5: Commit Task 4**

```bash
git add aiae_development/backend/model/database/v1 aiae_development/backend/tests/test_database_models.py
git commit -m "feat: add AIAE execution and release models"
```

### Task 5: Monitoring, Recommendations, and Audit Models

**Files:**
- Create: `aiae_development/backend/model/database/v1/monitoring_observation.py`
- Create: `aiae_development/backend/model/database/v1/recommendation.py`
- Create: `aiae_development/backend/model/database/v1/recommendation_evidence.py`
- Create: `aiae_development/backend/model/database/v1/audit_event.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: system, release, integration, workspace, and user targets from earlier tasks.
- Produces: `MonitoringObservation`, `Recommendation`, `RecommendationEvidence`, and `AuditEvent`.

- [ ] **Step 1: Add failing operations-domain tests**

Assert exact columns:

```text
monitoring_observations: id, system_id, integration_id, release_id,
                         observation_type, metric_key, numeric_value, text_value,
                         source_record_ref, window_start, window_end, observed_at,
                         freshness_status, evidence_hash
recommendations: id, system_id, release_id, recommendation_type, title,
                 proposed_change, expected_result, status, created_at
recommendation_evidence: recommendation_id, observation_id, evidence_role, linked_at
audit_events: id, workspace_id, system_id, user_id, event_type, subject_type,
              subject_id, correlation_id, occurred_at
```

Verify `recommendation_evidence` has the composite primary key `recommendation_id, observation_id`. Verify monitoring indexes support system/release/time queries and audit indexes support workspace/system/time and correlation lookup.

- [ ] **Step 2: Run tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_database_models.DatabaseModelTests -v`

Expected: FAIL for missing operations-domain modules.

- [ ] **Step 3: Implement the four operations-domain models**

Use `Numeric` for numeric observations and separate `text_value` for text observations. Keep recommendations as proposals linked to evidence; do not add automatic-application state or workflow behavior to the database layer.

- [ ] **Step 4: Run model tests and Ruff**

Run: `.venv/bin/python -m unittest tests.test_database_models -v`

Run: `.venv/bin/ruff check model/database/v1 tests/test_database_models.py`

Expected: both commands pass.

- [ ] **Step 5: Commit Task 5**

```bash
git add aiae_development/backend/model/database/v1 aiae_development/backend/tests/test_database_models.py
git commit -m "feat: add AIAE monitoring and audit models"
```

### Task 6: Complete the Central Model Registry

**Files:**
- Modify: `aiae_development/backend/model/database/v1/__init__.py`
- Modify: `aiae_development/backend/tests/test_database_models.py`

**Interfaces:**
- Consumes: all 23 model classes from Tasks 1-5.
- Produces: `Base`, `GUID`, 23 exported model classes, `AIAE_TABLE_NAMES`, `LANGGRAPH_TABLE_NAMES`, and `EXTERNAL_STORAGE_BOUNDARIES`.

- [ ] **Step 1: Add failing registry and complete-graph tests**

Tests must import only `model.database.v1` and assert:

```python
set(AIAE_TABLE_NAMES) == set(Base.metadata.tables) == EXPECTED_23_TABLES
set(LANGGRAPH_TABLE_NAMES).isdisjoint(Base.metadata.tables)
set(EXTERNAL_STORAGE_BOUNDARIES).isdisjoint(Base.metadata.tables)
```

Also iterate every foreign key in all 23 tables and access `foreign_key.column` to prove every application target resolves. Call `Base.metadata.sorted_tables` while filtering the intentionally deferred system/version pair and assert no other dependency cycle exists.

- [ ] **Step 2: Run registry tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_database_models.DatabaseRegistryTests -v`

Expected: FAIL because the registry is still empty.

- [ ] **Step 3: Implement the registry**

Import every model in dependency-oriented sections, define the three ownership constants as immutable tuples, and include all public names in `__all__`. Use exactly these non-AIAE references:

```python
LANGGRAPH_TABLE_NAMES = (
    "checkpoint_migrations",
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
)
EXTERNAL_STORAGE_BOUNDARIES = ("blob_storage",)
```

- [ ] **Step 4: Run all backend unit tests and Ruff**

Run: `.venv/bin/python -m unittest discover -s tests -v`

Run: `.venv/bin/ruff check .`

Expected: all tests pass and Ruff reports no violations.

- [ ] **Step 5: Commit Task 6**

```bash
git add aiae_development/backend/model/database/v1/__init__.py aiae_development/backend/tests/test_database_models.py
git commit -m "feat: register AIAE database models"
```

### Task 7: Add Alembic and the Initial Migration

**Files:**
- Modify: `aiae_development/backend/pyproject.toml`
- Modify: `aiae_development/backend/uv.lock`
- Create: `aiae_development/backend/alembic.ini`
- Create: `aiae_development/backend/alembic/README`
- Create: `aiae_development/backend/alembic/env.py`
- Create: `aiae_development/backend/alembic/script.py.mako`
- Create: `aiae_development/backend/alembic/versions/20261014_01_create_aiae_application_schema.py`
- Create: `aiae_development/backend/tests/test_alembic_schema.py`

**Interfaces:**
- Consumes: `db_config.get_database_url()`, `Base.metadata`, and the complete registry from Task 6.
- Produces: `to_sync_database_url(url: sqlalchemy.engine.URL) -> str`, an Alembic environment, and one reversible initial schema revision.

- [ ] **Step 1: Add Alembic dependencies**

Add `alembic>=1.14,<2` and `psycopg[binary]>=3.2,<4` to runtime dependencies, then run `uv lock` followed by `uv sync --dev`. Do not remove or reorder unrelated dependencies manually.

- [ ] **Step 2: Write failing migration tests**

Create `AlembicSchemaTests` covering:

- `to_sync_database_url()` changes only `postgresql+asyncpg` to `postgresql+psycopg`, preserves all URL components including a password containing reserved characters, and returns an unmasked string without logging it;
- offline `upgrade head --sql` succeeds and emits exactly the 23 expected `CREATE TABLE` statements;
- offline SQL contains no LangGraph table or Blob Storage table creation;
- offline SQL creates `citext`, PostgreSQL UUIDs, `TEXT[]`, all named unique/check constraints, and the two deferred system-version foreign keys; and
- offline downgrade SQL drops all 23 application tables in a valid reverse order while intentionally retaining the shared `citext` extension.

- [ ] **Step 3: Run migration tests and verify failure**

Run: `.venv/bin/python -m unittest tests.test_alembic_schema -v`

Expected: FAIL because Alembic configuration and revision do not exist.

- [ ] **Step 4: Implement Alembic configuration**

Follow the lead-nurturing repository structure. `env.py` must import the central registry, set `target_metadata = Base.metadata`, call `to_sync_database_url(db_config.get_database_url())`, and support online and offline modes. Use SQLAlchemy URL mutation rather than string replacement, then call `render_as_string(hide_password=False)` only when assigning the Alembic option.

- [ ] **Step 5: Implement the initial migration**

Write explicit `op.create_table`, `op.create_index`, `op.create_foreign_key`, and reverse-order downgrade operations. Use `postgresql.UUID(as_uuid=True)`, `postgresql.CITEXT()`, and `postgresql.ARRAY(sa.Text())` in the revision. Create the `systems` working/live-version constraints only after `system_versions` exists. Do not import current ORM tables into the immutable revision.

- [ ] **Step 6: Run migration tests, all unit tests, and Ruff**

Run: `.venv/bin/python -m unittest discover -s tests -v`

Run: `.venv/bin/ruff check .`

Run: `.venv/bin/alembic -c alembic.ini upgrade head --sql > /tmp/aiae-schema.sql`

Expected: tests and Ruff pass; offline migration SQL is generated without credentials or errors.

- [ ] **Step 7: Check model-to-migration parity**

Run Alembic autogenerate comparison against a temporary PostgreSQL schema if available. If no temporary database is available, compare the tested model and migration table/column manifests directly. Expected: no missing or additional AIAE tables, columns, constraints, or indexes.

- [ ] **Step 8: Commit Task 7**

```bash
git add aiae_development/backend/{pyproject.toml,uv.lock,alembic.ini,alembic,tests/test_alembic_schema.py}
git commit -m "feat: add initial AIAE database migration"
```

### Task 8: Apply and Verify the Configured PostgreSQL Schema

**Files:**
- Modify only if verification exposes a defect: files introduced in Tasks 1-7.

**Interfaces:**
- Consumes: configured `.env`, Alembic revision, and PostgreSQL connection.
- Produces: configured database at Alembic head with 23 verified AIAE tables.

- [ ] **Step 1: Run a read-only database preflight**

Use the existing `DatabaseConfig` and a short timeout to verify reachability, current database name, current Alembic revision if present, and whether any of the 23 target table names already exist. Do not print the URL or password.

Expected: database is reachable and there is no incompatible pre-existing AIAE schema. If a conflicting unmanaged table exists, stop without modifying the database and report the exact table conflict.

- [ ] **Step 2: Apply the migration**

Run: `.venv/bin/alembic -c alembic.ini upgrade head`

Expected: command exits successfully and records the initial revision in `alembic_version`.

- [ ] **Step 3: Verify the live schema read-only**

Inspect PostgreSQL metadata and assert:

- Alembic reports `head`;
- every name in `AIAE_TABLE_NAMES` exists;
- no AIAE revision unexpectedly created a name in `LANGGRAPH_TABLE_NAMES`;
- `blob_storage` does not exist as a table;
- `users.email` is `citext`;
- `source_categories.allowed_extensions` is `text[]`;
- all declared application foreign keys resolve; and
- the critical named unique, check, and lookup indexes exist.

- [ ] **Step 4: Run final regression checks**

Run: `.venv/bin/python -m unittest discover -s tests -v`

Run: `.venv/bin/ruff check .`

Run: `.venv/bin/alembic -c alembic.ini current`

Expected: tests and Ruff pass; Alembic reports the initial revision as `(head)`.

- [ ] **Step 5: Commit any verification-driven correction**

Only if Step 3 exposed and Step 4 verified a code defect, stage only the model, migration, or test files corrected for that defect and commit them with `git commit -m "fix: correct AIAE schema migration"`.

If no correction was needed, do not create an empty commit.

---

## Completion Evidence

The implementation is complete only when the final report includes:

- the 23 registered AIAE table names;
- confirmation that checkpoint tables remain LangGraph-managed;
- unit-test and Ruff results;
- offline migration generation result;
- live Alembic revision and table verification result; and
- any database-apply blocker without exposing credentials.
