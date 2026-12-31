"""Reconstruct only losslessly readable baselines and apply story-level changes.

The saved text must round-trip through the renderer
before a model can edit individual stories.
"""

import hashlib
import re
from dataclasses import replace

from pydantic import Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
    StructuredOutput,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.lifecycle.revision_items import merge_items
from core.v1.services.requirements.rendering import RequirementsRenderer
from utils.v1.errors import ProviderUnavailableError


class StoryRevision(StructuredOutput):
    """Specify story replacements, removals and optional baseline notes."""

    requirements: list[RequirementOutput] = Field(default_factory=list)
    remove_requirement_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] | None = None
    open_questions: list[str] | None = None


def _items(text: str) -> list[str]:
    """Read a rendered bullet list and recognize the empty list marker."""
    values = [line.removeprefix("- ") for line in text.strip().splitlines()]
    return [] if values == ["None recorded"] else values


def _fields(text: str) -> dict[str, str]:
    """Parse labeled values from a story header or acceptance scenario."""
    return dict(re.findall(r"(?m)^- \*\*([^*]+):\*\* (.+)$", text))


def _story(block: str, reference: str) -> RequirementOutput:
    """Rebuild one requirement and its scenarios with the supplied source reference."""
    intro, _, cases = block.partition("\n### Acceptance scenarios\n")
    identity, title = intro.splitlines()[0].split(" · ", 1)
    header, details = intro.split("- **Implementation details:**\n", 1)
    details, dependencies = details.split("- **Dependencies:**\n", 1)
    fields = _fields(header)
    cases, _, exclusions = cases.partition("- **Exclusions:**\n")
    scenarios = []
    for section in cases.strip().split("\n### "):
        line, body = section.removeprefix("### ").split("\n", 1)
        key, kind, label = line.split(" · ", 2)
        scenarios.append(
            dict(
                scenario_id=key,
                scenario_type=kind.lower(),
                title=label,
                **{k.lower().replace(" ", "_"): v for k, v in _fields(body).items()},
            )
        )
    return RequirementOutput.model_validate(
        dict(
            requirement_id=identity,
            title=title,
            description=fields["Description"],
            requirement_type=fields["Type"],
            priority=fields["Priority"],
            priority_recommendation=fields.get("AIAE recommendation"),
            implementation_details=[
                dict(
                    area=area.lower().replace(" ", "_"),
                    status=status.replace(" ", "_"),
                    detail=text,
                )
                for area, status, text in re.findall(
                    r"(?m)^- \*\*(.+?) \((.+?)\):\*\* (.+)$", details
                )
            ],
            dependencies=_items(dependencies),
            acceptance_scenarios=scenarios,
            exclusions=_items(exclusions),
            source_references=[reference],
        )
    )


def saved_stories(evidence: ApprovedEvidence) -> RequirementsBaselineOutput | None:
    """Do not guess at manual formatting or silently discard special citations."""
    if evidence.prior is None:
        return None
    return rendered_stories(str(evidence.prior.source.content), evidence)


def rendered_stories(
    text: str, evidence: ApprovedEvidence
) -> RequirementsBaselineOutput | None:
    """Recover the structured stories only if rendering reproduces every clause."""
    try:
        stories, notes = text.split("\n## Assumptions\n", 1)
        assumptions, questions = notes.split("\n## Open questions\n", 1)
        questions, register = questions.split("\n## Evidence Source\n", 1)
        # A new Context approval changes the canonical source ID. Only that
        # generated line can differ before the full current-evidence review.
        if not re.fullmatch(
            r"\n- \[Approved Context Package\]: \[[^\n]+ \| [0-9a-f-]{36}\]", register
        ):
            return None
        output = RequirementsBaselineOutput(
            requirements=[
                _story(s, str(evidence.artifact_id)) for s in stories.split("\n## ")[1:]
            ],
            assumptions=_items(assumptions),
            open_questions=_items(questions),
        )
        rendered = RequirementsRenderer.requirements(output, evidence).markdown
        if (
            rendered.partition("\n## Evidence Source\n")[0]
            == text.partition("\n## Evidence Source\n")[0]
        ):
            return output
    except IndexError, ValueError, KeyError, ProviderUnavailableError:
        return None
    return None


async def revise_stories(
    provider: AIProvider,
    request: AIRequest,
    base: RequirementsBaselineOutput,
    feedback: tuple[AIMessage, ...],
    detail: str,
) -> AIResult:
    """Bind every retry to the last merged candidate, without resending old versions."""
    instruction = render_prompt(
        "requirements/generation_service_messages", "story_revision_delta"
    )
    revision = await provider.generate(
        replace(
            request,
            response_schema=StoryRevision,
            sources=tuple(
                s for s in request.sources if s.category != "prior_requirement_baseline"
            ),
            messages=(
                *feedback,
                AIMessage(role="assistant", text=base.model_dump_json()),
                AIMessage(role="user", text=instruction + "\n" + detail),
            ),
        )
    )
    try:
        edit = StoryRevision.model_validate(revision.output)
        merged = RequirementsBaselineOutput(
            requirements=merge_items(
                base.requirements,
                edit.requirements,
                edit.remove_requirement_ids,
                "requirement_id",
            ),
            assumptions=base.assumptions
            if edit.assumptions is None
            else edit.assumptions,
            open_questions=base.open_questions
            if edit.open_questions is None
            else edit.open_questions,
        )
        if merged == base:
            raise ValueError(
                "Apply the requested changes to the affected stories or open questions."
            )
    except ValueError as exc:
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = str(exc)
        raise error from exc
    return replace(
        revision,
        output=merged,
        response_hash=hashlib.sha256(merged.model_dump_json().encode()).hexdigest(),
    )
