# REQ-002 evidence coverage trial

## Project and method

The trial used the approved inputs for REQ-002 in project `41609c29-0016-4732-85dd-54832b17a549`. Each input's stored bytes matched the hash on an active approval or on an immutable input to an active approval. The six artifacts were the requirements baseline, Context Package, field mapping, Data Flow, ER diagram and Architecture. The existing test-case baseline was withheld.

Two isolated drafts ran concurrently on the configured Gemini service. They used the same production test-case instruction, ten assigned scenarios, model and reasoning setting. One writer received all six artifacts. The other received the scoped writer evidence. Each draft then had its own independent Gemini review with the full approved evidence and the same review instruction. The review checked conditions, outcomes and access restrictions for each scenario. A local check required all ten verdicts and verified that each positive verdict quoted a case linked to that scenario. This was an isolated generation and review comparison. It did not execute the generated cases or publish a project decision.

## Observations

| Metric | Full writer evidence | Scoped writer evidence |
|---|---:|---:|
| Serialized writer evidence, bytes | 638,317 | 311,329 |
| Draft input tokens | 156,312 | 85,272 |
| Draft output tokens | 4,768 | 5,798 |
| Draft time | 35.63 s | 48.72 s |
| Review input tokens | 156,521 | 156,849 |
| Review output tokens | 1,198 | 1,127 |
| Review time | 25.51 s | 20.46 s |
| Draft and review input tokens | 312,833 | 242,121 |
| Draft and review wall time | 61.14 s | 69.17 s |
| Generated cases | 11 | 11 |
| Assigned scenarios with a case | 10 of 10 | 10 of 10 |
| Positive review verdicts with a verified candidate quote | 10 of 10 | 10 of 10 |
| Additional draft or review requests | 0 | 0 |

The scoped writer consumed 45.4% fewer input tokens. Across both calls the input savings were 22.6%, and the scoped arm took 8.03 seconds longer. The provider reported a model name of `gemini-4-hydrogen` and supplied no cached-input count. Both arms used the same independent review model. Their agreement measures the result of this pair. A human accuracy benchmark, protection against shared reviewer blind spots and a latency distribution would require additional evidence.

## Title-only change

The project had no recorded REQ-002 title-change event to replay. In a rollback-isolated database transaction, the approved title was changed from “Role-based access control, Viewer masking, and session enforcement” to the representative title “Access controls for lead management”. The normal requirement edit and review-queue entry points recorded the audit event. The difference in persisted worker job and execution counts within that transaction was zero. The transaction was rolled back.
