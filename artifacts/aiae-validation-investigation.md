# AIAE generation and validation investigation

## Findings and fixes

| Priority | Reproduction | Impact and correction |
|---|---|---|
| High | A provider response supplies a valid SDK-parsed object alongside raw JSON containing an extra property. | Previously the parsed value could bypass the check. The Gemini adapter now validates the complete visible document against the original Pydantic contract with strict types and forbidden extras, including nested objects. |
| High | An otherwise valid response has a truncation finish reason, or repeats the same JSON property with different values. | The prior path could accept partial output or silently keep the last duplicate. Both now fail before artifact creation. Streaming truncation retains the accumulated visible text as restricted evidence when available. |
| High | A signed case baseline is revalidated after an approved ER change. Its three prior case retirements disappear from reconstructed input. | Historical IDs appeared to be newly retired. The reader now restores retirement records, then checks an exact Markdown round-trip before accepting the saved suite as a candidate. The same 49 active cases and three replacements round-tripped in Test 567. |
| High | The original Japan ER required a checkpoint head for a lead that had never enrolled. A fixture generator then proposed checkpoint rows for fresh leads. | QA reopened the affected ER and downstream gates. Review now receives entity purposes and persistence rules. The approved dataset passed review with zero seeded checkpoint rows. |
| Medium | A schema has a field named `maxLength`, or a literal object default containing `maxItems`. | The transport simplifier formerly removed these data keys. Named properties, literal values and example data now survive while local validation retains all bounds. |
| Medium | A data-flow citation provides an available artifact UUID plus a canonical identifier absent from the cited text. | UUID membership previously sufficed. Standalone canonical identifier anchors in supplied textual evidence are checked against that same artifact. Free-form page and section locators still need evidence review. |
| Medium | Different review and decoding failures produced an identical notification. | Scoped execution evidence now distinguishes malformed output, schema failure, interruption, rejected review evidence and a material quality finding. A fallback is necessary for old runs without detailed evidence. |
| Medium | The environment sample labeled current prompts with older revisions. Shared evidence instructions mentioned a context-only status without naming its output type. | Sample chat, requirements and prototype revisions now match the defaults. The shared evidence text scopes the status to Context Package statements. |

The malformed-response reproductions use controlled SDK responses. They establish defects in the boundary and do not establish which defect caused any historical run. In Test 567, a separate genuine semantic defect was TC-030 allowing dormant-lead outreach without G3. Independent review caught it and the corrected case is in the approved suite.

## Execution path

1. The job worker claims a version-scoped run, checks actor access and the approved handoff, and streams its LangGraph execution. Retry preparation checks the saved conversation and graph checkpoint.
2. The stage retrieves approved artifact versions and verifies object hashes. Its role prompt, composable instructions, conversation, sources, model and Pydantic response class form the provider request. Raw source documents and candidate drafts have different authority.
3. Gemini receives a structured response schema. The transport adapter may omit upper size bounds for provider grammar compatibility. The application always uses the original contract at validation. The adapter leaves output length to the provider.
4. Safety and finish status precede final acceptance. The parser validates a single JSON document, duplicate fields and the typed schema. A parsed-only SDK fallback is distinguished from observed text. SDK rejection or authentication failure can occur before any content exists.
5. Each stage checks the meaning of IDs and invariants against its actual inputs. For flow this includes the start, reference namespaces, unique branch conditions, coverage, reachability and an exit. For ER it includes keys, relationships and workflow recovery records. For fixtures it includes references, setup, counts and case dispositions.
6. The quality reviewer produces a separate structured artifact. Its verdict must meet the expected coverage and evidence contract. In verification suites a filename and a matching quote somewhere in that file are insufficient. The cited evidence must belong to the named case's scope. A substantively weak test still fails after every citation is valid.
7. Bounded repair loops return findings to generation or request a corrected review. The saved draft, fingerprint and approved source versions control reuse. A generated candidate still awaits its authorized gate. The execution journal records attempts and failures before the notification service projects user-visible text.
8. The frontend consumes durable run progress, current messages and notification details. The next stage consumes an approved revision. Final delivery additionally requires the built candidate, independent execution results and a traceable source revision.

## Failure categories and recovery

| Category | Evidence and action |
|---|---|
| Transport, authentication, capacity or timeout | Provider code and status identify service or configuration trouble. Retry transient operations under the existing bounded policy. Inspect credentials or capacity for persistent failures. |
| Safety refusal | Record the refusal code. No blocked content is captured for reuse. |
| Empty, incomplete, truncated or malformed JSON | Reject before saving an artifact. Where an independently verifiable partition exists, regenerate that partition. A naturally reached provider limit remains detectable. |
| Schema or prompt mismatch | Safe diagnostic includes the schema name and fingerprint, error rule, declared path and observed type where available. Original visible response bytes have a separate digest. Fix the binding or regenerate the affected output. |
| Referential and graph integrity | Validate against pinned IDs, artifacts and graph invariants. Reopen an upstream design when its own contract is inconsistent. An invented record cannot satisfy missing authority. |
| Semantic insufficiency | Return the concrete finding for the candidate. A health probe cannot demonstrate a monthly service-level outcome. A runtime-only check needs separately identified evidence. |
| Invalid reviewer response | Repair or reject that verdict. Missing or mis-scoped citations cannot constitute a passing review. |
| Stale checkpoint, lifecycle conflict or persistence error | Reconcile the project version, prior decisions and transaction outcome before resume. Reject stale writes. Resume from a supported saved checkpoint only. |

## Prompt and schema compatibility matrix

Each row names the prompt's output or the contract it helps produce. The audit exercises the real Pydantic models and compares transport and local schema recursively, including required fields, unions, enum values, field names and bounds. Shared instruction fragments have a composition role. Several agents also receive scoped input schemas and host-generated evidence references. A reference to a candidate field in a reviewer instruction describes its input.

| Registered prompt | Structured contracts | Explicit named fields or enum values checked | Other scoped vocabulary |
|---|---|---|---|
| `SHARED_EVIDENCE_CONTRACT` | Shared instructions | See typed schema | open_item |
| `CONTEXT_PACKAGE_REVIEW` | ArtifactQualityReview | See typed schema | — |
| `ARTIFACT_QUALITY_REVIEW` | ArtifactQualityReview | candidate_quote, decision_checks, item_key | decision_required |
| `DATA_FLOW_REVIEWER` | ArtifactQualityReview | See typed schema | — |
| `ARCHITECTURE_REVIEWER` | ArtifactQualityReview | See typed schema | not_applicable |
| `SYNTHETIC_DATA_REVIEWER` | ArtifactQualityReview | decision_checks | scenario_coverage |
| `PLANNING_OBLIGATIONS_REVIEW` | ArtifactQualityReview | See typed schema | — |
| `IMPLEMENTATION_PLAN_REVIEW` | ArtifactQualityReview | See typed schema | — |
| `BUILD_VERIFICATION_REVIEW` | ArtifactQualityReview | See typed schema | — |
| `CLARIFICATION` | ClarificationBatchOutput | answer_mode, free_text, suggested_answers | artifact_id |
| `CONTEXT_PACKAGE` | ContextPackageOutput | open_item, source_references | — |
| `CONTEXT_PACKAGE_REPAIR` | PackageRevision | See typed schema | — |
| `CONTEXT_CHAT` | GroundedChatOutput | evidence_basis, formal_records, out_of_scope, requirement_change, review_answer, source_references, stage_change | — |
| `REQUIREMENTS` | StoryPlan, RequirementOutput, RequirementsBaselineOutput | coverage_rationale, decision_required, open_questions, requirement_id, source_references | — |
| `TEST_CASES` | TestCaseBaselineOutput, TestCaseRevisionOutput | business_uat, business_workflow, expected_result, scenario_ids | — |
| `DATA_SOURCES` | DataSourceInventoryDraft, DataSourceCatalog | creation_authority, object_name | tabular_profile |
| `DATA_MAPPING` | MappingFeasibilityDesign | fully_feasible, needs_information, not_feasible, partially_feasible, unmapped_fields, unresolved_questions | application_created |
| `DATA_FLOW` | DataFlowDesign | input_ids, non_data_requirements, output_ids, requirement_ids, unresolved_questions | — |
| `DATA_MODEL` | EntityRelationshipDesign | design_rationale, from_minimum, mapping_blockers, one_to_many, unresolved_questions | — |
| `IMPLEMENTATION_PLAN` | TaskPlan | See typed schema | — |
| `PLANNING_OBLIGATIONS` | PlanningObligations | See typed schema | — |
| `PLANNING_TEST_DEPENDENCIES` | TestPrerequisites | See typed schema | — |
| `ARCHITECTURE` | ArchitectureDesign | not_applicable | — |
| `SYNTHETIC_DATA` | SyntheticDataset, SyntheticDatasetRevision | count_checks, entity_id, execution_input, no_data, scenario_coverage, seed_mode, test_id | — |
| `PROTOTYPE` | PrototypePlan | design_guidance, no_ui, screen_ids, target_screen_id | — |
| `PROTOTYPE_APPLICATION` | PrototypeApplication, PrototypeApplicationRevision | See typed schema | — |
| `BUILD_TASK_REVISION` | TaskRevisionSelection | See typed schema | — |
| `BUILD_REVIEW` | CodeReviewAssessment | See typed schema | — |
| `BUILD_CORRECTION_CRITERIA` | CorrectionCriteria | See typed schema | — |
| `BUILD_CORRECTION_REVIEW` | CorrectiveReview | correction_checks, outcome_checks | — |
| `BUILD_DIAGNOSIS_REPAIR` | DiagnosedRepair | See typed schema | — |
| `BUILD` | BuildProject, TaskImplementation, CodingTurn | See typed schema | — |
| `BUILD_CODING_TOOLS` | CodingTurn | line_edits, new_files, replace_files | required_finish_commands, successful_developer_commands |
| `BUILD_STANDARDS` | Shared instructions | See typed schema | — |
| `BUILD_PYTHON_STDLIB` | Shared instructions | See typed schema | — |
| `BUILD_REPAIR` | ProjectRepair | See typed schema | — |
| `BUILD_RUNTIME` | BuildRuntimeSelection | See typed schema | — |
| `BUILD_VERIFICATION_CONTRACT` | VerificationContract, VerificationSuite | See typed schema | — |
| `BUILD_VERIFICATION` | VerificationSuite, VerificationContract | See typed schema | — |
| `BUILD_VERIFICATION_REPAIR` | VerificationFileRepair | See typed schema | — |
| `BUILD_DIAGNOSIS` | BuildDiagnosis | See typed schema | — |
| `BUILD_SENSITIVITY` | VerificationChallenges | See typed schema | — |
| `BUILD_SENSITIVITY_REVIEW` | VerificationControlReview | coverage_gap | — |
| `BUILD_READINESS` | ReadinessAssessment | See typed schema | — |
| `BUSINESS_UAT_SCOPE` | UATScope | See typed schema | — |
| `CODE_CONTEXT` | RepositorySelection | See typed schema | — |
| `CODE_PLAN` | CodePlan | verification_profile_ids | — |
| `CODE_CODING` | CodeEditProposal | context_request, new_text, old_text | — |
| `CODE_REPAIR` | CodeEditProposal | old_text | — |
| `CODE_BUILD` | CodeBuildAssessment | likely_cause, suggested_next_step | — |
| `CODE_REVIEW` | CodeReviewAssessment | needs_attention | — |

The Data Flow output requires `unresolved_questions`. Every step has a required nullable actor, a declared kind, evidence with an artifact UUID and locator, a list of input and output IDs, and requirement coverage. A router may have multiple labeled transitions and consumes no data. An action has one transition and an outcome has none. Every modeled path must be reachable from the start and be able to reach an outcome. Stable IDs must resolve against the approved namespace. The prompt requests sequential numbering as a presentation convention. The runtime accepts stable non-contiguous IDs when the graph remains valid. Textual locator checking cannot verify arbitrary PDF page or spreadsheet cell claims by itself.

## QA evidence and release decision

The focused validation regression ran 89 tests successfully, covering 51 registered prompts. The frontend ran 66 tests successfully and built a production bundle. The initial isolated full-suite run exercised 1,341 tests with 20 failure reports, nine errors and 49 skips. Comparison with the committed source reproduced the failing test methods except the route-module size regression. The ER reopening endpoint moved to the lifecycle router and its route test passed. A second isolated run exercised 1,343 tests, with 19 failure reports, nine errors and 49 skips. Comparison identified one additional intermittent test failure. Its query could select a superseded approval. The corrected test checks every currently signed approval and passed in three separate fixtures. The next isolated run exercised 1,343 tests with 18 failure reports, nine errors and 49 skips. The same failures and errors reproduced in the committed baseline. After the Build repair changes, 1,346 tests ran with 18 failure reports, nine errors and 49 skips. The failure signatures matched the previous isolated run. The broad suite remains red. Test 567 exercised real provider calls, persisted gates, a corrected test suite, a browser-tested prototype, an approved fixture dataset and an approved 12-task implementation plan. These results cover design and prototype behavior. Full application restart, integration, merge and handover evidence belongs to the exact built revision.

The private response store uses per-run project and version scope, a separate object per observation and restricted local-file creation. User messages and observation events contain approved diagnostics. Original provider wire bytes are unavailable for parsed-only SDK responses, refusals and transport failures. Replayable case IDs, unit tests and schema comparisons cannot prove the semantics of unrestricted natural-language instructions. The evidence currently supports supervised use. General self-service readiness and business UAT require additional completed runs.


### Build review and recovery

The Test 567 review correctly caught a generated test that asserted dormancy immediately after creating a lead. A second run caught a test that checked only the existence of the lead. The Build input now resolves case fixture references into named stored values for the test author and reviewer. Corrective prompts require a reproducible starting state, the triggering operation and an observable result. A scoped combined-review finding gets a repair allowance for its own test group, including when another group's repair exposes it later. Completed groups stay available for reuse. Persistent issues still pause delivery. Public run responses, replayed events, Build activity and failure notifications use a recovery message. Structured findings remain in execution diagnostics.

AIAE no longer sets a Gemini output token cap. The implementation plan accepts more than 1,000 tasks. Once a tested shared scaffold exists, all dependency-ready task candidates can start concurrently by default. An explicitly configured concurrency setting is respected. Changes to shared development source still pass ordered integration checks.

The Build detail API was also checked with an artifact that included worker runtime metadata added after the live API process started. The earlier runtime model rejected backend_feature_versions. The display reader now accepts added runtime fields, and strict input validation continues on execution and delivery. The reported live task URL subsequently returned HTTP 200 in 28.13 ms. The post-fix suite ran 1,347 tests with 18 failure reports, nine errors and 49 skips. Its failing test signatures matched the committed baseline.

### Recovering Build tasks independently

A task-local invalid review, including a group of failed parallel reviews, can now be recorded while other dependency-ready tasks continue. The scheduler replays saved merges in integration order and retries the affected task after an independent task changes the baseline. A project-wide outage or cancellation still follows the worker’s existing recovery or cancellation handling. An incomplete or failed application cannot advance to handover.

The Japan run also showed a repair alternating between two source hashes after a type-check failure. AIAE now checks proposed source-gate repairs against recorded failed source, QA, runtime, executor and image identities. It can reuse a diagnosed pre-test failure on an identical planned case scope, then run full checks on the changed source. The new Japan run reused the failed check and all three earlier merges. Its next version passed the type checker and reached application tests.

The isolated backend suite ran 1,354 tests with the same 18 failure reports and nine errors as the committed comparison baseline. Forty-nine tests were skipped. The frontend passed 66 tests and produced a production build. These results describe platform regression coverage. Japan application handover still requires its own passing execution and review.
