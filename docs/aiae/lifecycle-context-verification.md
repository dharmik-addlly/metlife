# Lifecycle context and verification

AIAE loads the current project version and checks the approved inputs before it uses a saved result. Where a stage can establish the relevant owners and dependencies, it can send a smaller selection. An ambiguous dependency, an unresolved reference, or an unfamiliar document format can require the full approved input. A material change can reopen a signed downstream artifact even if individual rows or batches inside it can be reused.

| Stage | Evidence used and check performed |
| --- | --- |
| Inputs | Resolve selected source objects in the project version. Verify stored size and checksum before reusing extracted text. |
| Clarification | Compare source passages, prior answers and outstanding questions. Reuse verified extraction. Preserve explicitly identified rules and conflicting source rows when reducing large documents. |
| Context review | Bind statements and decisions to source evidence. Preserve original passages for review. Approval checks the current evidence fingerprint and the exact package content. |
| Business requirements | Draft from the approved Context Package and answers. Review story rules and acceptance outcomes against the assigned evidence. A title edit preserves the approved baseline bytes. |
| Data sources | Resolve selected files and relevant requirement evidence. Keep original source identifiers for the independent catalog check and preserve documented gaps. |
| Field mapping | Review field bindings, transformations, constraints and missing evidence with the relevant catalog and requirements. A resumed review can use its saved mapping draft. |
| Data flow | Keep triggers, branches, outcomes, record writes and requirement links. Include cross-referenced scenarios and shared rules. An unresolved scenario reference restores the full baseline for that group. |
| ER diagram | Check the model against mappings, flow reads and writes, and requirement scenarios. A graph path can establish routing while the source scenario supplies additional constraints. Preserve those conditions. |
| Architecture | Include system boundaries, requirements and design evidence, including field definitions and failure paths. Review the linked components and exchanges. A selected-view change can reuse another verified view. |
| Test cases | Scope by the assigned requirement and scenarios, including applicable mappings, ER constraints, shared decisions and boundary steps. Validate coverage IDs and quoted assertions. A uniquely located citation can be repaired locally. |
| Interactive prototype | Use journeys, screen fields, role actions and acceptance criteria. Check navigation, actions and outcome states. Retain criterion coverage for downstream coding and QA. |
| Synthetic test data | Bind cases to fixtures, row references and schema constraints. Check required parent records, conditions and expected counts. Carry deferred optional cases forward explicitly. |
| Implementation plan | Link tasks to requirements, criteria and executable cases. Check dependencies and fixture prerequisites. Use a complete previous set of review rows to narrow a local repair. |
| Code build | Select task-owned cases and the applicable requirements, field mappings, flow and fixtures. Preserve the full fixture evidence when selected case ownership is incomplete. Keep the entire approved stylesheet for visual coding and review, including responsive rules at the end of long stylesheets. Bind resumed build work to its runtime and inputs. |
| Application testing | Bind verification batches to cases, evidence, policy, model settings, contract and runtime image. Validate a reused batch and review the merged suite. Record execution against the exact source and verification hashes. |
| Handover | Compare the archived source and verification files, executable flags, QA evidence, case links and business UAT sheet to the tested bundle. These checks also run for projects with no delivery-specific test. |

## Field and transformation references

The authorized Design checks endpoint returns `field_references` for a source catalog or field mapping. Use `GET /systems/{system_id}/artifacts/{artifact_id}/design-checks` under the application API prefix. Look up a field by its source ID and exact field name in `fields`. Look up a mapping ID in `mappings` to find its field and transformation IDs. The `transformations` dictionary stores the exact conversion and missing-value instructions once per verified contract.

Field IDs are stable within the project’s source lineage across display edits and row reordering. A changed source key or field name gets a new ID. A rule can be shared across target bindings when the source field, its type and meaning, the target type, meaning and required flag, and both instructions agree. The index lists mappings with missing or ambiguous contracts under `unresolved_contracts`. AIAE derives older mappings from the catalog pinned by their original approval when available.

## Change replays

| Change | Observed behavior |
| --- | --- |
| Rename REQ-002 | The rollback-isolated project replay recorded the edit and produced zero downstream worker jobs or executions. |
| Replace a market-scoped uniqueness rule with global uniqueness | The local replay reused the unaffected requirement review, called the reviewer once for the affected requirement, and made zero additional calls on repeat. A mixed project version could not reuse the earlier result. |
| Change the expected behavior of TC-002 in a two-batch build verification suite | The local replay generated TC-001 once and TC-002 twice across the two versions. Both assembled suites underwent final review. |
| Substitute different bytes under an approved artifact | The database regression rejects the replacement for both hash-bound approvals and legacy approvals with ambiguous content. A second stored copy of identical content is accepted. |
| Change delivered source or claim a business UAT pass | The archive integrity checks reject the altered package. A project without a delivery-specific case still verifies its source and QA. |

The local regression runs passed 732 component and coverage tests and 272 lifecycle and database tests. The Build suite also passed after the stylesheet change. The local replays use controlled model responses. The paired live Gemini trial measured REQ-002 test-case generation and independent review. Its scoped arm used 22.6% fewer total input tokens and took 8.03 seconds longer. Production latency for the other stages and the accuracy of judgments about unstructured prose need separate measurement. [Paired trial and measurements](req-002-coverage-trial.md)
