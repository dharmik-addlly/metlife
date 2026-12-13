"""Let the model select existing tasks affected by feedback.

Cache only matching inputs and prevent expansion beyond the approved task set.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle, BuildModel
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle


class TaskRevisionTarget(BuildModel):
    """Identify the kind of work the original reviewer requested for one task."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    kind: Literal["application_source", "verification_or_evidence"]
    feedback_quote: str = Field(min_length=1)


class TaskRevisionSelection(BuildModel):
    """Select affected approved tasks with an explicit, evidence-bound repair kind."""

    targets: list[TaskRevisionTarget] = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @property
    def task_ids(self) -> list[str]:
        """Retain the selected task order for scheduling and progress reporting."""
        return [target.task_id for target in self.targets]


async def revision_selection(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    previous: BuildBundle,
    plan: PlanningBundle,
    root: Path,
) -> TaskRevisionSelection:
    """Cache only the exact source, feedback, model and instruction combination."""
    from core.v1.services.build.validation import files_hash
    from core.v1.services.build.verification_generation import prototype_context

    instruction = load_agent_prompt(AgentPromptName.BUILD_TASK_REVISION)
    request = prototype_context(initial_request(evidence))
    digest = hashlib.sha256(
        (
            evidence.fingerprint
            + files_hash(previous.project.files)
            + instruction
            + request.model
            + gemini_config.GEMINI_ROUTING_THINKING_LEVEL
        ).encode()
    ).hexdigest()
    path = root / "task-revisions" / (digest + ".json")

    def validate(value: TaskRevisionSelection) -> None:
        """Reject invented task identities and duplicate revision selections."""
        if len(value.task_ids) != len(set(value.task_ids)) or not set(
            value.task_ids
        ) <= {task.task_id for task in plan.plan.tasks}:
            raise ValueError("Select unique existing approved task IDs only.")
        comments = [message.text for message in evidence.review_messages]
        for target in value.targets:
            if not target.feedback_quote.strip() or not any(
                target.feedback_quote in comment for comment in comments
            ):
                raise ValueError(
                    f"{target.task_id} needs an exact quote from the review."
                )

    if path.exists():
        try:
            selected = TaskRevisionSelection.model_validate_json(path.read_text())
            validate(selected)
            return selected
        except ValueError:
            # Legacy task IDs and prose cannot establish application vs fixture work.
            pass
    selected = await generate_checked(
        provider,
        replace(
            request,
            system_instruction=instruction,
            response_schema=TaskRevisionSelection,
            prompt_version="build-task-revision-v2",
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
            sources=tuple(
                source
                for source in request.sources
                if source.category
                in {"requirement_baseline", "implementation_plan", "test_case_baseline"}
            ),
            messages=(
                *evidence.generation_messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/task_revision_messages",
                        "select_existing_feature_tasks_requiring_correction_current",
                        previous_project=prompt_project(previous.project),
                    ),
                ),
            ),
        ),
        validate,
    )
    save_snapshot(path, selected)
    return selected
