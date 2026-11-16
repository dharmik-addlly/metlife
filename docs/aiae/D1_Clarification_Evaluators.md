# D1 · Clarification — evaluator specification
Proposed check design · 4 November 2026

**Goal:** ask only necessary, unanswered questions, without invented facts or missing material gaps.

## Three types

| Category | What it means | Why needed / mechanism |
| --- | --- | --- |
| Rule checks & guardrails | Explicit yes/no checks on structure, access and state. | Pydantic + backend validators protect valid inputs and safe actions. A valid citation ID does not prove its claim. |
| Execution evaluators | Run the actual service with controlled inputs. | pytest/API fixtures check observable behavior, persistence and failure paths. Run before prompt, model or service releases. |
| LLM as judge | Compare the output's meaning with original evidence and approved rules. | One structured review can return five named findings. It checks semantics that schemas cannot establish; confidence is not accuracy. |

## Exact evaluators

| ID / name | Category | When | What we verify | Failure action |
| --- | --- | --- | --- | --- |
| D1-R01 · Output Schema Validator | Rules / guardrails | Every output | Pydantic validates topic, question, reason, required flag, answer mode and references. | Invalid shape → fail. |
| D1-R02 · Choice Contract Validator | Rules / guardrails | Every output | Free text has no suggestions; choice modes have 2–7 distinct options. Judge checks their meaning. | Invalid options → fail. |
| D1-R03 · Source Scope & Freshness Guard | Rules / guardrails | Read / save | Resolve cited IDs within permitted sources; recheck source and conversation versions before saving. | Denied or stale → block. |
| D1-R04 · Answer State Validator | Rules / guardrails | Submit / save | Validate current batch, question IDs and allowed answers. Unresolved replies stay unresolved. | Invalid state → block. |
| D1-E01 · Clarification Scenario Replay | Execution | Before release | Run known answered, unanswered, conflict and complete-source cases. Compare expected questions and outcomes. | Missed or extra question → investigate. |
| D1-E02 · Persistence & Isolation Test | Execution | Before release | Exercise save/load, retries, source changes, access revocation and embedded instructions. Assert no stale, duplicate or unauthorized write. | Unsafe write → fail. |
| D1-J01 · Grounding & Hallucination Judge | LLM judge | Every output | Check question premises, reasons and options against original passages. Flag invented policy, vendor or limit; a real evidence gap may lack a citation. | Unsupported factual claim → fail. |
| D1-J02 · Correctness & Conflict Judge | LLM judge | Every output | Check actors, dates, units, negation and exceptions. Show both sides of a conflict; never silently choose one. | Distorted rule → fail. |
| D1-J03 · Necessity & Duplication Judge | LLM judge | Every output | Ask only consequential, unanswered decisions; detect paraphrased duplicates. Required flags must reflect genuine blockers. | Unneeded or resolved question → repair. |
| D1-J04 · Gap Coverage Judge | LLM judge | Whole batch | Compare with an evidence-based inventory of material gaps. An empty list passes only when none remain. | Missing material gap → fail. |
| D1-J05 · Atomicity & Clarity Judge | LLM judge | Every output | One decision per question; plain language, relevant options and justified priority. Do not split closely related wording into extra questions. | Ambiguous decision → repair. |

## Hybrid decision

Pin evidence → rule checks → one judge review → repair / recheck → save current version. Execution suites qualify the route before release; a new regression suite is not required for every question.

Pass only with valid mandatory checks and no unresolved material finding. Missing evidence/reviewer = blocked. Disputed evidence = human review. A judge cannot override a failed rule or execution test.

**Example:** source requires sign-in/sign-out; D1 asks “Which MFA provider is mandatory?” J01 flags invented MFA scope; J03 flags an unnecessary decision. Remove it unless approved evidence establishes the need.

**Judge result:** evaluator ID · question/batch · expected vs actual · source passage or gap · pass/fail/blocked · severity · correction. Qualify judges on held-out correct and faulty cases; track missed defects and false alarms.

**Current code:** schema, freshness and topic filtering exist. These named checks and the structured D1 judge are proposed; prompt instructions alone do not establish enforcement.

Sources: [D1 prompt](../../aiae_development/backend/core/v1/services/agents/prompts/clarification_agent.md), [schema](../../aiae_development/backend/core/v1/services/agents/runtime/schemas.py), [service](../../aiae_development/backend/core/v1/services/context/clarification_service.py).
