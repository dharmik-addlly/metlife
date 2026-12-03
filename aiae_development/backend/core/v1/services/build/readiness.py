"""Resolve delegated engineering choices against approved evidence.

Retain business blockers and independently review each readiness decision.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.schemas import ReadinessAssessment
from core.v1.services.build.validation import (
    build_decision_id,
    open_build_decisions,
    source_contract,
)
from core.v1.services.build.verification_generation import verification_context
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import ImplementationTask
from utils.v1.errors import ConflictError

_REVIEW_SCOPE = (
    "For ReadinessAssessment, review each disposition against its supplied decision "
    "and cited evidence. Coverage means every decision in readiness_catalog was "
    "properly assessed. Requirements and designs constrain the dispositions. "
    "They are not separate deliverables of a readiness assessment, so do not mark "
    "their implementation or test coverage as missing."
)


async def assess_readiness(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    root: Path,
    *,
    task: ImplementationTask | None = None,
) -> ReadinessAssessment | None:
    """Validate inputs, then independently review the ready-task notes."""
    notes = open_build_decisions(evidence)
    source_contract(
        evidence, notes
    )  # Actual blocked tasks and changed inputs still fail.
    if not notes:
        return None
    catalog = {build_decision_id(note): note for note in sorted(notes)}
    answers = {
        key: answer for key, answer in evidence.build_decision_answers if key in catalog
    }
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
            "current_task": task.model_dump(mode="json") if task else None,
            "approved_evidence_references": references,
        }
    )
    scoped = verification_context(request)
    scoped = replace(
        scoped,
        sources=tuple(
            source
            for source in scoped.sources
            if source.category not in {"html_prototype", "test_case_baseline"}
        ),
    )
    current = replace(
        scoped,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_READINESS),
        response_schema=ReadinessAssessment,
        messages=(
            AIMessage(
                role="user",
                text="Assess every decision in readiness_catalog. "
                "Return an approved evidence_id; omit copied source text.",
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

    async def check(value: ReadinessAssessment) -> None:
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
                if decision.decision_id not in answers:
                    raise ValueError(
                        "Use stakeholder_answer only for a recorded owner reply."
                    )
                decision.implementation_choice = answers[decision.decision_id]
        await review_artifact(
            provider,
            replace(current, messages=()),
            value,
            focus=_REVIEW_SCOPE,
        )

    if path.is_file():
        value = ReadinessAssessment.model_validate_json(path.read_text())
    else:
        value = await generate_checked(provider, current, check)
        save_snapshot(path, value)
    if any(d.disposition == "blocking" for d in value.decisions):
        subject = (
            f"Build needs a decision for {task.task_id}"
            if task
            else "Build needs a decision"
        )
        raise ConflictError(
            f"{subject}. "
            + "; ".join(
                catalog[d.decision_id]
                for d in value.decisions
                if d.disposition == "blocking"
            )
        )
    return value
