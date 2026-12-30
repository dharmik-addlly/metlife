"""Check each independently drafted requirement against its original decisions.

Keep the full package for the final cross-story comparison. A scoped review
cannot waive that check or replace the source inventory.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import replace
from typing import TYPE_CHECKING

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.schemas import RequirementOutput
from core.v1.services.requirements.rendering import RequirementsRenderer
from utils.v1.errors import ProviderUnavailableError

if TYPE_CHECKING:
    from core.v1.services.requirements.story_generation import PlannedStory, StoryPlan

_RULE_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b")

_ANSWER_CITATION = re.compile(
    r"\b(?:formal|conversation|clarification) answer(?: id)?[\s:|#]+"
    r"([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})\b",
    re.I,
)


def _story_risks(item: RequirementOutput) -> set[str]:
    """Keep typed controls and incomplete examples under individual review."""
    reasons = set()
    if item.requirement_type not in {"business", "functional"} or any(
        d.status != "specified"
        or d.area not in {"business_rule", "data", "user_experience"}
        for d in item.implementation_details
    ):
        reasons.add("control")
    scenarios = item.acceptance_scenarios
    if any(
        s.coverage_status != "specified"
        or s.scenario_type not in {"positive", "negative", "boundary", "edge"}
        for s in scenarios
    ):
        reasons.add("exception")
    if (
        not item.implementation_details
        or any(not d.detail.strip() for d in item.implementation_details)
        or not scenarios
        or len({s.scenario_id for s in scenarios}) != len(scenarios)
        or any(
            not s.scenario_id.startswith(item.requirement_id + "-SC-")
            or not all(
                v.strip() for v in (s.given, s.when, s.then, s.coverage_rationale)
            )
            for s in scenarios
        )
    ):
        reasons.add("incomplete_coverage")
    return reasons


def local_review_reasons(
    story: PlannedStory,
    item: RequirementOutput,
    plan: StoryPlan,
    decisions: Mapping[str, tuple[str, str]],
) -> frozenset[str]:
    """Explain local review eligibility. The assembled evidence gate always runs."""
    reasons = _story_risks(item)
    if plan.open_questions or plan.assumptions:
        reasons.add("unsettled_scope")
    if (
        story.requirement_id != item.requirement_id
        or not story.source_references
        or not item.source_references
        or sum(s.requirement_id == item.requirement_id for s in plan.stories) != 1
    ):
        reasons.add("unbound_evidence")
    text = story.model_dump_json() + "\n" + item.model_dump_json()
    if (
        story.answer_ids
        or story.unresolved_decisions
        or item.priority == "decision_required"
        or any(key in text for key in decisions)
    ):
        reasons.add("decision")
    ids = set(_RULE_ID.findall(text))
    selected = set(story.context_statement_ids)
    sections = set(story.context_sections)
    if (
        item.dependencies
        or story.related_story_ids
        or story.shared_decisions
        or any(
            other.requirement_id != story.requirement_id
            and (
                other.requirement_id in ids
                or story.requirement_id in (other.related_story_ids or ())
                or any(
                    story.requirement_id in link.readers
                    for link in other.shared_decisions
                )
                or ids.intersection(_RULE_ID.findall(other.outcome))
                or selected.intersection(other.context_statement_ids)
                or (other.answer_ids and sections.intersection(other.context_sections))
            )
            for other in plan.stories
        )
    ):
        reasons.add("dependency")
    # A named obligation without a corresponding example needs a reviewer.
    # Matching identifiers alone never establish semantic coverage.
    rules = set(_RULE_ID.findall(story.outcome))
    for detail in item.implementation_details:
        rules.update(_RULE_ID.findall(detail.detail))
    rules.discard(item.requirement_id)
    for scenario in item.acceptance_scenarios:
        if not rules:
            break
        for value in (scenario.given, scenario.when, scenario.then):
            rules.difference_update(_RULE_ID.findall(value))
    if rules:
        reasons.add("unmapped_rule")
    return frozenset(reasons)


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
