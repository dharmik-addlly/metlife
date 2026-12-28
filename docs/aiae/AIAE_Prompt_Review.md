# AIAE prompt review

This is an engineering assessment of the 52 roles in `AgentPromptName`.
Scores reflect clarity, fidelity to approved behavior, freedom over unspecified
choices, verification and prompt economy. A 9 indicates clear, focused guidance
with small remaining risks. An 8 indicates useful guidance with some ambiguity
or repetition. A 7 indicates a higher risk of conflicting instructions or extra
review work. Related message templates are grouped with their roles.

These judgments do not measure model accuracy, application quality or runtime.
The checks used synthetic fixtures. No customer project was regenerated.

## Prototype and shared instructions

| Role | /10 | Review |
| --- | ---: | --- |
| PRODUCT_DESIGN | 9 | The user’s main task drives layout and visual style. A live design comparison is still needed. |
| PROTOTYPE | 9 | The plan links business journeys to visual choices and observable outcomes. The eight-check limit requires prioritization. |
| PROTOTYPE_APPLICATION | 8.5 | Allows different layouts and palettes while retaining real interactions. Offline imports and guided tours still compete for output space. |
| SHARED_EVIDENCE_CONTRACT | 9 | Clearly separates approved facts, inferences and open decisions. |
| ARTIFACT_QUALITY_REVIEW | 8 | Verbatim evidence improves traceability. Long citations can still cause repair turns. |

## Requirements, design and validation

| Role | /10 | Review |
| --- | ---: | --- |
| CLARIFICATION | 8.5 | Avoids asking answered questions and grounds suggestions in project evidence. |
| CONTEXT_CHAT | 8 | Separates advice from authorized changes. Several routing cases compete for attention. |
| CONTEXT_PACKAGE | 9 | Flexible topics and explicit source links support concise handoffs. |
| CONTEXT_PACKAGE_REVIEW | 8.5 | Checks actual omissions and excludes administrative sign-off. |
| CONTEXT_PACKAGE_REPAIR | 9 | Targets individual statements and preserves unrelated context. |
| REQUIREMENTS | 8.5 | Stable story identities and scenarios support revisions. Detailed rules can inflate large baselines. |
| DATA_SOURCES | 8.5 | Separates uploaded evidence from proposed sources and scopes name changes. |
| DATA_MAPPING | 8 | Strong binding and feasibility checks. The long rule set can repeat decisions. |
| DATA_FLOW | 8 | Explicit routes and selectable journeys help business review. Large branch sets remain demanding. |
| DATA_FLOW_REVIEWER | 8.5 | Reviews paths visible in a selected workflow and avoids requiring duplicate scenario views. |
| DATA_MODEL | 8.5 | Links entity identity to mappings and checks writable relationships. |
| ARCHITECTURE | 8 | Distinguishes infrastructure and orchestration. The technology inventory adds substantial instructions. |
| ARCHITECTURE_REVIEWER | 8.5 | Checks connections and avoids copying screen and field inventories. |
| TEST_CASES | 8.5 | Requires observable outcomes and discourages duplicate scenarios. Dense examples can bias case structure. |
| SYNTHETIC_DATA | 8.5 | Connects fixtures to cases and preserves valid rows during repair. |
| SYNTHETIC_DATA_REVIEWER | 8.5 | Checks usable prerequisites and limits global findings. |
| BUSINESS_UAT_SCOPE | 9 | Separates user-observable checks from internal verification and actual sign-off. |

## Planning

| Role | /10 | Review |
| --- | ---: | --- |
| PLANNING_OBLIGATIONS | 8.5 | Captures outcomes, failure paths and ownership before task breakdown. |
| PLANNING_OBLIGATIONS_REVIEW | 8.5 | Checks missing clauses, including denied effects. Overlap with plan review is possible. |
| IMPLEMENTATION_PLAN | 8.5 | Links tasks to outcomes while avoiding repeated ledger text. |
| IMPLEMENTATION_PLAN_REVIEW | 8 | Checks traceability in both directions. Multiple coverage passes may repeat work. |
| PLANNING_TEST_DEPENDENCIES | 9 | Associates tests with actual prerequisites and retains case identity. |

## Native Build and verification

| Role | /10 | Review |
| --- | ---: | --- |
| BUILD | 9 | Leaves implementation choices open within approved contracts. Supports responsive refinement. |
| BUILD_STANDARDS | 9 | Covers React state ownership, async cleanup, FastAPI boundaries and transaction safety. Some rules are stack specific. |
| BUILD_CODING_TOOLS | 8.5 | Combines related edits, checks and conditional completion. The tool contract remains long. |
| BUILD_RUNTIME | 9 | Selects a provisioned environment and reports missing capabilities. |
| BUILD_PYTHON_STDLIB | 8 | Clear dependency boundaries for a constrained runtime. Relevant only to that profile. |
| BUILD_READINESS | 8.5 | Distinguishes missing prerequisites from engineering choices. |
| BUILD_TASK_REVISION | 9 | Limits correction to affected existing tasks with supporting feedback. |
| BUILD_REPAIR | 8.5 | Targets the owner of a failure. Exact anchors still depend on current source. |
| BUILD_DIAGNOSIS | 8 | Distinguishes source, fixture and infrastructure failures. Many special cases increase length. |
| BUILD_DIAGNOSIS_REPAIR | 9 | Combines diagnosis with a narrow fix for a demonstrated application defect. |
| BUILD_REVIEW | 8.5 | Focuses on behavior and maintainability. Visual conclusions depend on matched screen states. |
| BUILD_CORRECTION_CRITERIA | 9 | Separates requested changes and deduplicates exact feedback. |
| BUILD_CORRECTION_REVIEW | 8.5 | Verifies requested changes against actual files and comparable views. |
| BUILD_VERIFICATION_CONTRACT | 8 | Defines observable public behavior. Long contracts can repeat implementation evidence. |
| BUILD_VERIFICATION | 8 | Strong test independence and assertion requirements. Runtime detail adds context. |
| BUILD_VERIFICATION_REPAIR | 8.5 | Preserves verification intent while correcting faulty fixtures. |
| BUILD_VERIFICATION_REVIEW | 8 | Checks assertion fidelity. Cross-case comparisons remain demanding. |
| BUILD_SENSITIVITY | 8.5 | Checks whether tests detect plausible defects. Equivalent mutations can waste runs. |
| BUILD_SENSITIVITY_REVIEW | 8.5 | Separates detected faults from setup failures and inconclusive results. |

## Existing repository changes

| Role | /10 | Review |
| --- | ---: | --- |
| CODE_CONTEXT | 8.5 | Uses a pinned repository and targeted searches. Search limits can hide dependencies. |
| CODE_PLAN | 8.5 | Links intended changes to files and checks within approved edit scope. |
| CODE_CODING | 8.5 | Inherits design and engineering guidance. Exact edits require good anchors. |
| CODE_BUILD | 8.5 | Uses recorded build evidence and separates observed failures from likely causes. |
| CODE_REPAIR | 8.5 | Preserves approved scope and current source identities during repair. |
| CODE_REVIEW | 8.5 | Requires actionable findings linked to the changed source. |

## Measurements

| Loaded instruction | Earlier words | Revised words |
| --- | ---: | ---: |
| Prototype plan | 2,079 | 1,797 |
| Prototype HTML | 3,011 | 2,599 |
| Native Build | 1,711 | 1,566 |
| Build review | 1,707 | 1,651 |

Counts use whitespace-separated words from `load_agent_prompt`, including
shared instructions. Project evidence, runtime profiles, tool results and
dynamic messages vary by request and are excluded.
