# Evidence-driven delivery lifecycle

The backend lifecycle follows the prototype order:

Context → Requirements → Data Design → Solution Design → Test Cases → Interactive
Prototype → Synthetic Test Data → Implementation Plan → Build → Application Testing
& Handover.

Architecture and synthetic rows are model-generated from the exact approved project
artifacts. There is no hardcoded lead-management schema, fixed cloud topology or canned
CRUD implementation. Python validates references, types, key constraints, artifact hashes,
authority and execution results. These checks do not generate business behavior.

## Review and revision

Understanding now pauses for `decide_understanding` before the Context Package is drafted.
`request_changes` records feedback; `revise_understanding` creates a new source-bound
revision. Historical decisions remain immutable. Other generated artifacts follow the same
exact-version review pattern. Backend role enforcement remains enabled; the static demo's
"anyone can approve" behavior does not authorize production decisions.

Submit commands to `POST /api/v1/systems/{id}/agent-runs`, poll the returned run, or replay
its events. The agent-stream transport accepts the same actions.

| Deliverable | Generate | Request changes / approve | Revise |
| --- | --- | --- | --- |
| Infrastructure + AI architecture | `start_architecture` | `decide_architecture` | `revise_architecture` |
| Test cases | `start_test_cases` | `decide_test_cases` | `revise_test_cases` |
| ER-based test dataset | `start_synthetic_data` | `decide_synthetic_data` | `revise_synthetic_data` |
| Final regression evidence | `start_final_tests` | `decide_final_tests` | Run a new `start_final_tests` |

Decision commands need `conversation_id`, the current `artifact_id`, `decision` (`approve`
or `request_changes`), and a nonempty `comment` for changes. A decision never approves an
older artifact or changed inputs. Approval of a plan advances to Build; prototype approval
advances to Synthetic Test Data.

`GET /systems/{id}/architectures` and `/synthetic-data` list saved revisions and role
reviews. Add `/{artifact_id}` to read the integrity-checked structured bundle. Architecture
contains connected `infrastructure` and `ai` views, requirement coverage, evidence,
decisions and unresolved inputs. When AI is not part of the application scope, the AI view
must state that boundary rather than invent runtime agents.

## Generate or use existing test data

Generation consumes approved requirements, ER design, test cases, architecture and
prototype. The model selects realistic table sizes: generally 40–50 main business rows and
3–5 identity/reference rows, with an explicit rationale rather than fixed table names.

`POST /systems/{id}/synthetic-data/import` accepts multipart `conversation_id`, optional
`entity_id`, and `file` (`.xlsx`, `.csv` or `.json`). Preview is the default (`save=false`).
Excel sheets use exact ER entity IDs or names; JSON supports a table map or the complete
dataset contract. A CSV names its table through `entity_id`. For a complete multi-table CSV
import, send repeated `files` parts named `<ER-entity-id>.csv` or `<ER-table-name>.csv`.
The combined limit is 20 MB; expanded Excel content is limited to 50 MB.

Preview returns original values and table/field/row errors. Saving requires complete table
and column coverage, valid storage types, required values, unique keys and valid foreign
keys. One-to-one links must be unique. Logical many-to-many edges need an approved
explicit junction entity and its key relationships before executable rows can be
validated; the importer never invents a table. No missing table or value is silently
generated. `origin` and SHA-256 provenance
separate uploaded from generated data. Saving queues adoption of that exact dataset into
its review gate and returns `run_id`; this step makes no model request.

## Build and final regression

`AIAE_BUILD_PARALLEL_TASKS` (default 3, range 1–8) bounds independent build candidates.
The initial scaffold runs first. Tasks whose dependencies have passed can then generate
from the same immutable tested baseline in separate workspaces. Persistence and Git merges
remain serialized. Disjoint changes are integrated and checked again against the cumulative
frozen tests. Conflicts trigger model regeneration against the current head; a failed task
or blocked merge stops downstream delivery. Stopping a run cancels unpublished candidates.

After Build approval and required Git delivery, final regression automatically reruns the
complete frozen baseline in a new Docker workspace. It does not regenerate tests or repair
application code. Git-free execution requires the existing explicit local policy setting;
Git-backed regression verifies the pinned live `development` source before and after the
run. Missing, skipped and failed native cases never become passes. Failed reports remain
readable and receive no approval requests.

`GET /systems/{id}/final-tests` lists runs; `/{artifact_id}` includes every original case
status, source hash, actual reports, separate pass/fail/skipped/not-run counts and elapsed
time. Skips retain their native reason. The automated pass rate uses the complete case
count, so unexecuted cases do not inflate it.

QA approval of passing final evidence is required for `/builds/{artifact_id}/handover.zip`.
The pack contains source, historical task evidence, frozen tests, final regression,
requirements and design documents, the prototype, workflow metrics and a business UAT sheet.
Original source documents and Understanding are included when their Context generation
lineage is available and still valid; unrelated or held uploads are never swept into the pack.
`/builds/{artifact_id}/handover-preview` lists entries; `?path=<exact-entry>` returns inert
text (up to 2 MB) through the same approval boundary. HTML is returned as JSON text and
must be rendered only in a sandbox. Business UAT remains unexecuted until a business tester
records its result.

## Measurements

`GET /systems/{id}/workflow-metrics` returns project-version stage aggregates and individual
observations: stage/step, logical invocation number, status, latency, tokens, prompt/model
identifiers, artifact revisions and human request-change decisions. Durable run events
preserve observations when a worker cannot flush its request journal. No prompt, source
content or credential is included in these observations.

Logical invocation counts include generation, review and repair requests. They are not
provider-internal transport retry counts. Summed call latency can overlap during parallel
work. Review coverage measures the model review's evidence accounting. Native test pass
rates measure executed cases. Neither is business accuracy: `accuracy` stays null with
`accuracy_basis=not_measured` unless independently labeled evidence exists.

## Verification

Run migrations and backend tests against a separate disposable PostgreSQL database.
The test suite includes Understanding changes, architecture revisions, auth/CRUD-shaped
ER data, CSV/Excel/JSON imports, parallel task integration, final pass/fail evidence,
authorization boundaries and handover preview. `scripts.evaluate_authentication` exercises
real production prompts and Docker checks using a synthetic auth + product CRUD brief;
it records generation metrics and artifacts without claiming human lifecycle approval.
Its final step reruns the frozen tests in a fresh container without model repairs.
Resume a saved successful build with `--from-stage final_tests`. The output contains
`generation-report.json`, an inert `evaluation-report.html` companion and
`final-test-report.json` with the original case identities and actual diagnostics.
