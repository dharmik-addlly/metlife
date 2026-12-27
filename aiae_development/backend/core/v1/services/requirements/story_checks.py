"""Check each independently drafted requirement against its original decisions.

Keep the full package for the final cross-story comparison. A scoped review
cannot waive that check or replace the source inventory.
"""

import json
import re
from dataclasses import replace

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.schemas import RequirementOutput
from core.v1.services.requirements.rendering import RequirementsRenderer
from utils.v1.errors import ProviderUnavailableError

_ANSWER_CITATION = re.compile(
    r"\b(?:formal|conversation|clarification) answer(?: id)?[\s:|#]+"
    r"([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})\b",
    re.I,
)


def scoped_messages(request: AIRequest, requested: set[str]) -> tuple[AIMessage, ...]:
    """Keep other instructions and the original question for each assigned answer."""
    messages = []
    for message in request.messages:
        if not message.decision_records:
            messages.append(message)
            continue
        selected = tuple(
            record for record in message.decision_records if record[0] in requested
        )
        if not selected:
            continue
        if selected == message.decision_records:
            messages.append(message)
            continue
        records = [
            {"id": key, "question": question, "answer": answer}
            for key, question, answer in selected
        ]
        messages.append(
            replace(
                message,
                text=render_prompt(
                    "shared/evidence_service_messages",
                    "previous_answers",
                    decisions=json.dumps(records, ensure_ascii=False),
                ),
                questions_with_replies=tuple(row[1] for row in selected),
                decision_records=selected,
            )
        )
    return tuple(messages)


def validate_story(story: RequirementOutput, request: AIRequest) -> None:
    """Check identity, sources and scenario ownership before a reviewer sees the row."""
    RequirementsRenderer._require_story_format(story.description)
    ids = [scenario.scenario_id for scenario in story.acceptance_scenarios]
    if len(ids) != len(set(ids)) or any(
        not key.startswith(story.requirement_id + "-SC-") for key in ids
    ):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = (
            f"Use distinct scenario IDs beginning with {story.requirement_id}-SC- "
            "and preserve each scenario's original behavior."
        )
        raise error
    source = request.sources[0]
    canonical = f"{source.display_name} | {source.artifact_id}"
    allowed = {
        str(source.artifact_id),
        canonical,
        f"[{canonical}]",
        source.display_name,
    }
    if not set(story.source_references) <= allowed:
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = f"Use only the supplied Context Package ID {source.artifact_id}."
        raise error
    answers = {
        key.casefold()
        for message in request.messages
        for key, _, _ in message.decision_records
    }
    if answers:
        cited = _ANSWER_CITATION.findall(story.model_dump_json())
        if any(key.casefold() not in answers for key in cited):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Unknown formal answer ID. State the decision in business language "
                "and remove the mistyped UUID. Keep business rule and test IDs."
            )
            raise error
