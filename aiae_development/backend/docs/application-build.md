# Application Build

The Build lifecycle now consumes the latest approved requirements, Context Package,
data mapping, flow, ER model, infrastructure/AI architecture, test cases, HTML prototype,
synthetic test data and implementation plan.
Their exact artifact/object IDs and hashes must match across the plan and prototype.
Unapproved, stale or blocked inputs stop generation.

Before selecting tools, a model and independent reviewer classify unresolved notes.
Only cited engineering choices and explicit scope exclusions can proceed. Actual
blocked tasks or missing business decisions remain blockers. The saved readiness
assessment records the choice and exact approved evidence references.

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
Images resolve to immutable IDs for each run. Task delivery to a connected GitHub
repository is required by default (`AIAE_BUILD_TASK_DELIVERY_REQUIRED=true`). A
local-only evaluation must explicitly set that flag to `false`; it cannot claim a
merged task delivery.

Use a database migrated with `uv run alembic upgrade head` and the existing durable
agent worker. Before starting a production API or worker, run
`uv run python -m scripts.setup_checkpointer` with the migration role. Set
`APP_ENVIRONMENT=production` for serving processes. Their database role must not be
a superuser, have `BYPASSRLS`, or own RLS tables without `FORCE ROW LEVEL SECURITY`;
startup checks this and requires exactly one workspace row, active and matching the
configured `AIAE_WORKSPACE_KEY`, in its regional database. Development still prepares
checkpoint tables automatically.
`/health-check` reports process liveness; `/ready-check` checks the API's database
connection and graph initialization. Neither endpoint proves that the separate agent
worker, model provider, artifact storage, or GitHub installation is healthy. Monitor
those services independently and verify a queued run progresses before release. Run
integration tests against a separate
temporary database migrated to the current schema.

## UI and API

After the implementation plan is approved, start Build using the agent command below.
The static prototype demonstrates the Build UI; it is not a live integration with these
backend endpoints. API responses expose source, task links, actual test logs, repair
attempts, code review and exact-version approval decisions for frontend integration.

Submit through `POST /api/v1/systems/{system_id}/agent-runs`:

```json
{"action":"start_build","view_key":"build"}
```

The existing polling, event replay, idempotency and cancellation endpoints apply.
The synchronous agent-stream transport accepts the same actions. Follow-up commands:

```json
{"action":"decide_build","conversation_id":"<uuid>","artifact_id":"<uuid>","decision":"approve"}
{"action":"decide_build","conversation_id":"<uuid>","artifact_id":"<uuid>","decision":"request_changes","comment":"Describe the needed correction"}
{"action":"revise_build","conversation_id":"<uuid>","comment":"Measured failure and required correction"}
```

Technical Owner and QA Lead must both approve the exact passing candidate before
advancement to Application Testing & Handover. Failed checks or unresolved code review create no approval requests.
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
retained. If a control passes, a separate model reviews whether unchanged production
guards preserve the targeted behavior. Equivalence requires exact quotations present
in both baseline and mutant. Only evidenced equivalence permits one redesign against
the same original test IDs; unknown outcomes and real coverage gaps remain blocked.
The review cannot qualify a build: the redesigned control must produce an actual
mapped assertion failure. Design requests contain production source, frozen assertions
and the approved requirement/test baselines, excluding unrelated preview and data-design
content. A ready code-review verdict with medium/high findings also remains blocked.

If an acceptance test itself is defective, keep the frozen suite and its failures.
Correct it as an explicit, independently reviewed QA revision with before/after hashes
and unchanged baseline identities. Application repair has no access to change QA.
Report any assisted QA correction separately from automatic application repair.

`AIAE_BUILD_QA_REPAIR_ENABLED` defaults to false. When an operator enables it, a stopped
candidate with an exact verification diagnosis can receive a separate model-generated
QA revision on the next build. Only diagnosed test-file bytes can change; contract,
case names, TC/REQ ownership and baseline expectations remain fixed. Independent review
must accept the revision before a fresh complete run. Previous artifacts retain the old
test bytes; `verification_revisions` records before/after hashes, changed paths and
explanation. The chain permits at most `AIAE_BUILD_QA_REPAIR_LIMIT` such corrections
(default 3, configured separately from source repair). Application
repair cannot invoke or modify this separate stage. An unchanged failing result is
never an improvement.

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
uses `build-v10`. Existing-repository Git changes remain in the separate code-change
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

## Results, feedback and handover

QA requests retain complete requirements and the approved screen contract while
excluding duplicated implementation plans and prototype simulation code. Native
partitions receive only their assigned original cases and the same frozen public
contract. The combined suite still covers the exact complete baseline.
Profiles may constrain protected QA files with `verification_file_globs`; application
source and developer deliverables cannot enter the configured test-only layout.
Developer tests remain application-owned repairable source. Frozen acceptance tests
remain independent and unchanged during application repair.

Independent browser QA can reopen the newest approved prototype before Build approval
through `POST /systems/{system_id}/prototypes/{artifact_id}/reopen` with a concrete
`comment`. A Technical Owner or workspace administrator must initiate this correction.
It creates a revision conversation and retains earlier approvals and evidence. The
new prototype requires fresh approval before another build; active builds block reopening.

`generation_feedback` records each checked candidate hash, rejection, comparable
blocking-finding count and whether that count decreased after a changed candidate.
A revision attempt is not automatically an improvement. Early failures also retain
model timing and feedback under the build root's `telemetry` folder.

`GET /systems/{system_id}/builds/{artifact_id}/handover.zip` exports the newest fully
approved candidate, frozen QA, execution evidence and UAT CSV. Automated pass percentage
uses every original TC as its denominator; missing or skipped cases do not pass.
This is a measured case pass rate, not universal accuracy. Business UAT stays `not_run`
until a business tester records their own result and sign-off. Stage timings are saved
separately from model-call counts and source repair attempts.

`uat-sheet.csv` contains only business workflows and user-visible acceptance outcomes,
with original test and requirement IDs. Developer, API, storage/security, code quality,
infrastructure and Git checks stay in `qa/automated-test-results.csv` and the complete
QA evidence. Business UAT has no automated pass column and always starts `not_run`.
The test-case agent records business/technical audience and business workflow in new
approved baselines. Older baselines use the `business_uat_scope.md` prompt once per
baseline/prompt hash; classification and any business-only view of a mixed case are
included in `qa/uat-scope.json`. No fixed domain, test-ID list or keyword filter selects
future UAT cases; the full original baseline remains intact.


## Task-wise delivery

Build executes dependency-ready tasks from the approved plan. Each task retains its own immutable source and test evidence, runs its acceptance cases plus completed-task regression, passes code review, and merges a feature PR into `development` before the next task starts. Branches use `feature/task-<id>-<description>-<artifact-prefix>`; commits use Conventional Commit subjects and artifact, task, requirement and source-hash trailers. A failed check or blocked merge stops the series. Restarting reuses saved checked tasks and GitHub receipts. The final build runs the full native acceptance baseline, requests Technical Owner and QA Lead approval, and aggregates task PR receipts for handover; it does not create a second combined PR. Business UAT remains a separate human activity.

Set `AIAE_BUILD_TASK_EXECUTION_ENABLED=true`, `AIAE_BUILD_TASK_DELIVERY_REQUIRED=true` and `GITHUB_AUTO_DELIVERY=true` with a project-bound repository connection. Explicit Git-free evaluation can set task delivery required to false; it produces no merged-delivery claim. Partial task artifacts are available through `/build-tasks`, separately from final `/builds`.

The `docs/runtime-profiles/react-fastapi.json` profile provisions React/TypeScript and FastAPI in separate frontend/backend directories. Operator-owned manifests and genuine lockfiles come from the pinned worker image, avoiding model-invented dependency integrity data. Formatting runs before source hashing. Actual Ruff, mypy, TypeScript, ESLint, Vite, pytest, Vitest and HTTP/Chromium checks determine pass/fail. Stack selection and application implementation remain prompt-driven within the provisioned runtime.

Build generation can use `GEMINI_BUILD_MODEL` independently of the general lifecycle model. `GEMINI_REVIEW_MODEL` selects the review model. Blank values retain the general model. The application coder receives the public verification contract and case obligations; protected acceptance implementations remain with the independent QA role. Structural repairs can replace an existing file explicitly, while all managed manifests and frozen QA remain protected.

Multi-file structured responses use `GEMINI_BUILD_MAX_OUTPUT_TOKENS` (default 65536; configure within the selected model capability). Invalid JSON diagnostics record finish reasons and token counts without generated source values. This is an output ceiling, not a guarantee that every request uses that many tokens.

Repairs retain approved screen/design guidance without resending prototype simulation
code. Passing-check reviews receive command records, executed case identities and
evidence hashes; complete XML and logs remain in the QA export. Diagnosed test repairs
receive their execution evidence once. Identical rejected output and diagnostics stop
structural retries early. A pre-test source lint/type/build failure may receive one
model-authored ownership diagnosis and optional source patch, followed by the unchanged
real checks. Ambiguous native failures retain separate diagnosis and protected QA review.

Corrective review uses `build_correction_review.md`, original feedback and exact current
source instead of previous verdicts or passing counts. The controller validates every
catalog identity and source quote; this establishes citation integrity, not semantic
infallibility. `GEMINI_ROUTING_THINKING_LEVEL` controls bounded task selection and
correction extraction separately from coding and critical review. Its default is low;
critical review retains `GEMINI_REVIEW_THINKING_LEVEL`.

## Model-driven coding tools

Configured runtime builds use `AIAE_BUILD_AGENT_ENABLED=true` by default. The coding
agent requests numbered source reads, literal searches, anchored patches, new files
and provisioned developer-command indices through `build_coding_tools.md`. It receives
an inventory and compact model-written task memory instead of every source file on
every round. Complete requirements, task scope and the public verification contract
remain available. Recent tool observations are bounded; truncation is explicit.

One non-root Docker workspace survives developer-check iterations, preserving its
environment and installed dependencies. Source stays host-authoritative: command-side
changes to tracked files are rejected. Changed dependency manifests require explicit
install commands selected by the agent. Dependency networking follows the runtime
policy and is detached after initial setup. Arbitrary host commands and protected
acceptance implementation are not available to this agent.

`AIAE_BUILD_AGENT_TURNS` and `AIAE_BUILD_AGENT_SECONDS` bound each coding window.
`AIAE_BUILD_AGENT_WINDOWS` (default 3) renews a window automatically when it saved
new observations. The total turn ceiling persists across retries of the same coding
attempt; a window without progress stops instead. Accepted source and tool
observations are checkpointed after each action, and changing these limits does not
change the task checkpoint identity. Model-written memory and recent observations
resume from the task journal. Repeated unchanged actions stop early.
`finish` requires real successful developer-command observations on the current source,
not a model's assertion. This is preflight feedback, not an acceptance pass: the full
native checks, independent review, controlled-fault gate and existing task PR/approval
rules still execute in separate workers. Timeouts, cancellation and completed builds
remove the coding container. A process crash may leave a container until its bounded
idle lifetime; source recovery does not depend on that container remaining alive.

The explicitly enabled built-in compatibility runtime retains its older folder-check
path. Setting `AIAE_BUILD_AGENT_ENABLED=false` also retains that path for regression
comparisons. This does not claim language support beyond installed runtime profiles,
production throughput, or parity with other coding products. Existing repository
code-run authorization and patch journals remain a separate service boundary.

`coding_observations` in QA exports records actual source identities, requested tools,
bounded output, exit/timeout results and command-log hashes. Tool preflight results do
not replace native JUnit evidence. Task-series stage timings are summed across its
scheduled tasks; invocation latency describes the current series invocation separately
from the retained cumulative task latency.

## Coding-loop evidence and latency

The default lifecycle model is `gemini-3.6-flash`. All model choices remain configurable;
an existing environment override takes precedence. The evaluation observed repeated
malformed prototype repairs with the lighter model, so the stronger default is a
quality choice, not a claim that every workload has lower model latency.

The coding loop requires every configured developer lint/type/build/test command to
pass against the current source hash before finishing. Targeted checks remain useful
while repairing, but a source edit invalidates older check results. Independent
acceptance, code review and task delivery still run after that gate.

For runtime profiles that explicitly allow project commands, the coding agent can
also choose up to four diagnostic commands per turn from the operator's allowed
executables. These run inside the same isolated workspace after setup, with networking
detached. A failed diagnostic returns its exit status and output to the next turn;
ordinary failures retain the prepared workspace for repair. Diagnostics cannot run
setup, install or acceptance commands and do not count toward the required finish
checks.

Each coding observation retains the model rationale, model latency, complete turn
latency, exact source hash and actual command outcomes. Repeating the same action on
the same source with the same outcome three times stops the loop; changing timestamps
or durations in logs does not count as progress. Already normalized source reuses its
formatter result instead of launching another unchanged formatter container.

`GEMINI_REQUEST_TIMEOUT_SECONDS` bounds each complete model request, including cache
work and internal SDK retries (default 300 seconds). The coding-loop deadline and
operator command deadlines remain separate bounds. Timeout/cancellation never counts
as a successful check. Provider-request counts are logical calls; hidden wire retries
are not reported as separately observed model calls.

Context-package quality repairs use model-selected anchored statement edits, retain
unaffected statements, validate citations and classifications, and run a complete
independent review again. An edit count is not an accuracy measurement.

## Connected repository builds

When task delivery is connected, the main Build path reads the bound development
commit before its first task. It verifies the complete tree and every Git blob,
checks that development stayed pinned, and supplies existing source to the same
read/search/patch/check coding loop. Existing behavior is preserved; previously
implemented features are not new pending-task work. Delivery still rejects an
untested file or a changed base. The bundle records the imported commit and source hash.

This bounded path supports at most 80 regular UTF-8 files and 1.5 MB total source,
matching current Build contracts. Sensitive paths/content, symlinks, submodules,
binary files, partial trees and unsupported size budgets stop before generation.
This does not claim large-repository support or enable the separate trusted-worker
code-run pilot in production. No repository reset or force push is needed.

Developer containers now use Docker auto-removal as well as explicit cleanup.
If a worker is abruptly lost, the independent one-hour container lifetime ends the
sandbox and Docker reclaims it. This is bounded cleanup, not immediate crash recovery;
resumable source/journals remain on worker storage. Four simultaneous isolated-workspace
checks exercise separation, not a full concurrent-project throughput/SLO benchmark.

`delivery.handover` evidence is issued only after the actual handover ZIP exists.
The controller verifies exact source bytes, executable flags, passing QA/source hashes,
merged delivery identity and business-only UAT rows before qualifying those cases.
A Git merge alone cannot satisfy a handover case. Business UAT remains `not_run`.

Prototype retries retain the original approved context and only the latest rejected
candidate and correction. Earlier failed HTML is not repeatedly appended to subsequent
requests; reviewed drafts remain reusable only under their exact cache identity.

## QA feedback after delivery

`POST /api/v1/systems/{system_id}/builds/{artifact_id}/reopen` accepts a concrete
QA `comment` from a Technical Owner or workspace administrator while the system is
in Test. It verifies the newest approved artifact and current version, refuses an
active Build execution, and creates an audited Build conversation. Historical
approvals and Git receipts remain unchanged. The old handover is no longer current.

Start Build in the returned conversation. Model-selected task revisions reuse the
frozen acceptance suite, deliver fixes through development PRs, and require fresh
Technical Owner and QA Lead approvals before exporting another handover. Prototype
and Build return paths share this governance logic; later release stages require
their own version/change process.

Business UAT exports review a business-readable scenario, steps and expected result
even when the original test already has an approved audience classification. Mixed
technical assertions remain in complete QA evidence. The projection is cached for
unchanged evidence; business execution always remains `not_run`.

See [delivery lifecycle and measurements](lifecycle-delivery-stages.md) for the current
stage order, parallel task integration, final regression and handover approval contract.
