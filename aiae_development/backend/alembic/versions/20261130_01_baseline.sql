-- PostgreSQL schema for the AIAE Alembic baseline.

-- Name: citext; Type: EXTENSION
CREATE EXTENSION IF NOT EXISTS citext WITH SCHEMA public;

-- Name: access_assignments; Type: TABLE
CREATE TABLE public.access_assignments (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    workspace_id uuid,
    system_id uuid,
    role_key character varying(40) NOT NULL,
    is_primary boolean NOT NULL,
    status character varying(20) NOT NULL,
    assigned_by_id uuid NOT NULL,
    assigned_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_access_assignments_exactly_one_scope CHECK (((workspace_id IS NOT NULL) <> (system_id IS NOT NULL)))
);

-- Name: agent_run_events; Type: TABLE
CREATE TABLE public.agent_run_events (
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    sequence integer NOT NULL,
    event_type character varying(64) NOT NULL,
    payload json NOT NULL,
    correlation_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_agent_run_events_sequence CHECK ((sequence >= 1))
);

-- Name: agent_runs; Type: TABLE
CREATE TABLE public.agent_runs (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    conversation_id uuid,
    created_by_id uuid NOT NULL,
    action character varying(48) NOT NULL,
    request_payload json NOT NULL,
    request_hash character(64) NOT NULL,
    idempotency_key character(64),
    status character varying(24) NOT NULL,
    current_stage character varying(48),
    current_step character varying(64),
    current_message text,
    event_sequence integer NOT NULL,
    attempt_count integer NOT NULL,
    lease_owner character varying(128),
    lease_expires_at timestamp with time zone,
    correlation_id uuid NOT NULL,
    error_code character varying(80),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    cancel_requested_at timestamp with time zone,
    CONSTRAINT ck_agent_runs_attempt_count CHECK ((attempt_count >= 0)),
    CONSTRAINT ck_agent_runs_event_sequence CHECK ((event_sequence >= 0)),
    CONSTRAINT ck_agent_runs_idempotency_key CHECK (((idempotency_key IS NULL) OR (length(idempotency_key) = 64))),
    CONSTRAINT ck_agent_runs_request_hash CHECK ((length(request_hash) = 64)),
    CONSTRAINT ck_agent_runs_status CHECK (((status)::text = ANY ((ARRAY['queued'::character varying, 'running'::character varying, 'waiting_human'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_agent_runs_time CHECK (((completed_at IS NULL) OR (started_at IS NULL) OR (completed_at >= started_at)))
);

-- Name: approval_inputs; Type: TABLE
CREATE TABLE public.approval_inputs (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    approval_id uuid NOT NULL,
    artifact_id uuid NOT NULL,
    artifact_object_id uuid,
    input_role character varying(40) NOT NULL,
    input_hash character(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_approval_inputs_input_hash CHECK ((length(input_hash) = 64))
);

-- Name: approvals; Type: TABLE
CREATE TABLE public.approvals (
    id uuid NOT NULL,
    approval_group_id uuid NOT NULL,
    system_id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    gate_key character varying(40) NOT NULL,
    subject_type character varying(40) NOT NULL,
    subject_id uuid NOT NULL,
    required_role_key character varying(40) NOT NULL,
    approver_id uuid,
    evidence_artifact_id uuid,
    requested_by_id uuid NOT NULL,
    status character varying(24) NOT NULL,
    comment text,
    requested_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone,
    authority_assignment_id uuid,
    subject_hash character(64),
    input_fingerprint character(64),
    scope_text text,
    valid_from timestamp with time zone,
    valid_until timestamp with time zone,
    invalidated_at timestamp with time zone,
    superseded_by_id uuid,
    CONSTRAINT ck_approvals_decision_time CHECK (((decided_at IS NULL) OR (decided_at >= requested_at))),
    CONSTRAINT ck_approvals_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'changes_requested'::character varying, 'rejected'::character varying, 'invalidated'::character varying])::text[]))),
    CONSTRAINT ck_approvals_validity CHECK (((valid_until IS NULL) OR (valid_from IS NULL) OR (valid_until > valid_from)))
);

-- Name: artifact_objects; Type: TABLE
CREATE TABLE public.artifact_objects (
    id uuid NOT NULL,
    artifact_id uuid NOT NULL,
    container_name character varying(63) NOT NULL,
    object_key text NOT NULL,
    blob_version_id character varying(128) NOT NULL,
    checksum_sha256 character(64) NOT NULL,
    content_type character varying(120) NOT NULL,
    size_bytes bigint NOT NULL,
    storage_status character varying(24) NOT NULL,
    promoted_from_id uuid,
    retention_until timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    legal_hold boolean NOT NULL,
    deletion_approval_id uuid,
    deleted_at timestamp with time zone,
    CONSTRAINT ck_artifact_objects_governed_deletion CHECK ((((storage_status)::text <> 'deleted'::text) OR ((deleted_at IS NOT NULL) AND (deletion_approval_id IS NOT NULL) AND (legal_hold = false)))),
    CONSTRAINT ck_artifact_objects_size CHECK ((size_bytes >= 0))
);

-- Name: artifacts; Type: TABLE
CREATE TABLE public.artifacts (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    introduced_in_version_id uuid NOT NULL,
    origin_message_id uuid,
    source_category_id uuid,
    created_by_id uuid NOT NULL,
    kind character varying(40) NOT NULL,
    ingestion_method character varying(24) NOT NULL,
    original_filename text,
    media_type character varying(120),
    file_extension character varying(12),
    scan_status character varying(24) NOT NULL,
    extraction_status character varying(24) NOT NULL,
    artifact_revision integer NOT NULL,
    classification character varying(24) NOT NULL,
    uploaded_at timestamp with time zone NOT NULL
);

-- Name: audit_events; Type: TABLE
CREATE TABLE public.audit_events (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    system_id uuid,
    user_id uuid,
    event_type character varying(60) NOT NULL,
    subject_type character varying(40) NOT NULL,
    subject_id uuid NOT NULL,
    correlation_id uuid NOT NULL,
    occurred_at timestamp with time zone NOT NULL
);

-- Name: code_check_results; Type: TABLE
CREATE TABLE public.code_check_results (
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    sequence integer NOT NULL,
    check_profile character varying(80) NOT NULL,
    command_text text NOT NULL,
    exit_code integer,
    status character varying(24) NOT NULL,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    details json NOT NULL,
    CONSTRAINT ck_code_check_results_sequence CHECK ((sequence >= 1)),
    CONSTRAINT ck_code_check_results_status CHECK (((status)::text = ANY ((ARRAY['running'::character varying, 'passed'::character varying, 'failed'::character varying, 'timeout'::character varying, 'not_run'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_code_check_results_time CHECK (((completed_at IS NULL) OR (completed_at >= started_at)))
);

-- Name: code_file_changes; Type: TABLE
CREATE TABLE public.code_file_changes (
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    path text NOT NULL,
    change_no integer NOT NULL,
    expected_hash character(64) NOT NULL,
    before_hash character(64) NOT NULL,
    after_hash character(64) NOT NULL,
    status character varying(24) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_code_file_changes_change_no CHECK ((change_no >= 1)),
    CONSTRAINT ck_code_file_changes_hashes CHECK (((length(expected_hash) = 64) AND (length(before_hash) = 64) AND (length(after_hash) = 64))),
    CONSTRAINT ck_code_file_changes_path CHECK ((length(path) > 0))
);

-- Name: code_run_events; Type: TABLE
CREATE TABLE public.code_run_events (
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    sequence integer NOT NULL,
    event_type character varying(48) NOT NULL,
    payload json NOT NULL,
    actor_id uuid,
    correlation_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_code_run_events_sequence CHECK ((sequence >= 1))
);

-- Name: code_runs; Type: TABLE
CREATE TABLE public.code_runs (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    context_package_id uuid NOT NULL,
    created_by_id uuid NOT NULL,
    repo_path text NOT NULL,
    base_sha character varying(40) NOT NULL,
    worktree_path text,
    state character varying(32) NOT NULL,
    intent text NOT NULL,
    plan json NOT NULL,
    plan_hash character varying(64) NOT NULL,
    allowed_paths json NOT NULL,
    check_commands json NOT NULL,
    event_sequence integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    operation character varying(40) NOT NULL,
    context_fingerprint character(64),
    state_version integer NOT NULL,
    worktree_id uuid,
    worktree_created_at timestamp with time zone,
    cleanup_state character varying(24),
    cleaned_at timestamp with time zone,
    CONSTRAINT ck_code_runs_base_sha CHECK ((length((base_sha)::text) = ANY (ARRAY[40, 64]))),
    CONSTRAINT ck_code_runs_cleaned_at CHECK ((((cleanup_state)::text <> 'cleaned'::text) OR (cleaned_at IS NOT NULL))),
    CONSTRAINT ck_code_runs_cleanup_state CHECK (((cleanup_state)::text = ANY ((ARRAY['retained'::character varying, 'cleanup_pending'::character varying, 'cleaned'::character varying, 'cleanup_failed'::character varying])::text[]))),
    CONSTRAINT ck_code_runs_context_fingerprint CHECK (((context_fingerprint IS NULL) OR (length(context_fingerprint) = 64))),
    CONSTRAINT ck_code_runs_event_sequence CHECK ((event_sequence >= 0)),
    CONSTRAINT ck_code_runs_plan_hash CHECK ((length((plan_hash)::text) = 64)),
    CONSTRAINT ck_code_runs_state CHECK (((state)::text = ANY ((ARRAY['created'::character varying, 'context_ready'::character varying, 'planning'::character varying, 'awaiting_plan_approval'::character varying, 'workspace_ready'::character varying, 'coding'::character varying, 'edits_ready'::character varying, 'integrating'::character varying, 'local_build'::character varying, 'repair_ready'::character varying, 'repairing'::character varying, 'review_ready'::character varying, 'reviewing'::character varying, 'awaiting_review_approval'::character varying, 'awaiting_pr_ci'::character varying, 'ready_for_pr_ci'::character varying, 'ready_for_sit'::character varying, 'blocked'::character varying, 'paused'::character varying, 'stuck'::character varying, 'failed'::character varying, 'cancelled'::character varying, 'completed'::character varying, 'needs_context'::character varying])::text[]))),
    CONSTRAINT ck_code_runs_state_version CHECK ((state_version >= 0)),
    CONSTRAINT ck_code_runs_worktree_complete CHECK ((((worktree_path IS NULL) AND (worktree_id IS NULL) AND (worktree_created_at IS NULL) AND (cleanup_state IS NULL) AND (cleaned_at IS NULL)) OR ((worktree_path IS NOT NULL) AND (worktree_id IS NOT NULL) AND (worktree_created_at IS NOT NULL) AND (cleanup_state IS NOT NULL))))
);

-- Name: conversations; Type: TABLE
CREATE TABLE public.conversations (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    created_by_id uuid NOT NULL,
    stage_key character varying(40) NOT NULL,
    view_key character varying(40),
    status character varying(20) NOT NULL,
    resolution_summary text,
    resolved_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);

-- Name: data_retention_policies; Type: TABLE
CREATE TABLE public.data_retention_policies (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    record_type character varying(80) NOT NULL,
    version integer NOT NULL,
    retention_days integer NOT NULL,
    disposition character varying(24) NOT NULL,
    legal_basis text NOT NULL,
    approved_by_id uuid NOT NULL,
    status character varying(20) NOT NULL,
    effective_from timestamp with time zone NOT NULL,
    effective_until timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_data_retention_policies_days CHECK ((retention_days >= 0)),
    CONSTRAINT ck_data_retention_policies_disposition CHECK (((disposition)::text = ANY ((ARRAY['review'::character varying, 'archive'::character varying, 'delete'::character varying, 'retain'::character varying])::text[]))),
    CONSTRAINT ck_data_retention_policies_effective_time CHECK (((effective_until IS NULL) OR (effective_until > effective_from))),
    CONSTRAINT ck_data_retention_policies_status CHECK (((status)::text = ANY ((ARRAY['draft'::character varying, 'approved'::character varying, 'superseded'::character varying, 'retired'::character varying])::text[]))),
    CONSTRAINT ck_data_retention_policies_version CHECK ((version >= 1))
);

-- Name: evidence_links; Type: TABLE
CREATE TABLE public.evidence_links (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    artifact_id uuid NOT NULL,
    artifact_object_id uuid NOT NULL,
    locator_type character varying(24) NOT NULL,
    locator_value text NOT NULL,
    evidence_role character varying(24) NOT NULL,
    excerpt_hash character(64) NOT NULL,
    created_at timestamp with time zone NOT NULL
);

-- Name: execution_operations; Type: TABLE
CREATE TABLE public.execution_operations (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    execution_id uuid NOT NULL,
    operation_key character varying(160) NOT NULL,
    operation_type character varying(100) NOT NULL,
    request_hash character(64) NOT NULL,
    response_hash character(64),
    external_reference text,
    status character varying(24) NOT NULL,
    reconciliation_state character varying(24) NOT NULL,
    attempt_count integer NOT NULL,
    last_verified_at timestamp with time zone,
    evidence_artifact_id uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_execution_operations_attempt_count CHECK ((attempt_count >= 0)),
    CONSTRAINT ck_execution_operations_hashes CHECK (((length(request_hash) = 64) AND ((response_hash IS NULL) OR (length(response_hash) = 64)))),
    CONSTRAINT ck_execution_operations_reconciliation CHECK (((reconciliation_state)::text = ANY ((ARRAY['pending'::character varying, 'verified'::character varying, 'conflict'::character varying, 'not_required'::character varying])::text[]))),
    CONSTRAINT ck_execution_operations_status CHECK (((status)::text = ANY ((ARRAY['reserved'::character varying, 'running'::character varying, 'uncertain'::character varying, 'succeeded'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_execution_operations_time CHECK ((updated_at >= created_at))
);

-- Name: executions; Type: TABLE
CREATE TABLE public.executions (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    run_type character varying(40) NOT NULL,
    agent_key character varying(80),
    step_key character varying(100),
    status character varying(24) NOT NULL,
    output_artifact_id uuid,
    result_summary text,
    input_hash character(64),
    output_hash character(64),
    thread_id character varying(128),
    checkpoint_id character varying(128),
    correlation_id uuid NOT NULL,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    provider_key character varying(60),
    model_name character varying(120),
    prompt_version character varying(80),
    input_token_count integer,
    output_token_count integer,
    latency_ms integer,
    error_code character varying(80),
    source_selection_text text,
    state_version integer NOT NULL,
    retry_count integer NOT NULL,
    CONSTRAINT ck_executions_input_tokens CHECK (((input_token_count IS NULL) OR (input_token_count >= 0))),
    CONSTRAINT ck_executions_latency CHECK (((latency_ms IS NULL) OR (latency_ms >= 0))),
    CONSTRAINT ck_executions_output_tokens CHECK (((output_token_count IS NULL) OR (output_token_count >= 0))),
    CONSTRAINT ck_executions_retry_count CHECK ((retry_count >= 0)),
    CONSTRAINT ck_executions_state_version CHECK ((state_version >= 0)),
    CONSTRAINT ck_executions_status CHECK (((status)::text = ANY ((ARRAY['queued'::character varying, 'running'::character varying, 'waiting_human'::character varying, 'waiting_access'::character varying, 'blocked'::character varying, 'paused'::character varying, 'succeeded'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_executions_time CHECK (((completed_at IS NULL) OR (completed_at >= started_at)))
);

-- Name: github_auth_flows; Type: TABLE
CREATE TABLE public.github_auth_flows (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    system_id uuid NOT NULL,
    user_id uuid NOT NULL,
    app_id bigint NOT NULL,
    state_hash character varying(64) NOT NULL,
    cookie_hash character varying(64) NOT NULL,
    stage character varying(20) NOT NULL,
    installation_id bigint,
    verified_metadata json,
    created_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_github_auth_flows_expiry CHECK ((expires_at > created_at)),
    CONSTRAINT ck_github_auth_flows_stage CHECK (((stage)::text = ANY ((ARRAY['install'::character varying, 'authorize'::character varying, 'verified'::character varying, 'complete'::character varying])::text[])))
);

-- Name: github_connections; Type: TABLE
CREATE TABLE public.github_connections (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    system_id uuid NOT NULL,
    connected_by_id uuid NOT NULL,
    app_id bigint,
    installation_id bigint,
    github_user_id bigint NOT NULL,
    account_login character varying(100) NOT NULL,
    authorized_repository_ids json NOT NULL,
    repository_id bigint,
    repository_full_name character varying(255),
    base_branch character varying(100),
    base_sha character varying(64),
    status character varying(24) NOT NULL,
    access_revision integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    auth_type character varying(12) DEFAULT 'app'::character varying NOT NULL,
    token_ciphertext character varying(4096),
    CONSTRAINT ck_github_connections_auth_type CHECK (((auth_type)::text = ANY ((ARRAY['app'::character varying, 'pat'::character varying])::text[]))),
    CONSTRAINT ck_github_connections_revision CHECK ((access_revision > 0)),
    CONSTRAINT ck_github_connections_status CHECK (((status)::text = ANY ((ARRAY['connected'::character varying, 'verification_required'::character varying, 'disconnected'::character varying])::text[])))
);

-- Name: github_deliveries; Type: TABLE
CREATE TABLE public.github_deliveries (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    artifact_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    repository_id bigint NOT NULL,
    source_sha256 character varying(64) NOT NULL,
    receipt json NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

-- Name: github_webhook_deliveries; Type: TABLE
CREATE TABLE public.github_webhook_deliveries (
    id uuid NOT NULL,
    delivery_id uuid NOT NULL,
    app_id bigint NOT NULL,
    event_type character varying(50) NOT NULL,
    payload_sha256 character varying(64) NOT NULL,
    installation_id bigint,
    repository_id bigint,
    summary json NOT NULL,
    received_at timestamp with time zone NOT NULL
);

-- Name: managed_resources; Type: TABLE
CREATE TABLE public.managed_resources (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    system_id uuid NOT NULL,
    execution_id uuid,
    retention_policy_id uuid NOT NULL,
    resource_type character varying(40) NOT NULL,
    resource_ref text NOT NULL,
    isolation_scope character varying(16) NOT NULL,
    lifecycle_state character varying(24) NOT NULL,
    legal_hold boolean NOT NULL,
    retention_until timestamp with time zone,
    review_due_at timestamp with time zone NOT NULL,
    deletion_approval_id uuid,
    evidence_artifact_id uuid,
    last_verified_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_managed_resources_deletion CHECK ((((lifecycle_state)::text <> 'deleted'::text) OR ((deletion_approval_id IS NOT NULL) AND (evidence_artifact_id IS NOT NULL) AND (last_verified_at IS NOT NULL) AND (legal_hold = false)))),
    CONSTRAINT ck_managed_resources_isolation CHECK (((isolation_scope)::text = ANY ((ARRAY['shared'::character varying, 'dedicated'::character varying])::text[]))),
    CONSTRAINT ck_managed_resources_state CHECK (((lifecycle_state)::text = ANY ((ARRAY['requested'::character varying, 'active'::character varying, 'paused'::character varying, 'retained'::character varying, 'deletion_pending'::character varying, 'deleted'::character varying])::text[]))),
    CONSTRAINT ck_managed_resources_time CHECK ((updated_at >= created_at))
);

-- Name: messages; Type: TABLE
CREATE TABLE public.messages (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    sender_id uuid,
    sender_type character varying(20) NOT NULL,
    sequence_no integer NOT NULL,
    body text NOT NULL,
    message_kind character varying(24) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    reply_to_message_id uuid,
    generated_by_execution_id uuid,
    question_batch_id uuid,
    question_topic character varying(100),
    question_reason text,
    question_answer_mode character varying(24),
    question_source_references_text text,
    suggested_answers_text text,
    is_required boolean
);

-- Name: source_categories; Type: TABLE
CREATE TABLE public.source_categories (
    id uuid NOT NULL,
    category_key character varying(50) NOT NULL,
    label character varying(80) NOT NULL,
    description text NOT NULL,
    allowed_extensions text[] NOT NULL,
    requires_human_review boolean NOT NULL,
    active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);

-- Name: system_versions; Type: TABLE
CREATE TABLE public.system_versions (
    id uuid NOT NULL,
    system_id uuid NOT NULL,
    version_no integer NOT NULL,
    based_on_id uuid,
    status character varying(24) NOT NULL,
    created_by_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL
);

-- Name: systems; Type: TABLE
CREATE TABLE public.systems (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    created_by_id uuid NOT NULL,
    system_key character varying(80) NOT NULL,
    market_code character varying(16) NOT NULL,
    status character varying(20) NOT NULL,
    current_stage character varying(40) NOT NULL,
    lifecycle_template_key character varying(60) NOT NULL,
    working_version_id uuid
);

-- Name: users; Type: TABLE
CREATE TABLE public.users (
    id uuid NOT NULL,
    tenant_id character varying(64) NOT NULL,
    object_id character varying(64) NOT NULL,
    email public.citext NOT NULL,
    status character varying(20) NOT NULL,
    last_login_at timestamp with time zone,
    password_hash character varying(512),
    username public.citext,
    password_version integer DEFAULT 0 NOT NULL
);

-- Name: work_item_dependencies; Type: TABLE
CREATE TABLE public.work_item_dependencies (
    system_version_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    depends_on_work_item_id uuid NOT NULL,
    dependency_type character varying(24) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_work_item_dependencies_not_self CHECK ((work_item_id <> depends_on_work_item_id)),
    CONSTRAINT ck_work_item_dependencies_type CHECK (((dependency_type)::text = ANY ((ARRAY['blocks'::character varying, 'requires'::character varying, 'validates'::character varying, 'supersedes'::character varying])::text[])))
);

-- Name: work_items; Type: TABLE
CREATE TABLE public.work_items (
    id uuid NOT NULL,
    system_version_id uuid NOT NULL,
    item_revision integer NOT NULL,
    item_type character varying(40) NOT NULL,
    item_key character varying(100) NOT NULL,
    title character varying(240) NOT NULL,
    description text NOT NULL,
    acceptance_criteria text NOT NULL,
    status character varying(24) NOT NULL
);

-- Name: workspaces; Type: TABLE
CREATE TABLE public.workspaces (
    id uuid NOT NULL,
    workspace_key character varying(80) NOT NULL,
    region_code character varying(16) NOT NULL,
    environment character varying(20) NOT NULL,
    status character varying(20) NOT NULL
);

-- Name: aiae_current_workspace_id(); Type: FUNCTION
CREATE FUNCTION public.aiae_current_workspace_id() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT id FROM workspaces WHERE workspace_key = NULLIF(current_setting('aiae.workspace_key', true), '') AND status = 'active' $$;

-- Name: aiae_guard_approval(); Type: FUNCTION
CREATE FUNCTION public.aiae_guard_approval() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
          IF ROW(NEW.approval_group_id, NEW.system_id, NEW.system_version_id,
                 NEW.gate_key, NEW.subject_type, NEW.subject_id,
                 NEW.required_role_key, NEW.requested_by_id, NEW.requested_at)
             IS DISTINCT FROM
             ROW(OLD.approval_group_id, OLD.system_id, OLD.system_version_id,
                 OLD.gate_key, OLD.subject_type, OLD.subject_id,
                 OLD.required_role_key, OLD.requested_by_id, OLD.requested_at) THEN
            RAISE EXCEPTION 'approval identity is immutable';
          END IF;
          IF OLD.status <> 'pending' THEN
            IF NOT (OLD.status = 'approved' AND NEW.status = 'invalidated'
                    AND NEW.invalidated_at IS NOT NULL) THEN
              RAISE EXCEPTION 'recorded approval decision is immutable';
            END IF;
          ELSIF NEW.status <> 'pending'
                AND (NEW.approver_id IS NULL OR NEW.decided_at IS NULL) THEN
            RAISE EXCEPTION 'approval decision requires approver and decision time';
          END IF;
          RETURN NEW;
        END $$;

-- Name: aiae_guard_artifact_object(); Type: FUNCTION
CREATE FUNCTION public.aiae_guard_artifact_object() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
          IF ROW(NEW.artifact_id, NEW.container_name, NEW.object_key,
                 NEW.blob_version_id, NEW.checksum_sha256, NEW.content_type,
                 NEW.size_bytes, NEW.promoted_from_id, NEW.created_at)
             IS DISTINCT FROM
             ROW(OLD.artifact_id, OLD.container_name, OLD.object_key,
                 OLD.blob_version_id, OLD.checksum_sha256, OLD.content_type,
                 OLD.size_bytes, OLD.promoted_from_id, OLD.created_at) THEN
            RAISE EXCEPTION 'artifact object identity and bytes are immutable';
          END IF;
          RETURN NEW;
        END $$;

-- Name: aiae_guard_code_run_state(); Type: FUNCTION
CREATE FUNCTION public.aiae_guard_code_run_state() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
          IF NEW.system_id <> OLD.system_id
             OR NEW.system_version_id <> OLD.system_version_id
             OR NEW.context_package_id <> OLD.context_package_id
             OR NEW.created_by_id <> OLD.created_by_id
             OR NEW.base_sha <> OLD.base_sha
             OR NEW.plan_hash <> OLD.plan_hash THEN
            RAISE EXCEPTION 'code run identity is immutable';
          END IF;
          IF NEW.state IS DISTINCT FROM OLD.state THEN
            IF NEW.state_version <> OLD.state_version + 1 THEN
              RAISE EXCEPTION 'state transition requires next state_version';
            END IF;
          ELSIF NEW.state_version <> OLD.state_version THEN
            RAISE EXCEPTION 'state_version changes only with state';
          END IF;
          IF NEW.event_sequence < OLD.event_sequence THEN
            RAISE EXCEPTION 'event_sequence cannot decrease';
          END IF;
          RETURN NEW;
        END $$;

-- Name: aiae_guard_execution_state(); Type: FUNCTION
CREATE FUNCTION public.aiae_guard_execution_state() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status THEN
            IF NEW.state_version <> OLD.state_version + 1 THEN
              RAISE EXCEPTION 'execution transition requires next state_version';
            END IF;
          ELSIF NEW.state_version <> OLD.state_version THEN
            RAISE EXCEPTION 'state_version changes only with status';
          END IF;
          RETURN NEW;
        END $$;

-- Name: aiae_reject_mutation(); Type: FUNCTION
CREATE FUNCTION public.aiae_reject_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
          IF TG_OP = 'DELETE'
             AND current_setting('aiae.maintenance_mode', true) = 'on'
             AND current_user = pg_get_userbyid(
               (SELECT relowner FROM pg_class WHERE oid = TG_RELID)
             ) THEN
            RETURN OLD;
          END IF;
          RAISE EXCEPTION '% is append-only', TG_TABLE_NAME
            USING ERRCODE = 'integrity_constraint_violation';
        END $$;

-- Name: aiae_validate_artifact_deletion(); Type: FUNCTION
CREATE FUNCTION public.aiae_validate_artifact_deletion() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        DECLARE approved boolean;
        BEGIN
          IF NEW.storage_status = 'deleted' AND OLD.storage_status <> 'deleted' THEN
            SELECT EXISTS (
              SELECT 1 FROM approvals p JOIN artifacts a ON a.system_id = p.system_id
              WHERE p.id = NEW.deletion_approval_id AND a.id = NEW.artifact_id
                AND p.status = 'approved'
                AND (p.valid_until IS NULL OR p.valid_until > CURRENT_TIMESTAMP)
            ) INTO approved;
            IF NEW.legal_hold OR NOT approved THEN
              RAISE EXCEPTION 'artifact deletion requires a valid approval and no hold';
            END IF;
          END IF;
          RETURN NEW;
        END $$;

-- Name: aiae_validate_resource_deletion(); Type: FUNCTION
CREATE FUNCTION public.aiae_validate_resource_deletion() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        DECLARE approved boolean;
        BEGIN
          IF NEW.lifecycle_state = 'deleted' AND OLD.lifecycle_state <> 'deleted' THEN
            SELECT EXISTS (
              SELECT 1 FROM approvals p
              WHERE p.id = NEW.deletion_approval_id AND p.system_id = NEW.system_id
                AND p.status = 'approved'
                AND (p.valid_until IS NULL OR p.valid_until > CURRENT_TIMESTAMP)
            ) INTO approved;
            IF NEW.legal_hold OR NOT approved OR NEW.evidence_artifact_id IS NULL
               OR NEW.last_verified_at IS NULL THEN
              RAISE EXCEPTION 'resource deletion lacks approval or verification';
            END IF;
          END IF;
          RETURN NEW;
        END $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

-- Name: access_assignments access_assignments_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.access_assignments
    ADD CONSTRAINT access_assignments_pkey PRIMARY KEY (id);

-- Name: agent_run_events agent_run_events_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.agent_run_events
    ADD CONSTRAINT agent_run_events_pkey PRIMARY KEY (id);

-- Name: agent_runs agent_runs_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT agent_runs_pkey PRIMARY KEY (id);

-- Name: approval_inputs approval_inputs_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT approval_inputs_pkey PRIMARY KEY (id);

-- Name: approvals approvals_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT approvals_pkey PRIMARY KEY (id);

-- Name: artifact_objects artifact_objects_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT artifact_objects_pkey PRIMARY KEY (id);

-- Name: artifacts artifacts_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT artifacts_pkey PRIMARY KEY (id);

-- Name: audit_events audit_events_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_pkey PRIMARY KEY (id);

-- Name: code_check_results code_check_results_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.code_check_results
    ADD CONSTRAINT code_check_results_pkey PRIMARY KEY (id);

-- Name: code_file_changes code_file_changes_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.code_file_changes
    ADD CONSTRAINT code_file_changes_pkey PRIMARY KEY (id);

-- Name: code_run_events code_run_events_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.code_run_events
    ADD CONSTRAINT code_run_events_pkey PRIMARY KEY (id);

-- Name: code_runs code_runs_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT code_runs_pkey PRIMARY KEY (id);

-- Name: conversations conversations_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT conversations_pkey PRIMARY KEY (id);

-- Name: data_retention_policies data_retention_policies_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.data_retention_policies
    ADD CONSTRAINT data_retention_policies_pkey PRIMARY KEY (id);

-- Name: evidence_links evidence_links_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT evidence_links_pkey PRIMARY KEY (id);

-- Name: execution_operations execution_operations_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT execution_operations_pkey PRIMARY KEY (id);

-- Name: executions executions_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_pkey PRIMARY KEY (id);

-- Name: github_auth_flows github_auth_flows_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.github_auth_flows
    ADD CONSTRAINT github_auth_flows_pkey PRIMARY KEY (id);

-- Name: github_connections github_connections_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.github_connections
    ADD CONSTRAINT github_connections_pkey PRIMARY KEY (id);

-- Name: github_connections github_connections_system_id_key; Type: CONSTRAINT
ALTER TABLE ONLY public.github_connections
    ADD CONSTRAINT github_connections_system_id_key UNIQUE (system_id);

-- Name: github_deliveries github_deliveries_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.github_deliveries
    ADD CONSTRAINT github_deliveries_pkey PRIMARY KEY (id);

-- Name: github_webhook_deliveries github_webhook_deliveries_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.github_webhook_deliveries
    ADD CONSTRAINT github_webhook_deliveries_pkey PRIMARY KEY (id);

-- Name: managed_resources managed_resources_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_pkey PRIMARY KEY (id);

-- Name: messages messages_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);

-- Name: source_categories source_categories_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.source_categories
    ADD CONSTRAINT source_categories_pkey PRIMARY KEY (id);

-- Name: system_versions system_versions_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT system_versions_pkey PRIMARY KEY (id);

-- Name: systems systems_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT systems_pkey PRIMARY KEY (id);

-- Name: agent_run_events uq_agent_run_events_sequence; Type: CONSTRAINT
ALTER TABLE ONLY public.agent_run_events
    ADD CONSTRAINT uq_agent_run_events_sequence UNIQUE (run_id, sequence);

-- Name: agent_runs uq_agent_runs_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT uq_agent_runs_id_system UNIQUE (id, system_id);

-- Name: agent_runs uq_agent_runs_system_actor_idempotency; Type: CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT uq_agent_runs_system_actor_idempotency UNIQUE (system_id, created_by_id, idempotency_key);

-- Name: approval_inputs uq_approval_inputs_exact_input; Type: CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT uq_approval_inputs_exact_input UNIQUE (approval_id, input_role, artifact_id, input_hash);

-- Name: approvals uq_approvals_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT uq_approvals_id_system UNIQUE (id, system_id);

-- Name: artifact_objects uq_artifact_objects_id_artifact; Type: CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT uq_artifact_objects_id_artifact UNIQUE (id, artifact_id);

-- Name: artifact_objects uq_artifact_objects_storage_version; Type: CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT uq_artifact_objects_storage_version UNIQUE (container_name, object_key, blob_version_id);

-- Name: artifacts uq_artifacts_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT uq_artifacts_id_system UNIQUE (id, system_id);

-- Name: code_check_results uq_code_check_results_sequence; Type: CONSTRAINT
ALTER TABLE ONLY public.code_check_results
    ADD CONSTRAINT uq_code_check_results_sequence UNIQUE (run_id, sequence);

-- Name: code_file_changes uq_code_file_changes_revision; Type: CONSTRAINT
ALTER TABLE ONLY public.code_file_changes
    ADD CONSTRAINT uq_code_file_changes_revision UNIQUE (run_id, path, change_no);

-- Name: code_run_events uq_code_run_events_sequence; Type: CONSTRAINT
ALTER TABLE ONLY public.code_run_events
    ADD CONSTRAINT uq_code_run_events_sequence UNIQUE (run_id, sequence);

-- Name: code_runs uq_code_runs_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT uq_code_runs_id_system UNIQUE (id, system_id);

-- Name: code_runs uq_code_runs_worktree_id; Type: CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT uq_code_runs_worktree_id UNIQUE (worktree_id);

-- Name: data_retention_policies uq_data_retention_policies_id_workspace; Type: CONSTRAINT
ALTER TABLE ONLY public.data_retention_policies
    ADD CONSTRAINT uq_data_retention_policies_id_workspace UNIQUE (id, workspace_id);

-- Name: data_retention_policies uq_data_retention_policies_version; Type: CONSTRAINT
ALTER TABLE ONLY public.data_retention_policies
    ADD CONSTRAINT uq_data_retention_policies_version UNIQUE (workspace_id, record_type, version);

-- Name: execution_operations uq_execution_operations_key; Type: CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT uq_execution_operations_key UNIQUE (execution_id, operation_key);

-- Name: executions uq_executions_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT uq_executions_id_system UNIQUE (id, system_id);

-- Name: executions uq_executions_id_version; Type: CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT uq_executions_id_version UNIQUE (id, system_version_id);

-- Name: github_deliveries uq_github_delivery_artifact_repository; Type: CONSTRAINT
ALTER TABLE ONLY public.github_deliveries
    ADD CONSTRAINT uq_github_delivery_artifact_repository UNIQUE (artifact_id, repository_id);

-- Name: github_webhook_deliveries uq_github_webhook_delivery; Type: CONSTRAINT
ALTER TABLE ONLY public.github_webhook_deliveries
    ADD CONSTRAINT uq_github_webhook_delivery UNIQUE (app_id, delivery_id);

-- Name: managed_resources uq_managed_resources_system_ref; Type: CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT uq_managed_resources_system_ref UNIQUE (system_id, resource_ref);

-- Name: messages uq_messages_conversation_sequence; Type: CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT uq_messages_conversation_sequence UNIQUE (conversation_id, sequence_no);

-- Name: messages uq_messages_id_conversation; Type: CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT uq_messages_id_conversation UNIQUE (id, conversation_id);

-- Name: source_categories uq_source_categories_category_key; Type: CONSTRAINT
ALTER TABLE ONLY public.source_categories
    ADD CONSTRAINT uq_source_categories_category_key UNIQUE (category_key);

-- Name: system_versions uq_system_versions_id_system; Type: CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT uq_system_versions_id_system UNIQUE (id, system_id);

-- Name: system_versions uq_system_versions_system_version; Type: CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT uq_system_versions_system_version UNIQUE (system_id, version_no);

-- Name: systems uq_systems_id_workspace; Type: CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT uq_systems_id_workspace UNIQUE (id, workspace_id);

-- Name: systems uq_systems_workspace_key; Type: CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT uq_systems_workspace_key UNIQUE (workspace_id, system_key);

-- Name: users uq_users_tenant_email; Type: CONSTRAINT
ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_tenant_email UNIQUE (tenant_id, email);

-- Name: users uq_users_tenant_object; Type: CONSTRAINT
ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_tenant_object UNIQUE (tenant_id, object_id);

-- Name: users uq_users_tenant_username; Type: CONSTRAINT
ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_tenant_username UNIQUE (tenant_id, username);

-- Name: work_items uq_work_items_id_version; Type: CONSTRAINT
ALTER TABLE ONLY public.work_items
    ADD CONSTRAINT uq_work_items_id_version UNIQUE (id, system_version_id);

-- Name: work_items uq_work_items_version_type_key_revision; Type: CONSTRAINT
ALTER TABLE ONLY public.work_items
    ADD CONSTRAINT uq_work_items_version_type_key_revision UNIQUE (system_version_id, item_type, item_key, item_revision);

-- Name: workspaces uq_workspaces_workspace_key; Type: CONSTRAINT
ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT uq_workspaces_workspace_key UNIQUE (workspace_key);

-- Name: users users_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

-- Name: work_item_dependencies work_item_dependencies_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT work_item_dependencies_pkey PRIMARY KEY (system_version_id, work_item_id, depends_on_work_item_id);

-- Name: work_items work_items_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.work_items
    ADD CONSTRAINT work_items_pkey PRIMARY KEY (id);

-- Name: workspaces workspaces_pkey; Type: CONSTRAINT
ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_pkey PRIMARY KEY (id);

-- Name: ix_access_assignments_system_role_status; Type: INDEX
CREATE INDEX ix_access_assignments_system_role_status ON public.access_assignments USING btree (system_id, role_key, status);

-- Name: ix_access_assignments_user_status; Type: INDEX
CREATE INDEX ix_access_assignments_user_status ON public.access_assignments USING btree (user_id, status);

-- Name: ix_access_assignments_workspace_role_status; Type: INDEX
CREATE INDEX ix_access_assignments_workspace_role_status ON public.access_assignments USING btree (workspace_id, role_key, status);

-- Name: ix_agent_run_events_run_created; Type: INDEX
CREATE INDEX ix_agent_run_events_run_created ON public.agent_run_events USING btree (run_id, created_at);

-- Name: ix_agent_runs_claim; Type: INDEX
CREATE INDEX ix_agent_runs_claim ON public.agent_runs USING btree (status, lease_expires_at, created_at);

-- Name: ix_agent_runs_system_created; Type: INDEX
CREATE INDEX ix_agent_runs_system_created ON public.agent_runs USING btree (system_id, created_at);

-- Name: ix_approval_inputs_artifact_object_id; Type: INDEX
CREATE INDEX ix_approval_inputs_artifact_object_id ON public.approval_inputs USING btree (artifact_object_id);

-- Name: ix_approval_inputs_system_id; Type: INDEX
CREATE INDEX ix_approval_inputs_system_id ON public.approval_inputs USING btree (system_id);

-- Name: ix_approvals_approver_status; Type: INDEX
CREATE INDEX ix_approvals_approver_status ON public.approvals USING btree (approver_id, status);

-- Name: ix_approvals_group_id; Type: INDEX
CREATE INDEX ix_approvals_group_id ON public.approvals USING btree (approval_group_id);

-- Name: ix_approvals_pending_gate; Type: INDEX
CREATE INDEX ix_approvals_pending_gate ON public.approvals USING btree (system_id, system_version_id, gate_key, requested_at) WHERE ((status)::text = 'pending'::text);

-- Name: ix_approvals_system_subject; Type: INDEX
CREATE INDEX ix_approvals_system_subject ON public.approvals USING btree (system_id, subject_id);

-- Name: ix_approvals_validity; Type: INDEX
CREATE INDEX ix_approvals_validity ON public.approvals USING btree (status, valid_until);

-- Name: ix_approvals_version_gate_status; Type: INDEX
CREATE INDEX ix_approvals_version_gate_status ON public.approvals USING btree (system_version_id, gate_key, status);

-- Name: ix_artifact_objects_artifact_status; Type: INDEX
CREATE INDEX ix_artifact_objects_artifact_status ON public.artifact_objects USING btree (artifact_id, storage_status);

-- Name: ix_artifact_objects_retention_due; Type: INDEX
CREATE INDEX ix_artifact_objects_retention_due ON public.artifact_objects USING btree (retention_until) WHERE ((legal_hold = false) AND ((storage_status)::text <> 'deleted'::text));

-- Name: ix_artifact_objects_retention_until; Type: INDEX
CREATE INDEX ix_artifact_objects_retention_until ON public.artifact_objects USING btree (retention_until);

-- Name: ix_artifacts_origin_message_id; Type: INDEX
CREATE INDEX ix_artifacts_origin_message_id ON public.artifacts USING btree (origin_message_id);

-- Name: ix_artifacts_revision_page; Type: INDEX
CREATE INDEX ix_artifacts_revision_page ON public.artifacts USING btree (system_id, introduced_in_version_id, kind, artifact_revision, id);

-- Name: ix_artifacts_system_version_kind; Type: INDEX
CREATE INDEX ix_artifacts_system_version_kind ON public.artifacts USING btree (system_id, introduced_in_version_id, kind);

-- Name: ix_audit_events_correlation_id; Type: INDEX
CREATE INDEX ix_audit_events_correlation_id ON public.audit_events USING btree (correlation_id);

-- Name: ix_audit_events_subject; Type: INDEX
CREATE INDEX ix_audit_events_subject ON public.audit_events USING btree (subject_type, subject_id);

-- Name: ix_audit_events_workspace_system_occurred; Type: INDEX
CREATE INDEX ix_audit_events_workspace_system_occurred ON public.audit_events USING btree (workspace_id, system_id, occurred_at);

-- Name: ix_code_check_results_run_status; Type: INDEX
CREATE INDEX ix_code_check_results_run_status ON public.code_check_results USING btree (run_id, status);

-- Name: ix_code_file_changes_run_status; Type: INDEX
CREATE INDEX ix_code_file_changes_run_status ON public.code_file_changes USING btree (run_id, status);

-- Name: ix_code_run_events_correlation_id; Type: INDEX
CREATE INDEX ix_code_run_events_correlation_id ON public.code_run_events USING btree (correlation_id);

-- Name: ix_code_run_events_run_created; Type: INDEX
CREATE INDEX ix_code_run_events_run_created ON public.code_run_events USING btree (run_id, created_at);

-- Name: ix_code_runs_cleanup_state; Type: INDEX
CREATE INDEX ix_code_runs_cleanup_state ON public.code_runs USING btree (cleanup_state);

-- Name: ix_code_runs_system_state_updated; Type: INDEX
CREATE INDEX ix_code_runs_system_state_updated ON public.code_runs USING btree (system_id, state, updated_at);

-- Name: ix_code_runs_system_version; Type: INDEX
CREATE INDEX ix_code_runs_system_version ON public.code_runs USING btree (system_id, system_version_id);

-- Name: ix_conversations_version_created; Type: INDEX
CREATE INDEX ix_conversations_version_created ON public.conversations USING btree (system_version_id, created_at, id);

-- Name: ix_conversations_version_stage_status; Type: INDEX
CREATE INDEX ix_conversations_version_stage_status ON public.conversations USING btree (system_version_id, stage_key, status);

-- Name: ix_data_retention_policies_workspace_status; Type: INDEX
CREATE INDEX ix_data_retention_policies_workspace_status ON public.data_retention_policies USING btree (workspace_id, status);

-- Name: ix_evidence_links_artifact_object_id; Type: INDEX
CREATE INDEX ix_evidence_links_artifact_object_id ON public.evidence_links USING btree (artifact_object_id);

-- Name: ix_evidence_links_system_id; Type: INDEX
CREATE INDEX ix_evidence_links_system_id ON public.evidence_links USING btree (system_id);

-- Name: ix_evidence_links_work_item_id; Type: INDEX
CREATE INDEX ix_evidence_links_work_item_id ON public.evidence_links USING btree (work_item_id);

-- Name: ix_execution_operations_external_reference; Type: INDEX
CREATE INDEX ix_execution_operations_external_reference ON public.execution_operations USING btree (external_reference);

-- Name: ix_execution_operations_reconcile; Type: INDEX
CREATE INDEX ix_execution_operations_reconcile ON public.execution_operations USING btree (updated_at) WHERE (((status)::text = 'uncertain'::text) OR ((reconciliation_state)::text = 'pending'::text));

-- Name: ix_execution_operations_status_updated; Type: INDEX
CREATE INDEX ix_execution_operations_status_updated ON public.execution_operations USING btree (status, updated_at);

-- Name: ix_executions_correlation_id; Type: INDEX
CREATE INDEX ix_executions_correlation_id ON public.executions USING btree (correlation_id);

-- Name: ix_executions_status_started; Type: INDEX
CREATE INDEX ix_executions_status_started ON public.executions USING btree (status, started_at);

-- Name: ix_executions_system_output; Type: INDEX
CREATE INDEX ix_executions_system_output ON public.executions USING btree (system_id, output_artifact_id);

-- Name: ix_executions_thread_checkpoint; Type: INDEX
CREATE INDEX ix_executions_thread_checkpoint ON public.executions USING btree (thread_id, checkpoint_id);

-- Name: ix_executions_version_status; Type: INDEX
CREATE INDEX ix_executions_version_status ON public.executions USING btree (system_version_id, status);

-- Name: ix_github_auth_flows_expiry; Type: INDEX
CREATE INDEX ix_github_auth_flows_expiry ON public.github_auth_flows USING btree (expires_at);

-- Name: ix_github_connections_installation; Type: INDEX
CREATE INDEX ix_github_connections_installation ON public.github_connections USING btree (app_id, installation_id);

-- Name: ix_github_webhook_repository_received; Type: INDEX
CREATE INDEX ix_github_webhook_repository_received ON public.github_webhook_deliveries USING btree (app_id, installation_id, repository_id, received_at);

-- Name: ix_managed_resources_retention_until; Type: INDEX
CREATE INDEX ix_managed_resources_retention_until ON public.managed_resources USING btree (retention_until);

-- Name: ix_managed_resources_review_due; Type: INDEX
CREATE INDEX ix_managed_resources_review_due ON public.managed_resources USING btree (review_due_at) WHERE ((lifecycle_state)::text <> 'deleted'::text);

-- Name: ix_managed_resources_state_review; Type: INDEX
CREATE INDEX ix_managed_resources_state_review ON public.managed_resources USING btree (lifecycle_state, review_due_at);

-- Name: ix_messages_conversation_created; Type: INDEX
CREATE INDEX ix_messages_conversation_created ON public.messages USING btree (conversation_id, created_at);

-- Name: ix_messages_conversation_question_batch; Type: INDEX
CREATE INDEX ix_messages_conversation_question_batch ON public.messages USING btree (conversation_id, question_batch_id);

-- Name: ix_messages_generated_by_execution_id; Type: INDEX
CREATE INDEX ix_messages_generated_by_execution_id ON public.messages USING btree (generated_by_execution_id);

-- Name: ix_messages_reply_to_message_id; Type: INDEX
CREATE INDEX ix_messages_reply_to_message_id ON public.messages USING btree (reply_to_message_id);

-- Name: ix_system_versions_system_status; Type: INDEX
CREATE INDEX ix_system_versions_system_status ON public.system_versions USING btree (system_id, status);

-- Name: ix_systems_workspace_status_stage; Type: INDEX
CREATE INDEX ix_systems_workspace_status_stage ON public.systems USING btree (workspace_id, status, current_stage);

-- Name: ix_work_item_dependencies_reverse; Type: INDEX
CREATE INDEX ix_work_item_dependencies_reverse ON public.work_item_dependencies USING btree (system_version_id, depends_on_work_item_id);

-- Name: ix_work_items_version_type_status; Type: INDEX
CREATE INDEX ix_work_items_version_type_status ON public.work_items USING btree (system_version_id, item_type, status);

-- Name: ix_workspaces_region_environment_status; Type: INDEX
CREATE INDEX ix_workspaces_region_environment_status ON public.workspaces USING btree (region_code, environment, status);

-- Name: uq_access_assignments_user_system_role; Type: INDEX
CREATE UNIQUE INDEX uq_access_assignments_user_system_role ON public.access_assignments USING btree (user_id, system_id, role_key) WHERE (system_id IS NOT NULL);

-- Name: uq_access_assignments_user_workspace_role; Type: INDEX
CREATE UNIQUE INDEX uq_access_assignments_user_workspace_role ON public.access_assignments USING btree (user_id, workspace_id, role_key) WHERE (workspace_id IS NOT NULL);

-- Name: agent_run_events trg_agent_run_events_append_only; Type: TRIGGER
CREATE TRIGGER trg_agent_run_events_append_only BEFORE DELETE OR UPDATE ON public.agent_run_events FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: approval_inputs trg_approval_inputs_append_only; Type: TRIGGER
CREATE TRIGGER trg_approval_inputs_append_only BEFORE DELETE OR UPDATE ON public.approval_inputs FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: approvals trg_approvals_guard; Type: TRIGGER
CREATE TRIGGER trg_approvals_guard BEFORE UPDATE ON public.approvals FOR EACH ROW EXECUTE FUNCTION public.aiae_guard_approval();

-- Name: artifact_objects trg_artifact_objects_deletion; Type: TRIGGER
CREATE TRIGGER trg_artifact_objects_deletion BEFORE UPDATE ON public.artifact_objects FOR EACH ROW EXECUTE FUNCTION public.aiae_validate_artifact_deletion();

-- Name: artifact_objects trg_artifact_objects_immutable; Type: TRIGGER
CREATE TRIGGER trg_artifact_objects_immutable BEFORE UPDATE ON public.artifact_objects FOR EACH ROW EXECUTE FUNCTION public.aiae_guard_artifact_object();

-- Name: audit_events trg_audit_events_append_only; Type: TRIGGER
CREATE TRIGGER trg_audit_events_append_only BEFORE DELETE OR UPDATE ON public.audit_events FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: code_check_results trg_code_check_results_append_only; Type: TRIGGER
CREATE TRIGGER trg_code_check_results_append_only BEFORE DELETE OR UPDATE ON public.code_check_results FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: code_file_changes trg_code_file_changes_append_only; Type: TRIGGER
CREATE TRIGGER trg_code_file_changes_append_only BEFORE DELETE OR UPDATE ON public.code_file_changes FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: code_run_events trg_code_run_events_append_only; Type: TRIGGER
CREATE TRIGGER trg_code_run_events_append_only BEFORE DELETE OR UPDATE ON public.code_run_events FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: code_runs trg_code_runs_state; Type: TRIGGER
CREATE TRIGGER trg_code_runs_state BEFORE UPDATE ON public.code_runs FOR EACH ROW EXECUTE FUNCTION public.aiae_guard_code_run_state();

-- Name: evidence_links trg_evidence_links_append_only; Type: TRIGGER
CREATE TRIGGER trg_evidence_links_append_only BEFORE DELETE OR UPDATE ON public.evidence_links FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: executions trg_executions_state; Type: TRIGGER
CREATE TRIGGER trg_executions_state BEFORE UPDATE ON public.executions FOR EACH ROW EXECUTE FUNCTION public.aiae_guard_execution_state();

-- Name: github_webhook_deliveries trg_github_webhook_deliveries_append_only; Type: TRIGGER
CREATE TRIGGER trg_github_webhook_deliveries_append_only BEFORE DELETE OR UPDATE ON public.github_webhook_deliveries FOR EACH ROW EXECUTE FUNCTION public.aiae_reject_mutation();

-- Name: managed_resources trg_managed_resources_deletion; Type: TRIGGER
CREATE TRIGGER trg_managed_resources_deletion BEFORE UPDATE ON public.managed_resources FOR EACH ROW EXECUTE FUNCTION public.aiae_validate_resource_deletion();

-- Name: agent_run_events agent_run_events_run_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_run_events
    ADD CONSTRAINT agent_run_events_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.agent_runs(id);

-- Name: agent_runs agent_runs_conversation_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT agent_runs_conversation_id_fkey FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);

-- Name: agent_runs agent_runs_created_by_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT agent_runs_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: agent_runs agent_runs_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT agent_runs_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: agent_runs agent_runs_system_version_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT agent_runs_system_version_id_fkey FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: approval_inputs approval_inputs_approval_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT approval_inputs_approval_id_fkey FOREIGN KEY (approval_id) REFERENCES public.approvals(id);

-- Name: approval_inputs approval_inputs_artifact_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT approval_inputs_artifact_id_fkey FOREIGN KEY (artifact_id) REFERENCES public.artifacts(id);

-- Name: approval_inputs approval_inputs_artifact_object_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT approval_inputs_artifact_object_id_fkey FOREIGN KEY (artifact_object_id) REFERENCES public.artifact_objects(id);

-- Name: approval_inputs approval_inputs_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT approval_inputs_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: code_check_results code_check_results_run_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_check_results
    ADD CONSTRAINT code_check_results_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.code_runs(id);

-- Name: code_file_changes code_file_changes_run_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_file_changes
    ADD CONSTRAINT code_file_changes_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.code_runs(id);

-- Name: code_run_events code_run_events_actor_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_run_events
    ADD CONSTRAINT code_run_events_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id);

-- Name: code_run_events code_run_events_run_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_run_events
    ADD CONSTRAINT code_run_events_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.code_runs(id);

-- Name: code_runs code_runs_context_package_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT code_runs_context_package_id_fkey FOREIGN KEY (context_package_id) REFERENCES public.artifacts(id);

-- Name: code_runs code_runs_created_by_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT code_runs_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: code_runs code_runs_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT code_runs_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: code_runs code_runs_system_version_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT code_runs_system_version_id_fkey FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: data_retention_policies data_retention_policies_approved_by_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.data_retention_policies
    ADD CONSTRAINT data_retention_policies_approved_by_id_fkey FOREIGN KEY (approved_by_id) REFERENCES public.users(id);

-- Name: data_retention_policies data_retention_policies_workspace_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.data_retention_policies
    ADD CONSTRAINT data_retention_policies_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: execution_operations execution_operations_evidence_artifact_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT execution_operations_evidence_artifact_id_fkey FOREIGN KEY (evidence_artifact_id) REFERENCES public.artifacts(id);

-- Name: execution_operations execution_operations_execution_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT execution_operations_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id);

-- Name: execution_operations execution_operations_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT execution_operations_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: access_assignments fk_access_assignments_assigned_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.access_assignments
    ADD CONSTRAINT fk_access_assignments_assigned_by_id_users FOREIGN KEY (assigned_by_id) REFERENCES public.users(id);

-- Name: access_assignments fk_access_assignments_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.access_assignments
    ADD CONSTRAINT fk_access_assignments_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: access_assignments fk_access_assignments_user_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.access_assignments
    ADD CONSTRAINT fk_access_assignments_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: access_assignments fk_access_assignments_workspace_id_workspaces; Type: FK CONSTRAINT
ALTER TABLE ONLY public.access_assignments
    ADD CONSTRAINT fk_access_assignments_workspace_id_workspaces FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: agent_runs fk_agent_runs_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.agent_runs
    ADD CONSTRAINT fk_agent_runs_version_system FOREIGN KEY (system_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: approval_inputs fk_approval_inputs_approval_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT fk_approval_inputs_approval_system FOREIGN KEY (approval_id, system_id) REFERENCES public.approvals(id, system_id);

-- Name: approval_inputs fk_approval_inputs_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT fk_approval_inputs_artifact_system FOREIGN KEY (artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: approval_inputs fk_approval_inputs_object_artifact; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approval_inputs
    ADD CONSTRAINT fk_approval_inputs_object_artifact FOREIGN KEY (artifact_object_id, artifact_id) REFERENCES public.artifact_objects(id, artifact_id);

-- Name: approvals fk_approvals_approver_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_approver_id_users FOREIGN KEY (approver_id) REFERENCES public.users(id);

-- Name: approvals fk_approvals_authority_assignment; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_authority_assignment FOREIGN KEY (authority_assignment_id) REFERENCES public.access_assignments(id);

-- Name: approvals fk_approvals_evidence_artifact_id_artifacts; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_evidence_artifact_id_artifacts FOREIGN KEY (evidence_artifact_id) REFERENCES public.artifacts(id);

-- Name: approvals fk_approvals_evidence_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_evidence_artifact_system FOREIGN KEY (evidence_artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: approvals fk_approvals_requested_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_requested_by_id_users FOREIGN KEY (requested_by_id) REFERENCES public.users(id);

-- Name: approvals fk_approvals_superseded_by; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_superseded_by FOREIGN KEY (superseded_by_id) REFERENCES public.approvals(id);

-- Name: approvals fk_approvals_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: approvals fk_approvals_system_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_system_version_id_system_versions FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: approvals fk_approvals_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.approvals
    ADD CONSTRAINT fk_approvals_version_system FOREIGN KEY (system_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: artifact_objects fk_artifact_objects_artifact_id_artifacts; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT fk_artifact_objects_artifact_id_artifacts FOREIGN KEY (artifact_id) REFERENCES public.artifacts(id);

-- Name: artifact_objects fk_artifact_objects_deletion_approval; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT fk_artifact_objects_deletion_approval FOREIGN KEY (deletion_approval_id) REFERENCES public.approvals(id);

-- Name: artifact_objects fk_artifact_objects_promoted_from_id_artifact_objects; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifact_objects
    ADD CONSTRAINT fk_artifact_objects_promoted_from_id_artifact_objects FOREIGN KEY (promoted_from_id) REFERENCES public.artifact_objects(id);

-- Name: artifacts fk_artifacts_created_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_created_by_id_users FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: artifacts fk_artifacts_introduced_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_introduced_version_id_system_versions FOREIGN KEY (introduced_in_version_id) REFERENCES public.system_versions(id);

-- Name: artifacts fk_artifacts_origin_message_id_messages; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_origin_message_id_messages FOREIGN KEY (origin_message_id) REFERENCES public.messages(id);

-- Name: artifacts fk_artifacts_source_category_id_source_categories; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_source_category_id_source_categories FOREIGN KEY (source_category_id) REFERENCES public.source_categories(id);

-- Name: artifacts fk_artifacts_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: artifacts fk_artifacts_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.artifacts
    ADD CONSTRAINT fk_artifacts_version_system FOREIGN KEY (introduced_in_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: audit_events fk_audit_events_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT fk_audit_events_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: audit_events fk_audit_events_user_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT fk_audit_events_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: audit_events fk_audit_events_workspace_id_workspaces; Type: FK CONSTRAINT
ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT fk_audit_events_workspace_id_workspaces FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: code_runs fk_code_runs_context_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT fk_code_runs_context_artifact_system FOREIGN KEY (context_package_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: code_runs fk_code_runs_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.code_runs
    ADD CONSTRAINT fk_code_runs_version_system FOREIGN KEY (system_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: conversations fk_conversations_created_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_created_by_id_users FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: conversations fk_conversations_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: conversations fk_conversations_system_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_system_version_id_system_versions FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: conversations fk_conversations_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT fk_conversations_version_system FOREIGN KEY (system_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: evidence_links fk_evidence_links_artifact_id_artifacts; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_artifact_id_artifacts FOREIGN KEY (artifact_id) REFERENCES public.artifacts(id);

-- Name: evidence_links fk_evidence_links_artifact_object_id_artifact_objects; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_artifact_object_id_artifact_objects FOREIGN KEY (artifact_object_id) REFERENCES public.artifact_objects(id);

-- Name: evidence_links fk_evidence_links_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_artifact_system FOREIGN KEY (artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: evidence_links fk_evidence_links_object_artifact; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_object_artifact FOREIGN KEY (artifact_object_id, artifact_id) REFERENCES public.artifact_objects(id, artifact_id);

-- Name: evidence_links fk_evidence_links_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: evidence_links fk_evidence_links_work_item_id_work_items; Type: FK CONSTRAINT
ALTER TABLE ONLY public.evidence_links
    ADD CONSTRAINT fk_evidence_links_work_item_id_work_items FOREIGN KEY (work_item_id) REFERENCES public.work_items(id);

-- Name: execution_operations fk_execution_operations_evidence_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT fk_execution_operations_evidence_artifact_system FOREIGN KEY (evidence_artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: execution_operations fk_execution_operations_execution_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.execution_operations
    ADD CONSTRAINT fk_execution_operations_execution_system FOREIGN KEY (execution_id, system_id) REFERENCES public.executions(id, system_id);

-- Name: executions fk_executions_output_artifact_id_artifacts; Type: FK CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_output_artifact_id_artifacts FOREIGN KEY (output_artifact_id) REFERENCES public.artifacts(id);

-- Name: executions fk_executions_output_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_output_artifact_system FOREIGN KEY (output_artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: executions fk_executions_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: executions fk_executions_system_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_system_version_id_system_versions FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: executions fk_executions_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.executions
    ADD CONSTRAINT fk_executions_version_system FOREIGN KEY (system_version_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: github_auth_flows fk_github_auth_flows_system_workspace; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_auth_flows
    ADD CONSTRAINT fk_github_auth_flows_system_workspace FOREIGN KEY (system_id, workspace_id) REFERENCES public.systems(id, workspace_id);

-- Name: github_connections fk_github_connections_system_workspace; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_connections
    ADD CONSTRAINT fk_github_connections_system_workspace FOREIGN KEY (system_id, workspace_id) REFERENCES public.systems(id, workspace_id);

-- Name: github_deliveries fk_github_delivery_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_deliveries
    ADD CONSTRAINT fk_github_delivery_artifact_system FOREIGN KEY (artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: managed_resources fk_managed_resources_deletion_approval_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT fk_managed_resources_deletion_approval_system FOREIGN KEY (deletion_approval_id, system_id) REFERENCES public.approvals(id, system_id);

-- Name: managed_resources fk_managed_resources_evidence_artifact_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT fk_managed_resources_evidence_artifact_system FOREIGN KEY (evidence_artifact_id, system_id) REFERENCES public.artifacts(id, system_id);

-- Name: managed_resources fk_managed_resources_execution_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT fk_managed_resources_execution_system FOREIGN KEY (execution_id, system_id) REFERENCES public.executions(id, system_id);

-- Name: managed_resources fk_managed_resources_policy_workspace; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT fk_managed_resources_policy_workspace FOREIGN KEY (retention_policy_id, workspace_id) REFERENCES public.data_retention_policies(id, workspace_id);

-- Name: managed_resources fk_managed_resources_system_workspace; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT fk_managed_resources_system_workspace FOREIGN KEY (system_id, workspace_id) REFERENCES public.systems(id, workspace_id);

-- Name: messages fk_messages_conversation_id_conversations; Type: FK CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_conversation_id_conversations FOREIGN KEY (conversation_id) REFERENCES public.conversations(id);

-- Name: messages fk_messages_generated_by_execution_id_executions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_generated_by_execution_id_executions FOREIGN KEY (generated_by_execution_id) REFERENCES public.executions(id);

-- Name: messages fk_messages_reply_conversation; Type: FK CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_reply_conversation FOREIGN KEY (reply_to_message_id, conversation_id) REFERENCES public.messages(id, conversation_id);

-- Name: messages fk_messages_reply_to_message_id_messages; Type: FK CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_reply_to_message_id_messages FOREIGN KEY (reply_to_message_id) REFERENCES public.messages(id);

-- Name: messages fk_messages_sender_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.messages
    ADD CONSTRAINT fk_messages_sender_id_users FOREIGN KEY (sender_id) REFERENCES public.users(id);

-- Name: system_versions fk_system_versions_base_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT fk_system_versions_base_system FOREIGN KEY (based_on_id, system_id) REFERENCES public.system_versions(id, system_id);

-- Name: system_versions fk_system_versions_based_on_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT fk_system_versions_based_on_id_system_versions FOREIGN KEY (based_on_id) REFERENCES public.system_versions(id);

-- Name: system_versions fk_system_versions_created_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT fk_system_versions_created_by_id_users FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: system_versions fk_system_versions_system_id_systems; Type: FK CONSTRAINT
ALTER TABLE ONLY public.system_versions
    ADD CONSTRAINT fk_system_versions_system_id_systems FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: systems fk_systems_created_by_id_users; Type: FK CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT fk_systems_created_by_id_users FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: systems fk_systems_working_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT fk_systems_working_version_id_system_versions FOREIGN KEY (working_version_id) REFERENCES public.system_versions(id);

-- Name: systems fk_systems_working_version_system; Type: FK CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT fk_systems_working_version_system FOREIGN KEY (working_version_id, id) REFERENCES public.system_versions(id, system_id);

-- Name: systems fk_systems_workspace_id_workspaces; Type: FK CONSTRAINT
ALTER TABLE ONLY public.systems
    ADD CONSTRAINT fk_systems_workspace_id_workspaces FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: work_item_dependencies fk_work_item_dependencies_item_version; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT fk_work_item_dependencies_item_version FOREIGN KEY (work_item_id, system_version_id) REFERENCES public.work_items(id, system_version_id);

-- Name: work_item_dependencies fk_work_item_dependencies_parent_version; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT fk_work_item_dependencies_parent_version FOREIGN KEY (depends_on_work_item_id, system_version_id) REFERENCES public.work_items(id, system_version_id);

-- Name: work_items fk_work_items_system_version_id_system_versions; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_items
    ADD CONSTRAINT fk_work_items_system_version_id_system_versions FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: github_auth_flows github_auth_flows_user_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_auth_flows
    ADD CONSTRAINT github_auth_flows_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: github_auth_flows github_auth_flows_workspace_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_auth_flows
    ADD CONSTRAINT github_auth_flows_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: github_connections github_connections_connected_by_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_connections
    ADD CONSTRAINT github_connections_connected_by_id_fkey FOREIGN KEY (connected_by_id) REFERENCES public.users(id);

-- Name: github_connections github_connections_workspace_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_connections
    ADD CONSTRAINT github_connections_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: github_deliveries github_deliveries_connection_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_deliveries
    ADD CONSTRAINT github_deliveries_connection_id_fkey FOREIGN KEY (connection_id) REFERENCES public.github_connections(id);

-- Name: github_deliveries github_deliveries_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.github_deliveries
    ADD CONSTRAINT github_deliveries_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: managed_resources managed_resources_deletion_approval_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_deletion_approval_id_fkey FOREIGN KEY (deletion_approval_id) REFERENCES public.approvals(id);

-- Name: managed_resources managed_resources_evidence_artifact_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_evidence_artifact_id_fkey FOREIGN KEY (evidence_artifact_id) REFERENCES public.artifacts(id);

-- Name: managed_resources managed_resources_execution_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id);

-- Name: managed_resources managed_resources_retention_policy_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_retention_policy_id_fkey FOREIGN KEY (retention_policy_id) REFERENCES public.data_retention_policies(id);

-- Name: managed_resources managed_resources_system_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_system_id_fkey FOREIGN KEY (system_id) REFERENCES public.systems(id);

-- Name: managed_resources managed_resources_workspace_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.managed_resources
    ADD CONSTRAINT managed_resources_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id);

-- Name: work_item_dependencies work_item_dependencies_depends_on_work_item_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT work_item_dependencies_depends_on_work_item_id_fkey FOREIGN KEY (depends_on_work_item_id) REFERENCES public.work_items(id);

-- Name: work_item_dependencies work_item_dependencies_system_version_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT work_item_dependencies_system_version_id_fkey FOREIGN KEY (system_version_id) REFERENCES public.system_versions(id);

-- Name: work_item_dependencies work_item_dependencies_work_item_id_fkey; Type: FK CONSTRAINT
ALTER TABLE ONLY public.work_item_dependencies
    ADD CONSTRAINT work_item_dependencies_work_item_id_fkey FOREIGN KEY (work_item_id) REFERENCES public.work_items(id);

-- Name: agent_run_events; Type: ROW SECURITY
ALTER TABLE public.agent_run_events ENABLE ROW LEVEL SECURITY;

-- Name: agent_runs; Type: ROW SECURITY
ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY;

-- Name: approval_inputs; Type: ROW SECURITY
ALTER TABLE public.approval_inputs ENABLE ROW LEVEL SECURITY;

-- Name: approvals; Type: ROW SECURITY
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;

-- Name: artifact_objects; Type: ROW SECURITY
ALTER TABLE public.artifact_objects ENABLE ROW LEVEL SECURITY;

-- Name: artifacts; Type: ROW SECURITY
ALTER TABLE public.artifacts ENABLE ROW LEVEL SECURITY;

-- Name: audit_events; Type: ROW SECURITY
ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;

-- Name: code_check_results; Type: ROW SECURITY
ALTER TABLE public.code_check_results ENABLE ROW LEVEL SECURITY;

-- Name: code_file_changes; Type: ROW SECURITY
ALTER TABLE public.code_file_changes ENABLE ROW LEVEL SECURITY;

-- Name: code_run_events; Type: ROW SECURITY
ALTER TABLE public.code_run_events ENABLE ROW LEVEL SECURITY;

-- Name: code_runs; Type: ROW SECURITY
ALTER TABLE public.code_runs ENABLE ROW LEVEL SECURITY;

-- Name: conversations; Type: ROW SECURITY
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;

-- Name: data_retention_policies; Type: ROW SECURITY
ALTER TABLE public.data_retention_policies ENABLE ROW LEVEL SECURITY;

-- Name: evidence_links; Type: ROW SECURITY
ALTER TABLE public.evidence_links ENABLE ROW LEVEL SECURITY;

-- Name: execution_operations; Type: ROW SECURITY
ALTER TABLE public.execution_operations ENABLE ROW LEVEL SECURITY;

-- Name: executions; Type: ROW SECURITY
ALTER TABLE public.executions ENABLE ROW LEVEL SECURITY;

-- Name: github_auth_flows; Type: ROW SECURITY
ALTER TABLE public.github_auth_flows ENABLE ROW LEVEL SECURITY;

-- Name: github_connections; Type: ROW SECURITY
ALTER TABLE public.github_connections ENABLE ROW LEVEL SECURITY;

-- Name: github_deliveries; Type: ROW SECURITY
ALTER TABLE public.github_deliveries ENABLE ROW LEVEL SECURITY;

-- Name: managed_resources; Type: ROW SECURITY
ALTER TABLE public.managed_resources ENABLE ROW LEVEL SECURITY;

-- Name: messages; Type: ROW SECURITY
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;

-- Name: system_versions; Type: ROW SECURITY
ALTER TABLE public.system_versions ENABLE ROW LEVEL SECURITY;

-- Name: systems; Type: ROW SECURITY
ALTER TABLE public.systems ENABLE ROW LEVEL SECURITY;

-- Name: work_item_dependencies; Type: ROW SECURITY
ALTER TABLE public.work_item_dependencies ENABLE ROW LEVEL SECURITY;

-- Name: work_items; Type: ROW SECURITY
ALTER TABLE public.work_items ENABLE ROW LEVEL SECURITY;

-- Name: agent_run_events workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.agent_run_events USING ((EXISTS ( SELECT 1
   FROM (public.agent_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = agent_run_events.run_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.agent_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = agent_run_events.run_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: agent_runs workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.agent_runs USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = agent_runs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = agent_runs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: approval_inputs workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.approval_inputs USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = approval_inputs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = approval_inputs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: approvals workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.approvals USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = approvals.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = approvals.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: artifact_objects workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.artifact_objects USING ((EXISTS ( SELECT 1
   FROM (public.artifacts a
     JOIN public.systems s ON ((s.id = a.system_id)))
  WHERE ((a.id = artifact_objects.artifact_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.artifacts a
     JOIN public.systems s ON ((s.id = a.system_id)))
  WHERE ((a.id = artifact_objects.artifact_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: artifacts workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.artifacts USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = artifacts.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = artifacts.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: audit_events workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.audit_events USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: code_check_results workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.code_check_results USING ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_check_results.run_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_check_results.run_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: code_file_changes workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.code_file_changes USING ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_file_changes.run_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_file_changes.run_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: code_run_events workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.code_run_events USING ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_run_events.run_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.code_runs r
     JOIN public.systems s ON ((s.id = r.system_id)))
  WHERE ((r.id = code_run_events.run_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: code_runs workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.code_runs USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = code_runs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = code_runs.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: conversations workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.conversations USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = conversations.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = conversations.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: data_retention_policies workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.data_retention_policies USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: evidence_links workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.evidence_links USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = evidence_links.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = evidence_links.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: execution_operations workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.execution_operations USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = execution_operations.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = execution_operations.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: executions workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.executions USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = executions.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = executions.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: github_auth_flows workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.github_auth_flows USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: github_connections workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.github_connections USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: github_deliveries workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.github_deliveries USING ((EXISTS ( SELECT 1
   FROM public.systems
  WHERE ((systems.id = github_deliveries.system_id) AND (systems.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems
  WHERE ((systems.id = github_deliveries.system_id) AND (systems.workspace_id = public.aiae_current_workspace_id())))));

-- Name: managed_resources workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.managed_resources USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: messages workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.messages USING ((EXISTS ( SELECT 1
   FROM (public.conversations c
     JOIN public.systems s ON ((s.id = c.system_id)))
  WHERE ((c.id = messages.conversation_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.conversations c
     JOIN public.systems s ON ((s.id = c.system_id)))
  WHERE ((c.id = messages.conversation_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: system_versions workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.system_versions USING ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = system_versions.system_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM public.systems s
  WHERE ((s.id = system_versions.system_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: systems workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.systems USING ((workspace_id = public.aiae_current_workspace_id())) WITH CHECK ((workspace_id = public.aiae_current_workspace_id()));

-- Name: work_item_dependencies workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.work_item_dependencies USING ((EXISTS ( SELECT 1
   FROM (public.system_versions sv
     JOIN public.systems s ON ((s.id = sv.system_id)))
  WHERE ((sv.id = work_item_dependencies.system_version_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.system_versions sv
     JOIN public.systems s ON ((s.id = sv.system_id)))
  WHERE ((sv.id = work_item_dependencies.system_version_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));

-- Name: work_items workspace_isolation; Type: POLICY
CREATE POLICY workspace_isolation ON public.work_items USING ((EXISTS ( SELECT 1
   FROM (public.system_versions sv
     JOIN public.systems s ON ((s.id = sv.system_id)))
  WHERE ((sv.id = work_items.system_version_id) AND (s.workspace_id = public.aiae_current_workspace_id()))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.system_versions sv
     JOIN public.systems s ON ((s.id = sv.system_id)))
  WHERE ((sv.id = work_items.system_version_id) AND (s.workspace_id = public.aiae_current_workspace_id())))));
