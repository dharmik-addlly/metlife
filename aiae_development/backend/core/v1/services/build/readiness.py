"""Resolve delegated engineering choices against approved evidence.

Retain business blockers and independently review each readiness decision.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from weakref import WeakValueDictionary

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import DeferredAcceptanceCase, ReadinessAssessment
from core.v1.services.build.validation import (
    build_decision_id,
    open_build_decisions,
    source_contract,
)
from core.v1.services.build.verification_generation import verification_context
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from core.v1.services.prototype.schemas import PrototypeBundle
from utils.v1.errors import BuildDecisionRequired, ConflictError

_REVIEW_SCOPE = render_prompt("build/readiness_messages", "review_scope")
_READINESS_LOCKS: WeakValueDictionary[Path, asyncio.Lock] = WeakValueDictionary()


async def assess_readiness(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    root: Path,
    *,
    task: ImplementationTask | None = None,
    notes: set[str] | None = None,
    approved_plan: PlanningBundle | None = None,
    completed_task_ids: tuple[str, ...] = (),
    deferred_cases: tuple[DeferredAcceptanceCase, ...] = (),
) -> ReadinessAssessment | None:
    """Reuse shared decisions and check notes for the cumulative task scope."""
    if notes is None:
        notes = open_build_decisions(evidence)
    if approved_plan is None:
        approved_plan, _ = source_contract(evidence, notes)
    if not notes:
        return None
    tasks = {row.task_id: row for row in approved_plan.plan.tasks}
    pending = [task.task_id] if task else []
    if not (set(completed_task_ids) | set(pending)) <= tasks.keys():
        raise ConflictError("Build task is not part of the approved plan.")
    owners: dict[str, set[str]] = {}
    for row in tasks.values():
        for note in row.open_decisions:
            owners.setdefault(note, set()).add(row.task_id)
    prototype = next(
        row.source
        for row in (evidence, *evidence.additional)
        if row.source.category == "html_prototype"
    )
    prototype_plan = PrototypeBundle.model_validate_json(prototype.content).plan
    requirement_owners: dict[str, set[str]] = {}
    for row in tasks.values():
        for requirement_id in row.requirement_ids:
            requirement_owners.setdefault(requirement_id, set()).add(row.task_id)

    # Summaries repeat decisions from individual tasks. Keep the plan's ownership.
    for note in notes - owners.keys():
        refs = set(re.findall(r"\bREQ-\d+\b", note))
        if refs and refs <= requirement_owners.keys():
            owners[note] = set().union(*(requirement_owners[ref] for ref in refs))
    plan_owned = set(owners)
    for screen in prototype_plan.screens:
        linked = set(screen.task_ids)
        if not linked or not linked <= tasks.keys():
            refs = set(screen.requirement_ids)
            linked = (
                set().union(*(requirement_owners[ref] for ref in refs))
                if refs and refs <= requirement_owners.keys()
                else set()
            )
        for note in set(screen.open_decisions) - plan_owned:
            if linked:
                owners.setdefault(note, set()).update(linked)
    relevant = set(tasks) if task is None else set()
    while pending:
        key = pending.pop()
        if key not in relevant:
            relevant.add(key)
            pending.extend(tasks[key].depends_on)
    # Keep existing implementation decisions from the integrated project. A new
    # hold on a separate, previously delivered task only governs its dependants.
    integrated = relevant.union(completed_task_ids)
    catalog = {build_decision_id(note): note for note in sorted(notes)}
    applicable = {
        key: sorted(owners[note]) for key, note in catalog.items() if note in owners
    }
    value = await _assess_catalog(
        provider, request, evidence, root, catalog, applicable, tasks, deferred_cases
    )
    groups = {}
    for decision in value.decisions:
        groups.setdefault(
            decision.canonical_decision_id or decision.decision_id, []
        ).append(decision)
    decisions = []
    saved_answers = dict(evidence.build_decision_answers)
    for key in sorted(groups):
        group = groups[key]
        scope = {
            owner for item in group for owner in applicable.get(item.decision_id, ())
        }
        if not scope:
            scope = {owner for item in group for owner in item.inferred_task_ids}
        if scope and not scope & integrated:
            continue
        canonical = next(item for item in group if item.decision_id == key)
        answers = {
            " ".join(item.implementation_choice.split()): item
            for item in group
            if item.disposition == "stakeholder_answer"
        }
        if key not in saved_answers and len(answers) == 1:
            canonical = next(iter(answers.values())).model_copy(
                update={
                    "decision_id": key,
                    "canonical_decision_id": None,
                    "inferred_task_ids": [],
                }
            )
        elif key not in saved_answers and len(answers) > 1:
            canonical = canonical.model_copy(
                update={
                    "disposition": "blocking",
                    "rationale": "Saved answers conflict for the same decision.",
                    "owner_reply_id": None,
                    "implementation_choice": "",
                }
            )
        if canonical.disposition == "blocking" and scope and not scope & relevant:
            continue
        decisions.append(canonical)
    blocking = [d.decision_id for d in decisions if d.disposition == "blocking"]
    if blocking:
        from core.v1.services.build.decisions import decision_scope_key

        subject = (
            f"Build needs a decision for {task.task_id}"
            if task
            else "Build needs a decision"
        )
        by_kind = {
            row.source.category: row.object_id
            for row in (evidence, *evidence.additional)
        }
        raise BuildDecisionRequired(
            f"{subject}. " + "; ".join(catalog[key] for key in blocking),
            decision_scope_key(
                by_kind["implementation_plan"], by_kind["html_prototype"]
            ),
            blocking,
            saved_answers,
        )
    return ReadinessAssessment(decisions=decisions) if decisions else None


def readiness_basis(assessment: ReadinessAssessment | None) -> dict[str, dict]:
    """Identify implementation decisions without their rationale or order."""
    return (
        {
            decision.decision_id: decision.model_dump(exclude={"rationale"})
            for decision in assessment.decisions
        }
        if assessment
        else {}
    )


async def _assess_catalog(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    root: Path,
    catalog: dict[str, str],
    applicable: dict[str, list[str]],
    tasks: dict[str, ImplementationTask],
    deferred_cases: tuple[DeferredAcceptanceCase, ...],
) -> ReadinessAssessment:
    """Classify each distinct set of notes against its stable approved scope."""
    answers = {
        key: answer for key, answer in evidence.build_decision_answers if key in catalog
    }
    prior_replies = (
        {}
        if answers.keys() == catalog.keys()
        else {str(reply.id): reply for reply in evidence.prior_owner_replies}
    )
    catalog_text = json.dumps(
        {
            "decisions": catalog,
            "owner_answers": answers,
            "prior_owner_replies": {
                key: {"attached_items": reply.context, "answer": reply.answer}
                for key, reply in prior_replies.items()
            },
            "task_ids_by_decision": applicable,
            "owning_tasks": [
                {
                    "task_id": row.task_id,
                    "title": row.title,
                    "requirement_ids": row.requirement_ids,
                    "depends_on": row.depends_on,
                }
                for row in sorted(tasks.values(), key=lambda task: task.task_id)
            ],
            **(
                {
                    "optional_tests_on_approved_hold": [
                        case.model_dump() for case in deferred_cases
                    ]
                }
                if deferred_cases
                else {}
            ),
        }
    )
    scoped = replace(
        request,
        sources=tuple(
            source
            for source in request.sources
            if source.category
            not in {
                "html_prototype",
                "test_case_baseline",
                "repository_baseline",
                "build_task_scope",
                "recorded_project_decisions",
                "synthetic_dataset",
            }
        ),
    )
    scoped = verification_context(scoped)
    references: dict[str, dict[str, str]] = {}
    approved_text: dict[str, str] = {}
    annotated_sources = []
    for source in scoped.sources:
        if source.category not in {"context_package", "requirement_baseline"}:
            annotated_sources.append(source)
            continue
        lines = []
        artifact_id = str(source.artifact_id)
        approved_text[artifact_id] = " ".join(str(source.content).split())
        for line in str(source.content).splitlines():
            quote = line.strip()
            if len(quote) > 40 and not quote.startswith("#"):
                key = (
                    "EVI-"
                    + hashlib.sha256((artifact_id + quote).encode()).hexdigest()[:16]
                )
                references[key] = {"artifact_id": artifact_id, "quote": quote}
                line = f"[{key}] {line}"
            lines.append(line)
        annotated_sources.append(replace(source, content="\n".join(lines)))
    current = replace(
        scoped,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_READINESS),
        response_schema=ReadinessAssessment,
        thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/readiness_messages",
                    "assess_every_decision_in_readiness_catalog_return",
                ),
            ),
        ),
        sources=(
            *annotated_sources,
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, catalog_text),
                display_name="approved-readiness-catalog.json",
                category="readiness_catalog",
                media_type="application/json",
                content=catalog_text,
            ),
        ),
    )
    identity = json.dumps(
        {
            "prompt": current.system_instruction,
            "model": current.model,
            "thinking": current.thinking_level,
            "approved_inputs": [
                (str(row.artifact_id), str(row.object_id), row.checksum_sha256)
                for row in (evidence, *evidence.additional)
            ],
            "sources": [(str(s.artifact_id), str(s.content)) for s in current.sources],
            "notes": catalog,
            "review": load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW)
            + "\n"
            + _REVIEW_SCOPE,
        },
        sort_keys=True,
    )
    path = (
        root
        / "readiness-cache"
        / (hashlib.sha256(identity.encode()).hexdigest() + ".json")
    )

    def check(value: ReadinessAssessment) -> None:
        """Require independently grounded evidence for every engineering decision."""
        if len(value.decisions) != len(catalog) or {
            d.decision_id for d in value.decisions
        } != set(catalog):
            raise ValueError("Assess each exact supplied decision ID once.")
        roots = {
            item.decision_id
            for item in value.decisions
            if item.canonical_decision_id is None
        }
        for decision in value.decisions:
            if (
                decision.canonical_decision_id
                and decision.canonical_decision_id not in roots
            ):
                raise ValueError(
                    "Link an equivalent question directly to its canonical catalog ID."
                )
            if not set(decision.inferred_task_ids) <= tasks.keys() or (
                decision.inferred_task_ids and decision.decision_id in applicable
            ):
                raise ValueError(
                    "Infer approved task IDs only for notes without assigned owners."
                )
            if decision.evidence_id:
                if decision.evidence_id not in references:
                    raise ValueError(
                        "Use an exact approved evidence_id from the reference catalog."
                    )
                reference = references[decision.evidence_id]
                decision.source_artifact_id = reference["artifact_id"]
                decision.source_quote = reference["quote"]
            if (
                " ".join(decision.source_quote.split())
                not in approved_text.get(decision.source_artifact_id, "")
                or not decision.source_quote.strip()
            ):
                raise ValueError(
                    "Use an approved evidence_id or the exact source_artifact_id "
                    "and source_quote for an unlabelled line. A decision note "
                    "cannot establish its own independent evidence."
                )
            if decision.disposition in {"engineering_choice", "review_assumption"} and (
                not decision.implementation_choice.strip()
            ):
                raise ValueError("Document the proposed implementation and its scope.")
            if decision.disposition == "stakeholder_answer":
                if decision.decision_id in answers:
                    decision.implementation_choice = answers[decision.decision_id]
                    decision.owner_reply_id = None
                    continue
                reply = prior_replies.get(decision.owner_reply_id)
                quote = " ".join(decision.implementation_choice.split())
                if (
                    reply is None
                    or not quote
                    or quote not in " ".join(reply.answer.split())
                ):
                    raise ValueError(
                        "For a prior owner reply, provide its ID and a verbatim "
                        "passage that resolves this decision."
                    )
            elif decision.owner_reply_id is not None:
                raise ValueError(
                    "An owner reply ID requires the stakeholder_answer disposition."
                )

    async def review(value: ReadinessAssessment, current: AIRequest) -> None:
        """Review coverage against the approved readiness catalog."""
        await review_artifact(
            provider,
            replace(current, messages=()),
            value,
            focus=_REVIEW_SCOPE,
            include_generation_contract=False,
            required_coverage_ids=set(catalog),
        )

    async with _READINESS_LOCKS.setdefault(path, asyncio.Lock()):
        try:
            value = ReadinessAssessment.model_validate_json(path.read_text())
            check(value)
        except FileNotFoundError, ValueError:
            value = await generate_checked(
                provider,
                current,
                check,
                review=review,
                regenerate_on_repeat=True,
                repair_checkpoint=path.with_suffix(".repair.json"),
            )
            save_snapshot(path, value)
    return value
