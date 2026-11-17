# Application Build without Git

The Build lifecycle now consumes the latest approved requirements, Context Package,
data mapping, flow, ER model, test cases, implementation plan and HTML prototype.
Their exact artifact/object IDs and hashes must match across the plan and prototype.
Unapproved, stale or blocked inputs stop generation.

Build is stack-neutral through operator-provisioned runtime profiles. AI selects a
compatible environment from approved context and can derive project-specific commands,
manifests, working directories, test layout and conventions within its tool policy.
Native package managers install actual dependencies inside disposable storage. See
[runtime profiles](build-runtime-profiles.md) for setup, examples and current limits.
With no profile configuration, Build stops before any generation. It never silently
chooses a language. The optional fixed standard-library adapter is available only
when `AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=true`; its stack-specific contract lives in
[runtime configuration](runtime-profiles/python-stdlib.md), outside shared prompts.

For a new application, data sources may declare `origin=application_created` with
an exact, cited creation-authority quote. Explicit new data contracts can be buildable
before their stores exist; existing external sources still require verified access.
The catalog preserves missing existence until execution proves otherwise.

## Setup

Start Docker. Missing default images build automatically from `dockerfiles/`;
other toolchains need an operator-configured image recipe or preinstalled image
and `AIAE_BUILD_PROFILES_FILE`. Set `AIAE_BUILD_ENABLED=true` for
the worker and configure `AIAE_BUILD_ROOT` on persistent worker storage if needed.
Images resolve to immutable IDs for each run. No repository, Git executable, GitHub
account or source-control credentials are required.

Use a database migrated with `uv run alembic upgrade head` and the existing durable
agent worker. This change requires no new migration. Run integration tests against a separate
temporary database migrated to the current schema.

## UI and API

From an approved prototype choose **Build approved prototype**, or open
`/systems/<system-id>/application-build` in the UI. Source, task links, actual test logs,
repair attempts, code review and exact-version approval decisions are shown there.

Submit through `POST /api/v1/systems/{system_id}/agent-runs`:

```json
{"action":"start_build","view_key":"build"}
```

The existing polling, event replay, idempotency and cancellation endpoints apply.
The synchronous agent-stream transport accepts the same actions. Follow-up commands:

```json
{"action":"decide_build","conversation_id":"<uuid>","artifact_id":"<uuid>","decision":"approve"}
{"action":"decide_build","conversation_id":"<uuid>","artifact_id":"<uuid>","decision":"request_changes","comment":"Describe the needed correction"}
{"action":"revise_build","conversation_id":"<uuid>"}
```

Technical Owner and QA Lead must both approve the exact passing candidate before
advancement to Test. Failed checks or unresolved code review create no approval requests.
A revision preserves the verification contract and AI environment plan when its
approved input manifest and provisioned runtime policy are unchanged.
This is not formal MetLife UAT or acceptance.

Read `/builds`, `/builds/{artifact_id}` or download `/builds/{artifact_id}/source.zip`
under the system path. Source ZIP contains the project folder and a compact build
summary. Download `/builds/{artifact_id}/qa.zip` separately for protected verification,
execution and review evidence, the selected runtime profile, source hashes and mutation
diffs. Full source snapshots remain in the immutable saved Build artifact. Executable
wrapper/script permissions are retained in ZIP files. Once persistence succeeds, the
exact completed worker folder is removed when its source snapshots all describe the
same revision. Folders with earlier source revisions, interrupted work, resume records
and shared caches are retained. Unknown or changed folders are never automatically removed.
The existing Git-based code-change pilot is separate.

## Check and repair loop

1. Select a provisioned toolchain; derive and freeze its project-specific environment.
2. Independently generate native acceptance tests from original test IDs/requirements.
3. Generate application code and developer tests from approved evidence. Attach the
   canonical approved preview as `prototype.html` instead of regenerating that asset.
4. Set up the project's environment and install dependencies inside a non-root
   container. Only operator-authorized setup may have network access; it is detached
   before lint/type/build/test checks. CPU, memory, temporary storage, processes,
   output and total execution time are bounded. Source and protected QA remain read-only.
5. Ask the diagnosis model whether a failure belongs to application code, verification,
   environment, a transient runtime fault or an unknown cause. Only application faults
   enter source repair; transient faults allow one same-source retry. Other categories
   stop with a visible blocker, preserving tests and runtime policy. Repairs return
   exact anchored edits, new files, explicit renames/deletions and updated task-path
   metadata instead of regenerating unaffected files. The host rejects
   stale, ambiguous, missing-path and no-op edits and validates the complete assembled
   candidate. Never rewrite frozen acceptance tests. Keep only the latest candidate
   and diagnostics in repair history; retain all attempts in the evidence bundle.
6. Independently review passing code for behaviour, UI injection, validation and scope;
   repair material findings within the same bounded attempt limit.
7. Run bounded model-designed negative controls against disposable source copies.
   Keep original test bytes and select the target test files plus shared fixtures.
   These targeted runs are marked negative controls and cannot qualify baseline code.
   A negative-control run continues acceptance after developer-test failures so a
   developer failure cannot masquerade as acceptance sensitivity. Normal builds still
   stop at the first failed command. Every baseline acceptance case remains mandatory.
   The original mapped acceptance test must actually report an assertion failure;
   syntax/collection errors, timeouts and developer-only failures prove nothing.
   An undetected or inconclusive control stops qualification for QA review; it never
   authorizes weakening tests or altering the baseline application.
8. Save passing or stopped candidates and every check/review outcome. Zero/skipped
   tests, timeouts and failed commands cannot pass. Cancellation removes the container.

A failing check can never become passing merely because a reviewer returns a ready
verdict. Exact original test-to-requirement ownership is checked, including complete
parsing of the rendered or compact baseline. Unparsed/duplicate cases block generation.

Completed acceptance partitions and the shared interface contract are checkpointed
individually. Source/check snapshots are saved before subsequent provider calls. An
interrupted build can resume its exact input/prompt/model/runtime checkpoint without
regenerating checked source or repeating completed checks. Workspaces are temporary
execution evidence, not approval records. Operator storage must persist the build root
to retain recovery across container replacement.

`AIAE_BUILD_VERIFICATION_PROBES` defaults to 1 (0 disables; maximum 3). Each
experiment adds one real isolated check, plus a shared model call to design the probes.
This is bounded sensitivity evidence, not exhaustive mutation coverage. Results remain
separate from application pass/fail counts. Build evidence also records phase durations
and returned/failed logical model requests; SDK wire retries and billing are not measured.
Profiles can declare `acceptance_filter_args` with `${TEST_NAMES}` and a native
`acceptance_filter_joiner`. These operator-owned arguments apply only to fault probes;
the main acceptance gate always runs its complete baseline. The supplied browser
profile uses pytest's native selector; the built-in runtime uses unittest's selector.
One inconclusive fault design may be revised from actual diagnostics, with both trials
retained. A genuinely surviving fault still stops qualification.

If an acceptance test itself is defective, keep the frozen suite and its failures.
Correct it as an explicit, independently reviewed QA revision with before/after hashes
and unchanged baseline identities. Application repair has no access to change QA.
Report any assisted QA correction separately from automatic application repair.

## Development standards

The coder and independent reviewer both load
[build_standards.md](../core/v1/services/agents/prompts/build_standards.md).
It defines environment/dependency setup, stack-specific coding conventions, focused
structure, server validation, transactions, safe output, error handling, meaningful
tests, accessible UI and requirement traceability.

Each configured profile runs its actual native tools and reads all declared JUnit
reports. Lint/type/security assurance is limited to configured and executed tools;
successful syntax checks are not full lint or type analysis. Missing or empty reports,
unexecuted acceptance cases, failed commands and skips block completion. Failures enter
the existing repair loop with real diagnostics. Dependencies never install on the host.

Downloaded projects contain stack-appropriate manifests/locks, README setup/test/run
instructions, application source and developer tests. Python venv rules belong only to
Python profiles. Virtualenvs, node_modules, databases, secrets and caches are not source
artifacts. Existing saved builds retain their original evidence; the generic workflow
uses `build-v7`. Existing-repository Git changes remain in the separate code-change
workflow; this lifecycle builds the approved application artifacts.

## Reproduce quality evaluations

```sh
AIAE_RUN_CONTAINER_TESTS=1 uv run python -m unittest tests.test_build tests.test_build_runner -v
uv run python scripts/evaluate_build.py --output /absolute/new/evaluation-folder
```

Live evaluations use the configured Gemini adapter. Fixtures cover a small consent
workflow and an inventory application. They are synthetic, not approved Japan UAT.
Each generated candidate also faces separate evaluator-written API checks; browser
checks live in the repository script `scripts/check_build_browser.cjs`.
Results on these small cases do not establish general build accuracy or production readiness.
Authentication evaluation saves call metrics and final stage artifacts by default.
Use `scripts/evaluate_authentication.py --capture-model-responses` only when full
intermediate response dumps are needed for debugging.

## Build naming and prompt boundaries

Configure the worker with `AIAE_BUILD_*` settings from `.env.sample`. The API request
contracts are in `model/api/v1/build.py`, policy in `config/v1/build_config.py`, and
the shared prompt family is `build_*.md`. Rename deployment variables to the current
names when upgrading and restart workers. Existing recorded artifacts remain unchanged.

Generation, incremental repair, runtime selection, acceptance generation/review, code
review, diagnosis and fault design use Markdown prompts. Shared prompts apply to the
requested deliverable and do not prescribe a UI, service, database or authentication.
Language-specific entrypoints, test frameworks and environment commands belong to an
explicitly selected operator runtime contract. `runtime_id` is required in model output
and execution evidence. Runtime policy and frozen acceptance tests remain host-owned.
