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
    approved_plan: PlanningBundle | None = None,
    completed_task_ids: tuple[str, ...] = (),
    deferred_cases: tuple[DeferredAcceptanceCase, ...] = (),
) -> ReadinessAssessment | None:
    """Reuse shared decisions and check notes for the cumulative task scope."""
    notes = open_build_decisions(evidence)
    if approved_plan is None:
        approved_plan, _ = source_contract(evidence, notes)
    if not notes:
        return None
    tasks = {row.task_id: row for row in approved_plan.plan.tasks}
    pending = [task.task_id, *completed_task_ids] if task else []
    if not set(pending) <= tasks.keys():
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
    shared = set()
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
            else:
                shared.add(note)
    shared.update(notes - owners.keys())
    relevant = set(tasks) if task is None else set()
    while pending:
        key = pending.pop()
        if key not in relevant:
            relevant.add(key)
            pending.extend(tasks[key].depends_on)
    scoped: dict[tuple[str, ...], set[str]] = {}
    for note in notes - shared:
        if owners[note] & relevant:
            scoped.setdefault(tuple(sorted(owners[note])), set()).add(note)

    decisions = []
    for batch in (shared, *(scoped[key] for key in sorted(scoped))):
        if not batch:
            continue
        applicable = {
            build_decision_id(note): sorted(owners.get(note, set()))
            for note in batch - shared
        }
        value = await _assess_catalog(
            provider,
            request,
            evidence,
            root,
            batch,
            applicable,
            tasks,
            task,
            deferred_cases,
        )
        decisions.extend(value.decisions)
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
    notes: set[str],
    applicable: dict[str, list[str]],
    tasks: dict[str, ImplementationTask],
    task: ImplementationTask | None,
    deferred_cases: tuple[DeferredAcceptanceCase, ...],
) -> ReadinessAssessment:
    """Classify each distinct set of notes against its stable approved scope."""
    catalog = {build_decision_id(note): note for note in sorted(notes)}
    answers = {
        key: answer for key, answer in evidence.build_decision_answers if key in catalog
    }
    prior_replies = (
        {}
        if answers.keys() == catalog.keys()
        else {str(reply.id): reply for reply in evidence.prior_owner_replies}
    )
    references = {
        "EVI-"
        + hashlib.sha256((str(source.artifact_id) + line).encode()).hexdigest()[:16]: {
            "artifact_id": str(source.artifact_id),
            "quote": line,
        }
        for source in request.sources
        if source.category in {"context_package", "requirement_baseline"}
        for raw in str(source.content).splitlines()
        if len(line := raw.strip()) > 40 and not line.startswith("#")
    }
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
                tasks[key].model_dump(mode="json")
                for key in sorted({key for ids in applicable.values() for key in ids})
            ],
            "approved_evidence_references": references,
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
    scoped = verification_context(request)
    scoped = replace(
        scoped,
        sources=tuple(
            source
            for source in scoped.sources
            if source.category
            not in {
                "html_prototype",
                "test_case_baseline",
                "repository_baseline",
                "build_task_scope",
                "recorded_project_decisions",
            }
        ),
    )
    current = replace(
        scoped,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_READINESS),
        response_schema=ReadinessAssessment,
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
            *scoped.sources,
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
        sources = {
            str(s.artifact_id): " ".join(str(s.content).split())
            for s in current.sources
            if s.category
            not in {"html_prototype", "test_case_baseline", "readiness_catalog"}
        }
        for decision in value.decisions:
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
                not in sources.get(decision.source_artifact_id, "")
                or not decision.source_quote.strip()
            ):
                raise ValueError(
                    "Use an approved evidence_id; "
                    "a decision note is not its own independent evidence."
                )
            if (
                decision.disposition == "engineering_choice"
                and not decision.implementation_choice
            ):
                raise ValueError("Document the chosen implementation detail.")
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
            required_coverage_ids=set(catalog),
        )

    async with _READINESS_LOCKS.setdefault(path, asyncio.Lock()):
        try:
            value = ReadinessAssessment.model_validate_json(path.read_text())
            check(value)
        except FileNotFoundError, ValueError:
            value = await generate_checked(provider, current, check, review=review)
            save_snapshot(path, value)
    blocking = [d.decision_id for d in value.decisions if d.disposition == "blocking"]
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
            answers,
        )
    return value
