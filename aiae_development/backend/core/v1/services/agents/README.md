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

During an eligible clarification wait the worker can draft settled rules,
story proposals and examples in the same private request. Only an unchanged
section with supported, cited facts can supply a proposal to the planner.
Proposals have no evidentiary authority. The worker discards the draft if the
files, version, project, conversation or questions change. A worker restart
can lose this optimization. Normal generation still works without it.

For tabular acceptance evidence the model selects worksheet rows and column
names. The host resolves them against the original extraction and keeps the
exact row citations. Unresolved selections fall back to ordinary drafting.
When answers and identified examples are both present, private planning may
overlap Context review. The plan check and detailed writers wait until
approval confirms that the Context and answers still match. Rejection
cancels the pending work. When a grant is disputed, a full recheck also requires
proof that independent obligations from the former scope survived.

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
On later repairs, worksheet checks retain the approved instructions and
answers. Only affected checks receive the current findings. Cached verdicts
still have to match the projected cases and pass citation validation.

Data Sources checks each approved requirement against cited catalog evidence.
Multiple requirements can reuse one source. A non-data reason belongs only to
its named requirement. An unlocated missing verdict goes back to the independent
reviewer with the same evidence and catalog before the writer edits anything.
The bounded coverage patch keeps other verdicts, findings and decisions intact.
Unresolved gaps still block publication. Empty or unchanged source and mapping
edits receive stage-specific feedback and cannot pass as corrections.

Data Flow can group up to 24 scenarios that share routes when that reduces
calls and total evidence bytes without exceeding the original peak batch size
in bytes or estimated work. Each scenario still needs its own verdict. Graph,
state and permission checks remain separate. If the provider truncates a
larger batch, the reviewer splits it once and checks both halves. Interrupted
work resumes in groups of at most 16, with unchanged proofs revalidated.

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
| Temporary transport failure | One retry can re-enter normal admission after backoff. A confirmed network or stream failure can recover independently. An unclassified timeout needs a successful overlapping peer. Explicit request limits, a spent hard budget and visible chat text prevent local replay. |
| Isolated first response timeout | Keep the concurrency limit if the same model completed at least one request for every other slot and at least two in total during the stalled request. Additional transport failures, explicit retry delays and exhausted retries still trigger backoff. |
| Throttling | Respect the provider's retry delay. For waits over five seconds the eligible durable worker releases its lease and schedules recovery. |
| Authentication, safety or rejected output | No transport retry or fallback for these errors. Existing schema repair and review policies still apply. |
| Repeated structured request | When a stage retries the exact failed input, include the schema's field paths and validation rules. The original request still counts toward the same limits. Feedback expires on success and stays within the originating workflow, node and task. |
| Partially valid corrections | Keep unique corrections for authorized targets. Recheck ownership and evidence on the assembled artifact. Unresolved checks stay pending and block approval. |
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

## Model timeouts and provider choice

The worker streams structured replies internally. A draft still needs a terminal
success signal, local schema validation and the usual stage checks. Chat alone
can expose incremental answer text. The worker does not automatically replay
an answer after any text reaches its subscriber.

| Setting | Default | Behavior |
| --- | --- | --- |
| `AIAE_MODEL_CONNECT_SECONDS` | 10 | Limit HTTP connection setup. |
| `AIAE_MODEL_FIRST_RESPONSE_SECONDS` | 120 | Allow time for the first stream frame, including reasoning. Recent slow starts can extend this allowance up to the hard limit. |
| `AIAE_MODEL_IDLE_SECONDS` | 90 | Restart this timer on each frame. |
| `AIAE_MODEL_TIMEOUT_SECONDS` | Inherit `GEMINI_REQUEST_TIMEOUT_SECONDS` | Share one model time allowance across transport attempts for unchanged input. Explicit request and project limits take precedence when shorter. |
| `AIAE_MODEL_STAGE_SECONDS` | Empty | Optional wall-time limits by exact graph node. Measure from its first model admission and restore on worker recovery. |
| `AIAE_STAGE_RECOVERY_LIMIT` | 24 | Shared recovery calls per stage or approved build task. Zero disables automatic recovery in the metered workflow. |
| `AIAE_IDENTICAL_REQUEST_LIMIT` | 4 | Maximum dispatches with the same request identity in one recovery scope. |
| `AIAE_IDENTICAL_DEFECT_LIMIT` | 2 | Stop resending an unchanged request after this many consecutive matching defects. |
| `AIAE_CONTEXT_ATTEMPTS` | 5 | Attempts per Context Package draft loop and per review loop, including the initial pass. |
| `AIAE_CORRECTION_ATTEMPTS` | 3 | Attempts per context revision or structured build loop, including the first try. Explicit step budgets take precedence. |
| `AIAE_BENCHMARK_STAGE_SECONDS` | Empty | Native benchmark only. Map a disposable system version UUID to cumulative active seconds per stage, for example 360. Includes foreground retries and decision answer checks through Implementation Plan. Excludes human waits, ordinary chat and speculative work before joining. Change the allowance or remove the version before an intentional continuation after exhaustion. |

The estimated duration from comparable responses is a soft checkpoint.
Workflow observations record `soft_timeout_seconds`, `soft_deadline_exceeded`,
`timeout_seconds`, `first_frame_ms`, `max_frame_gap_ms`, `timeout_origin`,
`route`, `fallback` and `transport_attempt` where available. An expired projection
alone never cancels a productive call. Two interrupted attempts for the same
input and recovery scope exhaust transport recovery in that run. The worker
counts a missing completion conservatively when reclaiming a lease.
After three consecutive transport failures a workflow pauses that model for
30 seconds, then allows one probe. A provider retry delay controls the pause
when present. Cancellation, validation and manual decisions remain separate.

Gemini is the configured provider. To override the primary Gemini model ID, set
`AIAE_AGENT_PROVIDER=gemini` and `AIAE_AGENT_MODEL` to the approved model ID.

For optional Gemini fallback, configure all of `AIAE_FALLBACK_PROVIDER=gemini`,
`AIAE_FALLBACK_MODEL` and `AIAE_FALLBACK_NODES` as shown in
[the sample configuration](../../../../.env.sample). Only allow nodes whose
full prompts, history and source evidence may be processed by that model route.
A failed transport or a paused primary can select the approved fallback model.
Each attempt has its own budget reservation and observation. Direct calls outside
the metered workflow use only the primary. Leave fallback unset to keep all work
on the primary model.

## Context draft settings

The first draft groups citations for workbooks, text above
`AIAE_CONTEXT_GROUP_CHARS` (12,000 characters) or multiple documents at or
above `AIAE_CONTEXT_MULTI_GROUP_CHARS` (4,000 characters in total).
Drafting preserves the original evidence for subsequent checks.

`GEMINI_CONTEXT_COMPACT_THINKING_LEVEL` accepts `adaptive` (default), `low`
and `inherit`. It applies to eligible medium-reasoning initial drafts.
For text, the defaults allow 32,000 UTF-8 source bytes, 6,000 UTF-8 message
bytes and eight messages. Adjust `AIAE_CONTEXT_COMPACT_SOURCE_BYTES`,
`AIAE_CONTEXT_COMPACT_MESSAGE_BYTES` and `AIAE_CONTEXT_COMPACT_MESSAGES`
in the backend environment using the [sample configuration](../../../../.env.sample).
High review reasoning keeps the original draft level. Workbooks have a
separate eligibility check for a single fully indexed worksheet.

Adaptive mode starts with the configured review preference for text and low
reasoning for eligible workbooks. It compares timings for the same project
version, model, step and similar input sizes without sending a probe.
It can change levels when the alternative improves elapsed time per valid
response with equal or better validation success and no increase in known
cost per success, or when the preferred route rejected the request settings.
Recovery, revisions and high-reasoning drafts retain their requested level.

## Prototype design overrides

Include a preferred visual design in the brief or use **Request changes**
on a prototype. Choose **Appearance only** for one screen's colors, typography
and spacing. Use **This screen** for structural changes to one screen or
**Entire prototype** for a shared layout or theme. Feedback remains subject
to the approved behavior, access rules and offline preview constraints.

Place `<!--aiae:brand-->` next to the product name in the shared header.
The host embeds the same MetLife SVG as the workspace for offline use.
Set `--brand-height` between 24px and 44px to match the product's header.
When the header is hidden or missing, the preview places the mark by the
visible heading without rewriting the saved draft.

The screen planner marks monitoring views with `system_status`. Their writers
receive the status design defaults and can include the offline Heroicons
symbols. The browser checks those views at 320px in addition to 390px, 768px
and 1440px. A status field on a business record alone doesn't qualify.

## Measure the work

`GET /api/v1/systems/{system_id}/workflow-metrics` reports the working version.
Use the same inputs, model, approvals and machine when comparing changes.

The `validation_by_model` array groups completed and failed requests by stage,
model and response step. Each entry reports `schema_failures`, the fraction
`schema_failure_rate`, and `schema_failure_latency_ms` summed across those
failed calls. The duration includes model generation. Independent review
findings, truncated streams and malformed JSON have separate diagnostics.

By default, two responses that violate the same specific rules at the same field paths
on an unchanged request stop further identical dispatches in that recovery
scope. Changing evidence, allowed references or correction instructions
produces a fresh request identity. Unknown fields and generic validator
errors still require an exact repeated response to trigger this check.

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

The worker records a separate `preparation_drain` observation when it must
wait for or cancel active background work. Its elapsed time is part of the
command duration. It does not add a model request. A private Requirements
preview cancelled before approval marks its request rows with
`preparation_cancelled_before_approval`. Sum known usage once on those rows
and report missing usage separately. Checkpoints may still be reusable.

For a foreground request with an active benchmark clock the observation includes
`stage_remaining_ms`. With at least five comparable timings, `matched_requests`,
`median_request_ms` and `median_fits_stage` indicate whether the typical request
fits at admission. Forecasts cannot skip a required check or terminate a run.
Only the configured limits stop work.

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
