# AIAE engineering audit

13 December 2026. Scope covers AIAE’s FastAPI backend, React frontend and durable lifecycle. Validation uses a disposable PostgreSQL database, scripted providers, local native containers and simulated GitHub operations. The Japan project Build remains cancelled.

## Execution paths reviewed

| Path | Contract checked |
|---|---|
| Authentication and project creation | The API resolves the workspace identity and assigns the project version and roles. The worker resolves the submitting identity again before executing. |
| Source intake, extraction and artifact storage | Upload policies select the parser by artifact type. Artifact metadata binds version, checksum and immutable storage object. Transaction outcomes determine when an object may be removed. |
| Clarification, Understanding, Context Package and requirements | LangGraph records named waits. Answers and approval services check the conversation, inputs and current version before advancing the project. |
| Data sources, mapping, flow, ER design, architecture and synthetic data | Each dependent stage reads approved evidence. Review and upload validation must use the same project version as the target conversation. |
| Test cases, implementation plan and prototype | Structured generation validates schemas, requirement citations, test placement and protected evidence before persisting work or opening review. |
| Build and native tests | Task scope constrains inputs and runnable cases. Native receipts bind the project and verification bytes. Negative controls and independent review remain separate evidence. |
| Git, final testing and handover | Source and remote branch checks protect delivery. Final qualification selects the tested artifact. Handover reads the recorded results and their exact source and receipt chain. |
| Worker and frontend | The durable queue claims one run with a renewable lease. PostgreSQL serializes graph access per conversation. The browser replays durable events and refreshes lifecycle data on completion or a human decision. |

## Correctness and simplification

| Before | Change and evidence |
|---|---|
| A process holding an expired lease could renew it, and a replaced worker could open a provider before noticing the new owner. | Reject expiry on renewal and validate the live lease before provider initialization, progress writes and completion. Simulate the old and new owners on the same durable row. |
| Completion could win after the API had accepted Stop. Four paths assembled their own cancellation event. | Completion checks cancellation while locking the run. One transaction helper records the final event and releases the lease for queued, active and abandoned cancellations. |
| Some stage errors and continued conversation lock contention could requeue indefinitely. | Allow three automatic retries for a stage or for a Build without a newly completed task. Replayed completions do not restore the allowance. Identical measured failures and repeated quota errors pause sooner. Busy conversation retries use short exponential delays with jitter. |
| Gemini's deadline could look like an unavailable service. A missing model or local adapter error could also enter the transient retry path. | Classify deadline expiry, missing models and local programming errors at their boundaries. Keep the existing response schema, vendor HTTP fallback and credential safeguards. |
| The progress stream dropped Build retry, reclaim and Stop events. | Subscribe to those events and close the stream on a recorded business decision, which refreshes lifecycle data without waiting for the next poll. |
| A timeout drained active sessions but left pool disposal outside the shutdown deadline. | Apply the configured timeout to the whole drain and disposal operation, and to cleanup after partial startup. A blocked-disposal fixture stayed pending past 0.5 seconds before the fix. With the fix, a 0.01-second deadline returns a timeout, preserves the engine in a failed state and allows cleanup to be retried. |
| An approval could read SQLAlchemy’s cached version after acquiring the project and conversation row locks. | Refresh their state with the locking query in the Context, data-design and shared artifact decision paths. The test that switches a working version before lock acquisition now requires a conflict. |
| Historical synthetic-data preview used the current version’s ER design. | Use the conversation version’s approved schema for preview and reject writes to a historical version. |
| The database could commit metadata but lose the commit acknowledgement. Cleanup would then delete bytes that committed metadata referenced. | Check the durable object owner after rollback before purging staged bytes. Keep bytes when ownership is uncertain and preserve executions already committed as succeeded. Tests simulate both a committed transaction with lost acknowledgement and an ordinary failed write. |
| A pytest substring filter could run a later task’s failing test when selecting the current task’s shorter case name. | Use exact collected case names for the built-in pytest profiles. The reproduced subset shrank from two executed cases to the single requested case. Full regression still runs both, custom selectors retain their configured behavior, and a deliberate defect still fails the selected HTTP case. |

## Resource and architecture findings

The audit found no unused frontend production dependency among the direct imports checked. Backend Ruff undefined-name and unused-import checks passed. No dependency was removed. The cleanup consolidated repeated cancellation code, flattened a source-repair condition and removed the unreferenced development toggle and its unused write and listener paths. The existing development-only testing preference still reads the same storage key.

The Build retry limit counts durable attempts since real task completion. It does not cap the number of implementation tasks. The explicit quota and identical-candidate rules may pause sooner. Neither timing nor model-token savings were measured against a live provider. The isolated frontend asset compilation reported a 217 kB gzip entry chunk and a 653 kB gzip Monaco API chunk. The editor is loaded when requested. No bundle restructuring was undertaken without a measured user-facing bottleneck.

The generated-artifact store and GitHub remain separate systems. Version checks, row locks, immutable object identities, delivery receipts and explicit retries constrain known races. These tests do not establish exactly-once external delivery under every infrastructure failure. Worker lease deadlines use the existing host clocks. Multi-host clock skew, a real database outage during an external merge, and sustained provider load remain outside the exercised environment.

The requested `code-simplifier`, `write-maintainable-code` and `thermobot` names were not present in the installed catalog. The local Code Simplification and Ponytail Audit skills guided the behavior-preserving pass and repo inventory. Systematic Debugging guided the reproduced failures.

## Changed modules

- Durable execution, cancellation and retry policy in `backend/core/v1/services/agents/jobs/`.
- Provider timeout and error classification in `backend/core/v1/integrations/gemini/provider.py`.
- Scoped native test collection and structured repair in `backend/core/v1/services/build/profile_harness.py` and `structured_generation.py`.
- Approval refresh under locks in the Context, data-design and shared lifecycle controllers.
- Version-bound uploads in `backend/core/v1/services/delivery_stages/upload.py`.
- Commit recovery in source storage, the generated-artifact store and lifecycle execution/evidence services.
- Shutdown timeouts in `backend/utils/v1/connections/manager.py`.
- Worker progress handling in `frontend/src/features/context/runProgress.js` and `useRunProgress.js`, and the local testing preference in `frontend/src/hooks/useDevMode.js`.

Tests were updated or extended at the same boundaries. The generated lead-nurturing repository was outside this change.

## Build recovery follow-up

- A recovery pointer can refer to an empty draft if the worker stops before its first edit. Recovery now looks for usable saved source in that case, and skips unreadable optional pointers. Exact checkpoints preserve their original tool journal. The historical checkpoint keys still support resuming saved work.
- Git task recovery and handover now compare merge identity and source fingerprints consistently. A missing merge ID or conflicting source digest cannot satisfy the receipt check. Older receipts can still use the digest on the delivery record to establish ancestry. Handover requires source-bound test evidence.
- The Build task loop now serializes each candidate once and reuses verified bytes and parsed data within that run. It checks the latest database record before each reuse. A different storage version or checksum forces a fresh integrity check. The existing write transaction still rejects a concurrent change to the latest artifact.
- Lifecycle summaries now rank artifact revisions with the same SQL window function already used by data-design evidence. The project version and deterministic revision tie-breaker still apply. The database model uses SQLAlchemy's bundled PostgreSQL UUID type directly, with the existing fallback type for SQLite and other dialects. Removed a worker exception handler that only re-raised `CancelledError`.
- Installed `absolute-simplify`, `absolute-prune`, `absolute-debt` and `absolute-deflake` for Codex in the workspace. The lock file records their source commit. The focused dead-code scan found no unused private service functions requiring removal, and Ruff and ESLint passed without suppressions added.

## Validation

- Baseline backend regression ran 1,466 tests with 50 opt-in skips. The final backend regression ran 1,475 tests in 258.728 seconds, with 1,425 passing, 50 skipped and zero failures. The first combined run exposed a Final Testing worker fixture that did not model a claimed lease. The updated fixture passed both alone and in the final regression.
- Focused lifecycle regression passed 93 tests, including stale approval, historical preview and uncertain commit reproductions. Authentication, uploads, artifact validation and simulated Git delivery were exercised.
- The standalone worker and final-testing regression passed 56 tests. Worker and lifecycle tests exercised expired leases, cancellation during completion, bounded retries, persisted approval authority and Final Testing. The combined run includes the additional case proving that replayed task completion does not reset the retry allowance.
- Three disposable native runner checks verified exact case selection and deliberate failure detection. A separate four-workspace Docker test passed with distinct project files and state. No live AIAE project was used.
- Frontend validation passed 72 unit tests and all 11 Chromium workflow fixtures using intercepted responses, including upload through handover, retry status, version history and approvals. Frontend lint and the isolated asset compilation passed.
- Backend Ruff and diff whitespace checks passed.
- The Build recovery follow-up ran 1,478 backend tests, with 1,428 passing, 50 opt-in skips and zero failures. The subsequent SQLAlchemy cleanup passed 35 focused database tests with the deprecated query warning treated as an error. PostgreSQL and SQLite UUID types compiled to the expected database types, and the worker still propagated task cancellation after its redundant handler was removed.
- All 53 focused checkpoint, task and build-efficiency tests passed in each of 20 shuffled runs. In a persisted three-task workflow fixture, newly saved candidate files were reused without storage reads during the initial run. The frontend unit suite and lint passed again after the skills installation.

The live Test 567 run remains cancelled with zero queued or running project jobs. No saved project was resumed, no model API was called by these tests and no Git branch was updated. A new live end-to-end Japan run and its handover remain unverified by this audit. Test fixtures inject failures around database acknowledgements and connection shutdown. No production database was interrupted.

## Backend review with the Absolute skills

- The backend scan covered 649 Python modules. It checked unused imports and definitions, unreachable statements, format and lint directives, and direct and indirect dependency usage. `email-validator` supports Pydantic email fields, `python-multipart` supports FastAPI uploads and `uvicorn` starts the API. The SQLAlchemy execution listener is registered through a decorator. These stay in use. The README's Azure extra command referred to a dependency group absent from the project and was removed.
- Stop could mark a newly claimed run as cancelled from a pre-lock SQLAlchemy snapshot. The API and worker now use one refreshed row lock for cancellation, progress and completion. The regression advances the row after the first visibility read and verifies the worker's lease stays owned while cancellation is requested.
- An idle event stream now cancels and drains its producer when the browser disconnects. If the producer already failed while the stream was suspended on a keepalive, cleanup retrieves that failure. Prepared streams close the underlying update iterator and release the workflow lock even if closing the event iterator fails. All three cases failed before the fixes. The keepalive test now releases the simulated workload after seeing the keepalive, which avoids relying on two timers firing in order.
- Ruff lint and format checks passed across the backend. Five files needed formatter-only changes, and their Python syntax trees matched before and after formatting. The final stream cleanup passed 50 focused lifecycle, worker and workflow tests. All 62 focused tests passed in each of 20 runs with shuffled case order and different Python hash seeds.
- The full isolated regression completed with 1,431 passing tests, 50 opt-in skips and zero failures. The final stream resource cleanup was added during that run and verified in the focused suite above. No live Build ran.
