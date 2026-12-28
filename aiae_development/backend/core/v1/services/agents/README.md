# Agent execution and recovery

The worker advances one durable workflow at a time per conversation. A stage can
run independent checks and drafts together. One owner reconciles their results
before the workflow advances. The application controls transitions and approvals.

## From command to result

```text
API request → check access, version and idempotency → PostgreSQL queue
    → claim with renewable lease → recheck authority → lock conversation
    → read checkpoint → execute the eligible node
          ├─ validate inputs and retrieve matching work
          ├─ schedule independent calls within the available slots
          ├─ reconcile results, validate and repair affected items
          └─ save the artifact or pause for a decision
    → advance the checkpoint against its expected predecessor
    → publish progress, waiting or completion events
```

The native controller saves the next step before emitting its transition.
Progress and model observations also stream during execution. A disconnected
browser can replay the durable event sequence. A replacement worker can recover
a saved gate even if the previous worker never delivered its public event.
An interrupted provider call can still incur cost if its response was lost.

## What runs together

| Stage | Work that can overlap | Condition for proceeding |
| --- | --- | --- |
| Intake and clarification | Independent evidence chunks and document processing | Validate citations, resolve required questions and retain the selected source identities. |
| Context package | Source coverage and an additional permission check when eligible | Merge findings, validate evidence, then verify local corrections and linked rules or repeat full review when scope is uncertain. |
| Requirements | Plan review and story writing on eligible settled plans | Match each writer's complete inputs to the reviewed plan. Cancel obsolete writers, reconcile dependencies and validate the assembled baseline. |
| Data design | Each adjacent pair of sections or documents can merge while slower inputs are being read. Mapping groups and model or flow checks can run independently within each step. | Keep the original merge order, require all named fields and validate the combined inventory. |
| Solution architecture | Independent review dimensions | Recheck related elements and enforce cross-component constraints. |
| Test cases | Independent case groups and disjoint repairs | Check scenario ownership, IDs, coverage and links across groups. |
| Prototype | Prepare the browser image during inventory review once the proposed screens and links pass local checks. Screen checks and optional preparation of synthetic data and planning outcomes can also overlap. | Wait for the required browser before writing HTML. Verify the combined application. Prepared drafts remain private until their stage is eligible. |
| Synthetic data and planning | Independent fixture groups. Review updated tasks alongside the dependency graph and test assignments in a shared queue. | Recheck named records, coverage, approved dependencies and shared writes. Collect both local and cross-task findings before repair. |
| Build | Eligible tasks with disjoint writes, later test preparation, source review and isolated verifiers | Check the integrated source. An early review cannot authorize delivery. |
| Delivery, final tests and handover | Independent evidence reads and handover sections | Respect delivery configuration, final test evidence and required decisions. External actions require their own recovery path. |

New native workflows use the routes in [graph/definition.py](graph/definition.py).
Previously assigned legacy workflows keep their existing executor. Each configured
review gate still applies. Work prepared ahead of a decision stays provisional.

Requirements routes saved clarification answers to their affected stories.
When no answers were supplied, the planner clears stray answer links and logs
the affected story count. Requirement IDs, source citations and unresolved
decisions remain subject to their normal checks. With saved answers, missing,
unknown or duplicate bindings still fail validation.

After parallel drafting, Requirements checks internal story prerequisites.
Each of the three available repair attempts sees the current graph and the
remaining conflicts. A malformed or out-of-scope edit, or a new loop through
a settled story, is rejected as a unit. Valid partial edits stay in memory.
Only a complete, acyclic set of edits is checkpointed and revalidated on
replay. External prerequisites and story content are preserved. The assembled
baseline must still pass independent evidence review before owner approval.

Data Sources checks each approved requirement against cited catalog evidence.
Multiple requirements can reuse one source. A non-data reason belongs only to
its named requirement. An unlocated missing verdict goes back to the independent
reviewer with the same evidence and catalog before the writer edits anything.
The bounded coverage patch keeps other verdicts, findings and decisions intact.
Unresolved gaps still block publication. Empty or unchanged source and mapping
edits receive stage-specific feedback and cannot pass as corrections.

For deferred uploads, Context measures the extracted text, including PDF pages,
against the combined input limit before requesting summaries. If the complete
text fits, clarification can pass it directly to the package node in the same
invocation. The package node rechecks access and compares the current selection,
version, metadata, checksums and byte limit. A mismatch triggers fresh preparation.
This handoff stays in request memory. Stage-specific summaries remain separate.

## Recovery boundaries

| Event | Worker behavior |
| --- | --- |
| Lost worker on an eligible native start, revision or answer submission | Reauthorize and compare the command, project, actor, version and applicable inputs. Resume a recorded successor or replay the saved gate. Reject an incompatible head. |
| Concurrent identical model requests | Share the in-flight request inside the same node and recovery scope. Isolate mutable outputs and charge the first surviving reader once. |
| Temporary provider failure during parallel work | Allow one local recovery for an unavailable service with active or successful peers. A timeout needs an overlapping successful peer and no explicit request timeout. Wait outside the execution slots and re-enter normal admission. |
| Quota, authentication or rejected output | No extra immediate transport retry. Stage validation, repair and durable retry policies still apply. Recovery calls cannot recursively invoke the same local retry. |
| Provider interruption while reviewing an empty clarification batch | Save the empty first pass only on failure. The same run can reuse it if the actor, conversation, evidence and request still match. Always complete the independent review. |
| Interrupted first Requirements or Test Case review | Restore the original review settings only for an eligible, unchanged first draft with matching inputs and explicitly empty feedback. An older checkpoint without proof, a revision or a repaired draft gets strict review. |
| Interrupted citation repair | Save completed disjoint groups in the pending review. Recompute ownership, exact quotations, routes and missing IDs on resume. A pending review cannot pass by itself. |
| Interrupted Context patch review | Reconstruct the earlier candidate from the changed sections. Revalidate its exact cached review and findings without calling a model on old content. If proof is absent or inconsistent, review the current candidate in full. |
| Permission change, lost evidence, deletion or broad Context change | Require a full review. A local edit cannot approve the new policy. |
| Affected Build check fails | Complete the affected group across both verifiers before returning failures. Defer unrelated cases until a new attempt. A successful attempt needs every selected case and all required final checks. |
| Manual retry during automatic Build recovery | Reuse the active job for the same user, project, version and conversation. Preserve its backoff, retry budget and cancellation state. |
| Prototype conflict repair times out | Restore completed parallel edits only for the exact request, source and scope. Retry the conflicting merge, then consume the working checkpoint before browser checks and independent review. |
| Build source changes after review | Carry open material findings into the existing review as required outcomes. Cite current source before closing them. Preserve negative early findings even if native tests fail. |
| Build source or executor recovery | Retain negative findings as unapproved advisories and recheck them against current inputs. Discard obsolete positive review proofs. A compatible pinned native test receipt can still be reused only after all source, suite, runtime and executor checks match. |
| Acceptance-test repair changes API calls | Preserve each case's identifiable mutation call sites, including repeated local helpers. Static counts cannot prove dynamic execution or permissions, so independent review and execution remain required. |

The worker defaults to two workflow lanes plus a separate chat lane.
`GEMINI_EVIDENCE_MAX_CONCURRENCY` defaults to eight shared workflow model
slots per worker. `AIAE_BUILD_CHECK_SLOTS` defaults to four. A constrained
budget or unresolved plan disables speculative story writing. The split
verifier path requires the isolated React/FastAPI profile, its standard
selector and report format, two or more configured CPUs and at least 12
selected cases. Fault probes keep their own execution path. A passing split
attempt with two groups incurs an extra verifier launch per populated lane.
When the profile permits parallel installs and uses offline dependencies,
the two private app setups start together after import checks. Otherwise
the second waits for the primary checks phase. Both servers are removed
concurrently and cleanup completes before the attempt returns.

## Measure the work

`GET /api/v1/systems/{system_id}/workflow-metrics` reports the working version.
Use the same inputs, model, approvals and machine when comparing changes.

| Stage field | Meaning |
| --- | --- |
| `model_latency_ms` | Sum of measured call durations, including overlapping calls. |
| `model_busy_ms` | Wall time with at least one measured call active. |
| `model_parallel_ms` | Wall time with at least two measured calls active, counted once even with three or more calls. |
| `model_peak_concurrency` | Highest simultaneous call count across recorded intervals. |
| `model_queue_ms` | Sum of per-request waits before admission. |
| `model_recovery_requests` | Requests marked as recovery, including repairs and repeated inputs. |
| `model_repeated_inputs` | Requests whose same input fingerprint appeared earlier in their recovery scope. |

Timing intervals need both start and end timestamps. Missing measurements remain
unknown. For two 100 ms calls overlapping by 50 ms, summed latency is 200 ms,
busy time is 150 ms and parallel time is 50 ms. Use the run's elapsed time to
include orchestration and non-model work. Compare failures and final evidence
alongside timings.

## Package structure

The agent subsystem uses the following packages.

| Package | Responsibility |
| --- | --- |
| `runtime` | Native controller, transitions, scoped tools, compact history and provider contracts |
| `prompts` | Fixed Markdown prompts and safe prompt loading |
| `nodes` | Stage handlers that call domain services |
| `graph` | Shared route registration, native and legacy adapters, checkpoint ownership and resume |
| `workflow` | Application entry point, code commands and streamed events |
| `jobs` | Durable queue, leases, cancellation, reauthorization and replay |

## Allowed dependency direction

```text
runtime <- nodes <- graph <- workflow <- API
    ^          ^         ^
    +----------+---------+--- prompts and domain services
```

- `runtime` does not depend on graph, nodes, workflow or database models.
- `nodes` do not depend on graph or workflow.
- `graph` does not depend on workflow.
- External callers use the public interfaces in each package's `__init__.py`.
- Keep new agent Python modules at or below 200 lines.

The [architecture tests](../../../../tests/test_architecture_boundaries.py)
check dependency direction.
