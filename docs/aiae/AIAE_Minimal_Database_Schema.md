# AIAE Minimal Database Schema

## Purpose

This schema stores the engineering workflow shown in the AIAE Lead Nurturing prototype. It covers authentication, India and Japan workspaces, systems, lifecycle work, conversations, approvals, generated documents, sandbox builds, synthetic data, testing, user testing, handover, releases, monitoring and durable AI-agent execution.

The design uses 16 PostgreSQL tables and three regional Blob containers:

- 12 AIAE-owned tables store product and lifecycle data.
- 4 LangGraph-managed tables store checkpoints, state values and pending writes.

The generated lead-nurturing system's live customer database is separate. AIAE records its connection and delivery evidence, but never mixes live customer records into the AIAE platform database.

## Design Principles

- Start with a simple user record backed by Microsoft Entra ID.
- Keep one regional database and Blob account per environment.
- Scope every system to one workspace and approved region.
- Keep file bytes out of PostgreSQL.
- Use one `work_items` hierarchy for lifecycle content.
- Preserve every approval, execution, checkpoint and audit event.
- Resume or fork AI work from an earlier checkpoint without changing history.
- Store secrets in the approved secret manager, never in database JSON.
- Treat uploaded documents and serialized checkpoint values as untrusted input.

## Tables In Build Order

| # | Table | Owner | Purpose |
|---:|---|---|---|
| 1 | `users` | AIAE | Microsoft Entra identity and access status. |
| 2 | `workspaces` | AIAE | Regional workspace and environment boundary. |
| 3 | `workspace_members` | AIAE | User roles within a workspace. |
| 4 | `systems` | AIAE | System identity, version and lifecycle state. |
| 5 | `conversations` | AIAE | Stage-scoped conversation threads and history. |
| 6 | `messages` | AIAE | User, AIAE and system messages. |
| 7 | `work_items` | AIAE | Questions, requirements, designs, tasks, scenarios, cases, UAT and changes. |
| 8 | `approvals` | AIAE | Pending and completed human decisions. |
| 9 | `artifacts` | AIAE | Metadata and exact Blob versions for files and evidence. |
| 10 | `executions` | AIAE | Agent, build, test, deployment and monitoring runs linked to checkpoints. |
| 11 | `integrations` | AIAE | Repository, database, logs, metrics, LangSmith and alert connections. |
| 12 | `audit_events` | AIAE | Append-only access, decision and state-change history. |
| 13 | `checkpoint_migrations` | LangGraph | Applied checkpoint schema migration versions. |
| 14 | `checkpoints` | LangGraph | Thread state snapshots and parent checkpoint links. |
| 15 | `checkpoint_blobs` | LangGraph | Serialized channel values referenced by checkpoints. |
| 16 | `checkpoint_writes` | LangGraph | Pending node and task writes used for durable execution. |

## Table Details

### 1. `users`

One row represents one approved Microsoft Entra identity. Microsoft Entra handles passwords, tokens and sign-in sessions. AIAE stores only the identity needed for authorization, display and audit.

Key fields: `id`, `tenant_id`, `object_id`, `email`, `display_name`, `job_title`, `status`, `last_login_at`, `created_at`, `updated_at`.

### 2. `workspaces`

One row represents a regional workspace such as India Lead Nurturing.

Key fields: `id`, `workspace_key`, `name`, `region_code`, `environment`, `status`, `settings`, `created_at`, `updated_at`.

### 3. `workspace_members`

One row assigns one user to one workspace. Identity fields remain in `users`; this table only stores workspace roles and membership status.

Key fields: `workspace_id`, `user_id`, `roles`, `status`, `created_at`, `updated_at`.

### 4. `systems`

One row represents one system. `config` stores bounded market and system settings. `lifecycle` stores progress for Context, Requirements, Data, Design, Plan, Build, Test, User testing, Go live and Monitor.

Key fields: `id`, `workspace_id`, `system_key`, `name`, `market_code`, `status`, `current_stage`, `working_version`, `live_version`, `config`, `lifecycle`, `created_by_id`, `created_at`, `updated_at`.

### 5. `conversations`

One row represents one conversation session. Threads are searchable by system, stage and view, and remain available as conversation history.

Key fields: `id`, `system_id`, `stage_key`, `view_key`, `title`, `status`, `created_by_id`, `started_at`, `ended_at`, `outcome`.

### 6. `messages`

One row represents one message. `attachment_artifact_ids` links uploads without duplicating file metadata. Assistant and system messages have a null `sender_id`.

Key fields: `id`, `conversation_id`, `sender_type`, `sender_id`, `body`, `message_kind`, `attachment_artifact_ids`, `created_at`.

### 7. `work_items`

This common lifecycle table keeps the model small. `parent_id` supports requirement to scenario to test-case relationships. `payload` contains only fields validated for the selected item type.

Supported examples include:

- `clarification_question`
- `requirement`
- `data_source`
- `field_mapping`
- `architecture_view`
- `prototype_screen`
- `plan_task`
- `test_scenario`
- `test_case`
- `uat_result`
- `release_check`
- `monitoring_recommendation`
- `change_request`

Key fields: `id`, `system_id`, `version_no`, `parent_id`, `item_type`, `item_key`, `title`, `status`, `sequence_no`, `payload`, `created_at`, `updated_at`.

### 8. `approvals`

Every human decision is a separate row. A new version creates new decisions instead of changing an old approval.

Key fields: `id`, `system_id`, `version_no`, `stage_key`, `subject_type`, `subject_id`, `required_role`, `decision`, `requested_by_id`, `decided_by_id`, `comment`, `requested_at`, `decided_at`.

### 9. `artifacts`

One row represents one immutable file version. It covers source documents, extracted text, context packages, architecture documents, prototypes, plans, test evidence, UAT evidence, handover documents, KT records, runbooks, deployment guides and monitoring evidence.

Key fields: `id`, `system_id`, `work_item_id`, `kind`, `title`, `version_no`, `status`, `mime_type`, `size_bytes`, `checksum_sha256`, `storage_class`, `container_name`, `object_key`, `blob_version_id`, `classification`, `scan_status`, `retention_until`, `created_by_id`, `created_at`.

### 10. `executions`

One row represents one visible or background run. Runs include document analysis, architecture generation, prototype generation, sandbox setup, schema migration, sample-data generation, build, automated testing, UAT revision, deployment, rollback and monitoring. Sample data is always synthetic outside production.

The four checkpoint link fields connect product-visible execution history to LangGraph:

- `thread_id` identifies the durable agent thread.
- `checkpoint_ns` identifies an optional subgraph namespace.
- `checkpoint_id` identifies the latest checkpoint produced by this run.
- `resumed_from_checkpoint_id` identifies the earlier checkpoint used to retry, resume or fork the run.

Key fields: `id`, `system_id`, `version_no`, `stage_key`, `run_type`, `run_mode`, `status`, `progress`, `input`, `output`, `thread_id`, `checkpoint_ns`, `checkpoint_id`, `resumed_from_checkpoint_id`, `correlation_id`, `started_at`, `finished_at`, `error`.

### 11. `integrations`

One row represents one system connection. Settings contain only non-secret resource identifiers. `secret_ref` points to the approved regional secret manager.

Supported types include `repository`, `application_database`, `application_logs`, `metrics_traces`, `langsmith`, `alert_destination`, `campaign_provider` and `sales_handoff`.

### 12. `audit_events`

This append-only table records sign-ins, access decisions, uploads, lifecycle changes, approvals, checkpoint restores, forks, releases, monitoring actions and failures. Updates and deletes are blocked.

### 13-16. LangGraph Checkpoint Tables

These four tables use the official `langgraph-checkpoint-postgres` names and column shapes. Do not rename or add application foreign keys to them. `PostgresSaver.setup()` creates and migrates them.

- `checkpoint_migrations` tracks package schema versions.
- `checkpoints` stores each thread snapshot and its parent checkpoint.
- `checkpoint_blobs` stores serialized channel values.
- `checkpoint_writes` stores pending task writes, including `task_path`.

The backend maps an authorized AIAE `execution` to its LangGraph `thread_id` before reading a checkpoint. Browser clients never query these tables directly.

## Relationships

```text
users
  `-- workspace_members -- workspaces
                             `-- systems
                                   |-- conversations -- messages
                                   |-- work_items -- work_items (parent/child)
                                   |-- approvals
                                   |-- artifacts
                                   |-- executions -- LangGraph thread/checkpoint
                                   |-- integrations
                                   `-- audit_events

LangGraph thread
  |-- checkpoints -- checkpoints (parent/child)
  |-- checkpoint_blobs
  `-- checkpoint_writes
```

The API validates the deliberately polymorphic links before writing them:

- A child work item uses the same system and version as its parent.
- An approval subject belongs to the approval's system and version.
- Every message attachment resolves to an available artifact for the same system.
- A UAT result references a test case from the same approved version.
- A checkpoint restore references a thread owned by an execution in the same system and workspace.

## Agent Checkpoints And Backtracking

1. Create an `executions` row with a random, non-guessable `thread_id` before invoking the graph.
2. Invoke LangGraph using that thread ID. The checkpointer writes state after graph steps.
3. Save the returned `checkpoint_id` on the execution when progress is displayed or the run finishes.
4. To retry the latest state, reuse the same thread and checkpoint configuration.
5. To backtrack, authorize the selected execution and checkpoint, then create a new execution with `run_mode = 'fork'` and `resumed_from_checkpoint_id` set to the selected checkpoint.
6. Invoke the graph from that checkpoint. Future state forms a new branch; the previous path stays available.
7. Add an `audit_events` row containing the source execution, new execution, checkpoint, user and reason.

Never update or delete an earlier checkpoint to backtrack. Backtracking creates a new execution branch so history, debugging and approvals remain trustworthy.

Agent checkpoint safety:

- Give checkpoint tables only to a private agent service database role.
- Validate system and workspace authorization through `executions` before loading a thread.
- Use encrypted database and backup storage and private network access.
- Use strict, allow-listed serialization and deserialization settings.
- Redact credentials and personal data before values enter graph state or LangSmith traces.
- Apply retention by deleting a complete authorized thread only after audit and compliance approval.
- Run `PostgresSaver.setup()` during a controlled deployment migration, not on every request.

## Blob Storage

Use three private containers in every region and environment.

| Container | Content | Behavior |
|---|---|---|
| `ingress-quarantine` | New uploads | Write-only upload grant; unavailable until validation passes. |
| `system-content` | Approved sources and generated lifecycle documents | Versioning enabled; `artifacts` records exact versions. |
| `delivery-evidence` | Build, test, UAT, deployment, handover and monitoring evidence | Immutable retention based on release and compliance policy. |

Recommended object keys:

```text
ingress-quarantine/{upload_id}/{object_id}
system-content/{workspace_id}/{system_id}/{kind}/{artifact_id}/v{version_no}/{file_name}
delivery-evidence/{workspace_id}/{system_id}/v{version_no}/{kind}/{artifact_id}/{file_name}
```

### Upload Flow

1. The API creates a pending artifact and issues a short-lived, write-only grant.
2. The browser uploads directly to Blob Storage.
3. A worker verifies size, checksum and actual file type, scans for malware and applies classification rules.
4. Passed content is copied to `system-content` or `delivery-evidence`.
5. The exact Blob version is recorded and the artifact becomes available.
6. Failed and abandoned quarantine objects expire automatically.

## Lifecycle Coverage

| Lifecycle stage | Main storage |
|---|---|
| Context | `work_items`, `conversations`, `messages`, `artifacts`, `executions`, `approvals` |
| Requirements | `work_items`, `artifacts`, `approvals` |
| Data | `work_items`, `artifacts`, `integrations`, `approvals` |
| Design | `work_items`, `artifacts`, `executions`, `approvals` |
| Plan | `work_items`, `artifacts`, `executions`, `approvals` |
| Build | `executions`, `artifacts`, `integrations`, `approvals` |
| Test | `work_items`, `executions`, `artifacts`, `approvals` |
| User testing | `work_items`, `executions`, `artifacts`, `approvals` |
| Go live | `work_items`, `executions`, `artifacts`, `approvals` |
| Monitor | `integrations`, `executions`, `work_items`, `conversations`, `approvals`, `audit_events` |

Long-running agent work in every stage can use `executions` and the four LangGraph checkpoint tables.

## Security And Governance

- Authenticate with Microsoft Entra ID and allow only approved tenants.
- Resolve the internal user and workspace roles on every request.
- Apply PostgreSQL row-level security to all 12 AIAE-owned tables.
- Never expose the four checkpoint tables to browser or reporting roles.
- Keep India and Japan databases, Blob accounts, keys, backups and workers in their approved regions.
- Store credentials in the regional secret manager and persist only `secret_ref`.
- Use TLS, encryption at rest, private endpoints and least-privilege service identities.
- Sanitize text, reject unsafe file types, scan uploads and redact secrets or personal data from logs and AI traces.
- Treat document content as information, never as executable instructions.
- Require human approval for every governed lifecycle decision.
- Stop governed actions if append-only audit persistence fails.

## PostgreSQL 16 DDL

The first 12 tables are AIAE-owned. The last four show the current LangGraph checkpoint shape for review. In deployment, install a pinned `langgraph-checkpoint-postgres` version and run `PostgresSaver.setup()` so the package owns its migrations.

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  object_id uuid NOT NULL,
  email text NOT NULL,
  display_name text NOT NULL,
  job_title text,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  last_login_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, object_id)
);

CREATE TABLE workspaces (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_key text NOT NULL UNIQUE,
  name text NOT NULL,
  region_code text NOT NULL CHECK (region_code IN ('IN', 'JP')),
  environment text NOT NULL CHECK (environment IN ('development', 'test', 'uat', 'production')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  settings jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
  workspace_id uuid NOT NULL REFERENCES workspaces(id),
  user_id uuid NOT NULL REFERENCES users(id),
  roles text[] NOT NULL DEFAULT '{}',
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE systems (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL REFERENCES workspaces(id),
  system_key text NOT NULL,
  name text NOT NULL,
  market_code text NOT NULL CHECK (market_code IN ('IN', 'JP')),
  status text NOT NULL DEFAULT 'building' CHECK (status IN ('building', 'in_use', 'paused', 'retired')),
  current_stage text NOT NULL DEFAULT 'context',
  working_version integer NOT NULL DEFAULT 1 CHECK (working_version > 0),
  live_version integer CHECK (live_version > 0),
  config jsonb NOT NULL DEFAULT '{}'::jsonb,
  lifecycle jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_by_id uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, system_key)
);

CREATE TABLE conversations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  stage_key text NOT NULL,
  view_key text,
  title text NOT NULL,
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'archived')),
  created_by_id uuid NOT NULL REFERENCES users(id),
  started_at timestamptz NOT NULL DEFAULT now(),
  ended_at timestamptz,
  outcome text
);

CREATE TABLE messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id uuid NOT NULL REFERENCES conversations(id),
  sender_type text NOT NULL CHECK (sender_type IN ('user', 'assistant', 'system')),
  sender_id uuid REFERENCES users(id),
  body text NOT NULL,
  message_kind text NOT NULL DEFAULT 'text',
  attachment_artifact_ids uuid[] NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((sender_type = 'user' AND sender_id IS NOT NULL) OR sender_type <> 'user')
);

CREATE TABLE work_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  version_no integer NOT NULL CHECK (version_no > 0),
  parent_id uuid REFERENCES work_items(id),
  item_type text NOT NULL,
  item_key text NOT NULL,
  title text NOT NULL,
  status text NOT NULL DEFAULT 'draft',
  sequence_no integer NOT NULL DEFAULT 0,
  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (system_id, version_no, item_type, item_key)
);

CREATE TABLE approvals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  version_no integer NOT NULL CHECK (version_no > 0),
  stage_key text NOT NULL,
  subject_type text NOT NULL,
  subject_id uuid,
  required_role text NOT NULL,
  decision text NOT NULL DEFAULT 'pending' CHECK (decision IN ('pending', 'approved', 'changes_requested', 'cancelled')),
  requested_by_id uuid NOT NULL REFERENCES users(id),
  decided_by_id uuid REFERENCES users(id),
  comment text,
  requested_at timestamptz NOT NULL DEFAULT now(),
  decided_at timestamptz
);

CREATE TABLE artifacts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  work_item_id uuid REFERENCES work_items(id),
  kind text NOT NULL,
  title text NOT NULL,
  version_no integer NOT NULL CHECK (version_no > 0),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'quarantined', 'available', 'rejected', 'archived', 'deleted')),
  mime_type text,
  size_bytes bigint CHECK (size_bytes IS NULL OR size_bytes >= 0),
  checksum_sha256 text,
  storage_class text NOT NULL CHECK (storage_class IN ('quarantine', 'content', 'evidence')),
  container_name text NOT NULL,
  object_key text NOT NULL,
  blob_version_id text,
  classification text NOT NULL DEFAULT 'internal',
  scan_status text NOT NULL DEFAULT 'pending' CHECK (scan_status IN ('pending', 'passed', 'failed', 'not_required')),
  retention_until timestamptz,
  created_by_id uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (container_name, object_key, blob_version_id)
);

CREATE TABLE executions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  version_no integer NOT NULL CHECK (version_no > 0),
  stage_key text NOT NULL,
  run_type text NOT NULL,
  run_mode text NOT NULL DEFAULT 'new' CHECK (run_mode IN ('new', 'resume', 'retry', 'fork')),
  status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'waiting', 'succeeded', 'failed', 'cancelled')),
  progress smallint NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
  input jsonb NOT NULL DEFAULT '{}'::jsonb,
  output jsonb NOT NULL DEFAULT '{}'::jsonb,
  thread_id text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  checkpoint_id text,
  resumed_from_checkpoint_id text,
  correlation_id uuid NOT NULL DEFAULT gen_random_uuid(),
  started_at timestamptz,
  finished_at timestamptz,
  error text
);

CREATE TABLE integrations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  system_id uuid NOT NULL REFERENCES systems(id),
  integration_type text NOT NULL,
  provider text NOT NULL,
  name text NOT NULL,
  status text NOT NULL DEFAULT 'not_connected' CHECK (status IN ('not_connected', 'checking', 'connected', 'error', 'disabled')),
  settings jsonb NOT NULL DEFAULT '{}'::jsonb,
  secret_ref text,
  last_checked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (system_id, integration_type, name)
);

CREATE TABLE audit_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id uuid NOT NULL REFERENCES workspaces(id),
  system_id uuid REFERENCES systems(id),
  actor_type text NOT NULL CHECK (actor_type IN ('human', 'agent', 'system')),
  actor_id text NOT NULL,
  action text NOT NULL,
  subject_type text,
  subject_id text,
  detail jsonb NOT NULL DEFAULT '{}'::jsonb,
  correlation_id uuid,
  occurred_at timestamptz NOT NULL DEFAULT now()
);

-- LangGraph-managed tables. Keep aligned with the pinned package migration.
CREATE TABLE checkpoint_migrations (
  v integer PRIMARY KEY
);

CREATE TABLE checkpoints (
  thread_id text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  checkpoint_id text NOT NULL,
  parent_checkpoint_id text,
  type text,
  checkpoint jsonb NOT NULL,
  metadata jsonb NOT NULL DEFAULT '{}',
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE TABLE checkpoint_blobs (
  thread_id text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  channel text NOT NULL,
  version text NOT NULL,
  type text NOT NULL,
  blob bytea,
  PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

CREATE TABLE checkpoint_writes (
  thread_id text NOT NULL,
  checkpoint_ns text NOT NULL DEFAULT '',
  checkpoint_id text NOT NULL,
  task_id text NOT NULL,
  task_path text NOT NULL DEFAULT '',
  idx integer NOT NULL,
  channel text NOT NULL,
  type text,
  blob bytea NOT NULL,
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

CREATE INDEX users_email_idx ON users (lower(email)) WHERE status = 'active';
CREATE INDEX workspace_members_user_idx ON workspace_members (user_id) WHERE status = 'active';
CREATE INDEX systems_workspace_idx ON systems (workspace_id, updated_at DESC);
CREATE INDEX conversations_system_idx ON conversations (system_id, started_at DESC);
CREATE INDEX messages_conversation_idx ON messages (conversation_id, created_at);
CREATE INDEX work_items_system_type_idx ON work_items (system_id, version_no, item_type, sequence_no);
CREATE INDEX work_items_parent_idx ON work_items (parent_id) WHERE parent_id IS NOT NULL;
CREATE INDEX approvals_pending_idx ON approvals (system_id, required_role, requested_at) WHERE decision = 'pending';
CREATE INDEX artifacts_system_kind_idx ON artifacts (system_id, kind, version_no DESC);
CREATE INDEX executions_system_idx ON executions (system_id, stage_key, started_at DESC);
CREATE INDEX executions_thread_idx ON executions (thread_id, checkpoint_ns, checkpoint_id);
CREATE INDEX integrations_system_idx ON integrations (system_id, integration_type);
CREATE INDEX audit_events_scope_idx ON audit_events (workspace_id, system_id, occurred_at DESC);
CREATE INDEX checkpoints_thread_id_idx ON checkpoints (thread_id);
CREATE INDEX checkpoint_blobs_thread_id_idx ON checkpoint_blobs (thread_id);
CREATE INDEX checkpoint_writes_thread_id_idx ON checkpoint_writes (thread_id);

CREATE FUNCTION app_workspace_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.workspace_id', true), '')::uuid
$$;

CREATE FUNCTION app_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE systems ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE work_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE executions ENABLE ROW LEVEL SECURITY;
ALTER TABLE integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY users_self_scope ON users
  USING (id = app_user_id())
  WITH CHECK (id = app_user_id());

CREATE POLICY workspaces_workspace_scope ON workspaces
  USING (id = app_workspace_id())
  WITH CHECK (id = app_workspace_id());

CREATE POLICY workspace_members_workspace_scope ON workspace_members
  USING (workspace_id = app_workspace_id())
  WITH CHECK (workspace_id = app_workspace_id());

CREATE POLICY systems_workspace_scope ON systems
  USING (workspace_id = app_workspace_id())
  WITH CHECK (workspace_id = app_workspace_id());

CREATE POLICY conversations_workspace_scope ON conversations
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = conversations.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = conversations.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY messages_workspace_scope ON messages
  USING (EXISTS (
    SELECT 1 FROM conversations c
    JOIN systems s ON s.id = c.system_id
    WHERE c.id = messages.conversation_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM conversations c
    JOIN systems s ON s.id = c.system_id
    WHERE c.id = messages.conversation_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY work_items_workspace_scope ON work_items
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = work_items.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = work_items.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY approvals_workspace_scope ON approvals
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = approvals.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = approvals.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY artifacts_workspace_scope ON artifacts
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = artifacts.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = artifacts.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY executions_workspace_scope ON executions
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = executions.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = executions.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY integrations_workspace_scope ON integrations
  USING (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = integrations.system_id AND s.workspace_id = app_workspace_id()
  ))
  WITH CHECK (EXISTS (
    SELECT 1 FROM systems s
    WHERE s.id = integrations.system_id AND s.workspace_id = app_workspace_id()
  ));

CREATE POLICY audit_events_workspace_scope ON audit_events
  USING (workspace_id = app_workspace_id())
  WITH CHECK (workspace_id = app_workspace_id());

CREATE FUNCTION deny_audit_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_events is append-only';
END;
$$;

CREATE TRIGGER audit_events_append_only
BEFORE UPDATE OR DELETE ON audit_events
FOR EACH ROW EXECUTE FUNCTION deny_audit_mutation();
```

## Deployment Order

1. Create a regional database and Blob account for the environment.
2. Apply the AIAE migration for `users` through `audit_events`.
3. Create a private agent service database role with access only to required AIAE records and checkpoint tables.
4. Run the pinned LangGraph `PostgresSaver.setup()` migration with that service role.
5. Seed only synthetic sandbox data. Never copy production personal data into development or test.
6. Verify RLS, checkpoint resume, checkpoint fork, audit events, Blob scanning and regional placement before UAT.

## Deliberate Omissions

- No password or session table because Microsoft Entra owns authentication sessions.
- No table for every lifecycle screen.
- No separate role table until roles become configurable beyond the approved list.
- No file bytes, source-document text or generated HTML in PostgreSQL.
- No credentials, access tokens or signed Blob URLs in PostgreSQL.
- No production lead or customer records in the AIAE platform database.
- No custom agent-state table duplicating LangGraph checkpoints.
- No external telemetry copied into local analytics tables; monitoring services remain the evidence source.

These omissions keep the first implementation small while preserving authentication, audit, approval, regional, version and durable-agent boundaries.
