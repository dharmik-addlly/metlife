# Japan lead nurturing ER and workflow recovery

Approved Test 567 design revision `b1eeb0f4-60dd-4074-971e-da80402c2c1f`. The tables below describe the saved logical design. The generated application must demonstrate restart and replay behavior during Build. [Open the live ER diagram](http://localhost:5174/systems/469f4926-59b6-4188-a38e-b333456dac32/data/model)

**REL-006 was corrected and reapproved.** An imported lead can have zero checkpoint heads before enrollment. Every current head belongs to exactly one lead. The persisted ER has `from_minimum=0` and `to_minimum=1`. One fictional imported lead with a null thread and an empty checkpoint table passed the native dataset validator. The workflow must still demonstrate creation of a real checkpoint, restart and safe replay in the built application.

## Entity catalogue

| Entity | Primary key | Other unique fields | Remaining fields |
|---|---|---|---|
| ENT-001 Canonical Lead Record | `lead_id` | `thread_id` | `source_request_id`, `email`, `phone_number`, `last_name_kanji`, `first_name_kanji`, `date_of_birth`, `gender`, `prefecture`, `zip_code`, `memo`, `campaign_code`, `contract_status`, `face_to_face_flag`, `quote_number`, `mail_id`, `survey_answer_3`, `survey_answer_4`, `survey_answer_5`, `opt_in_suppression`, `commit_time`, `banner_code`, `product_code`, `plan_code`, `mobile_site_flag`, `mail_error_flag`, `session_id`, `data_quality_status`, `journey_state`, `received_timestamp` |
| ENT-002 Campaign Engagement Event | `event_id` | — | `lead_id`, `event_type`, `event_timestamp`, `click_url`, `campaign_id`, `cta_branch`, `last_event_date`, `bounce_flag` |
| ENT-003 Human Review Item | `review_id` | — | `lead_id`, `thread_id`, `gate`, `decision_episode_id`, `version_number`, `is_active_revision`, `draft_content`, `status`, `created_at` |
| ENT-004 Audit Log Record | `audit_id` | — | `decision_episode_id`, `operator_user_id`, `decision`, `feedback_notes`, `timestamp` |
| ENT-005 Adviser Handoff Brief | `brief_id` | `decision_episode_id` | `lead_id`, `brief_content`, `created_at` |
| ENT-006 User Account | `user_id` | `email` | `password_hash`, `hitl_approve_permission` |
| ENT-007 Workflow Execution Checkpoint | `thread_id` | — | `checkpoint_id`, `checkpoint_data`, `created_at` |
| ENT-008 Scheduled Workflow Timer | `timer_id` | — | `lead_id`, `thread_id`, `timer_type`, `status`, `due_at` |
| ENT-009 Email Outbox Message | `outbox_id` | — | `lead_id`, `thread_id`, `review_id`, `decision_episode_id`, `idempotency_key`, `subject`, `body`, `scheduled_for`, `status`, `simulated_receipt_timestamp`, `receipt_outcome` |
| ENT-010 Unlinked Event Exception Queue | `exception_id` | — | `source_id`, `raw_payload`, `exception_reason`, `created_at`, `status` |

## Relationships

| ID | From | To | Cardinality |
|---|---|---|---|
| REL-001 | Canonical Lead Record.`lead_id` | Campaign Engagement Event.`lead_id` | one to many |
| REL-002 | Canonical Lead Record.`lead_id` | Human Review Item.`lead_id` | one to many |
| REL-003 | Canonical Lead Record.`lead_id` | Adviser Handoff Brief.`lead_id` | one to many |
| REL-004 | Canonical Lead Record.`lead_id` | Scheduled Workflow Timer.`lead_id` | one to many |
| REL-005 | Canonical Lead Record.`lead_id` | Email Outbox Message.`lead_id` | one to many |
| REL-006 | Workflow Execution Checkpoint.`thread_id` | Canonical Lead Record.`thread_id` | one to one |
| REL-007 | Adviser Handoff Brief.`decision_episode_id` | Audit Log Record.`decision_episode_id` | one to many |
| REL-008 | Human Review Item.`review_id` | Email Outbox Message.`review_id` | one to many |

## Workflow recovery

| Record | Lookup fields | Resume trigger | Recovery rule |
|---|---|---|---|
| Canonical Lead Record | `lead_id` | System restart or engine pause recovery | Read lead record by lead_id, verify data_quality_status and opt_in_suppression flag before evaluating next journey step. |
| Campaign Engagement Event | `event_id` | Inbound event replay or seed load deduplication | Query event by event_id to prevent duplicate scoring or workflow triggers. |
| Human Review Item | `review_id` | Human-in-the-loop review queue polling or decision submission | Read review item by review_id, recheck operator hitl_approve RBAC permission, and ensure decision_episode_id maintains exactly one active revision row. |
| Adviser Handoff Brief | `brief_id` | Adviser brief view or handoff retry | Read handoff brief by brief_id or decision_episode_id to ensure exactly one brief exists per decision episode without duplicate generation. |
| Workflow Execution Checkpoint | `thread_id` | LangGraph workflow engine restart or checkpoint resume | Load durable checkpoint state by thread_id to restore execution graph and resume pending nodes. |
| Scheduled Workflow Timer | `timer_id` | Scheduler tick or system wake-up | Query pending timers where due_at <= current_utc_time, recheck lead consent and JST quiet hours window (23:00-08:00 JST), and fire due workflow step. |
| Email Outbox Message | `outbox_id`, `idempotency_key` | Outbox delivery worker dispatch loop | Read outbox record by idempotency_key, re-evaluate lead OPT_IN status and quiet hours, and emit at most one simulated receipt per dispatch attempt. |
| Unlinked Event Exception Queue | `exception_id` | Operator exception queue review or manual resolution trigger | Read exception record by exception_id, verify status, and recheck lead linkage before re-ingesting or discarding raw payload. |

## Reference implementation cross-check

The Japan reference chooses PostgreSQL or SQLite for durable checkpoints and can fall back to in-memory storage. It creates a separate thread for each lead and interrupts at G1 through G5. Test 567's restart acceptance requires a persistent saver. Running with an in-memory saver cannot establish a passing result. [Checkpoint selection and workflow graph](../../lead_nurturing/metlife_agents_backend/core/v1/services/agents/graph.py)

The reference persists due timers, pending or held email, and adviser handoffs outside the saver. Test 567 maps these responsibilities to ENT-008, ENT-009 and ENT-005. Its design also calls for a logical dispatch key and a saved simulated receipt, both of which need runtime verification. [Timers](../../lead_nurturing/metlife_agents_backend/model/database/v1/workflow_timers.py) · [Email outbox](../../lead_nurturing/metlife_agents_backend/model/database/v1/email_outbox.py) · [Adviser handoffs](../../lead_nurturing/metlife_agents_backend/model/database/v1/sales_handoffs.py)

## Runtime acceptance

1. Pause two leads at the same human gate, restart the service, and resume one lead. Its thread, review episode and approved revision must match. The other lead must remain paused.
2. Reject a draft, approve its replacement, and retry the stale approval. Retain both revisions and authorize only the active approved revision.
3. Restart across a quiet-hours timer, then change consent before the timer fires. Verify the suppression in the operator history and count zero simulated sends.
4. Process a permitted dispatch concurrently and retry it after restart. The outbox design captures a dispatch key. Verify the implementation reserves that key atomically and records exactly one simulated receipt for the logical delivery.
5. Replay G4 approval. Verify one adviser handoff for the episode and reconcile the dashboard with the saved receipt.
