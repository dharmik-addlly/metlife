"""Check single stories, assembled baselines and proven local changes.

Check story dependencies and shared scenarios before narrowing review.
Return to full review when a change crosses the verified scope.
"""

import hashlib
import json
import re
from dataclasses import replace
from typing import TYPE_CHECKING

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
    AIResult,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    candidate_pointer,
    requirement_references,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.requirements.story_scope import compact_sources
from core.v1.storage.artifact_storage import ArtifactStorage

if TYPE_CHECKING:
    from core.v1.services.requirements.story_generation import PlannedStory, StoryPlan

_LINK = re.compile(r"\b(?:[A-Z][A-Z0-9_]*-\d+(?:-SC-\d+)?|T\d+)\b")


def story_review_instruction(*, single: bool) -> str:
    """Give each reviewer its actual scope and the same business checks."""
    return "\n\n".join(
        (
            load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
            render_prompt(
                "requirements/story_generation_messages",
                "review_one_story" if single else "review_consistency",
            ),
            render_prompt("shared/artifact_review_messages", "stories"),
            render_prompt("requirements/story_generation_messages", "story_verdicts"),
        )
    )


def story_review_request(request: AIRequest) -> AIRequest:
    """Bind cached checks to the writer contract without sending its text again."""
    contract = f"{request.prompt_version}\0{request.system_instruction}".encode()
    return replace(
        request, prompt_version=f"story-check-v1-{hashlib.sha256(contract).hexdigest()}"
    )


def _links(row: PlannedStory | RequirementOutput) -> set[str]:
    """Include dependencies, business IDs and shared acceptance cases."""
    return {key.partition("-SC-")[0] for key in _LINK.findall(row.model_dump_json())}


def _stable(
    old: PlannedStory | RequirementOutput, new: PlannedStory | RequirementOutput
) -> bool:
    """Reject changes to scope, ownership, decision status and scenario identity."""
    if _links(old) != _links(new):
        return False
    if isinstance(old, RequirementOutput):
        editable = {
            "title",
            "description",
            "implementation_details",
            "acceptance_scenarios",
        }
        # A new boundary example can close a local finding. Require its own
        # outcome proof below, and retain every prior scenario in order.
        existing = len(old.acceptance_scenarios)
        appended = new.acceptance_scenarios[existing:]
        if len(appended) > 1 or any(
            item.scenario_type != "boundary"
            or item.coverage_status != "specified"
            or not item.scenario_id.startswith(old.requirement_id + "-SC-")
            or any(item.scenario_id == s.scenario_id for s in old.acceptance_scenarios)
            for item in appended
        ):
            return False
        if [
            (s.scenario_id, s.scenario_type, s.coverage_status)
            for s in old.acceptance_scenarios
        ] != [
            (s.scenario_id, s.scenario_type, s.coverage_status)
            for s in new.acceptance_scenarios[:existing]
        ] or [(d.area, d.status) for d in old.implementation_details] != [
            (d.area, d.status) for d in new.implementation_details
        ]:
            return False
    else:
        editable = {"title", "outcome"}
    return old.model_dump(exclude=editable) == new.model_dump(exclude=editable)


def _story_field_owner(
    path: str, owners: dict[str, int], rows: list[RequirementOutput]
) -> int | None:
    """Recognize a keyed field only when its exact story and position exist."""
    if "/" in path:
        match = re.fullmatch(
            r"(REQ-\d+)/(implementation_details|acceptance_scenarios)/(\d{1,6})/(\w+)",
            path,
        )
        if not match or (index := owners.get(match[1])) is None:
            return None
        items = getattr(rows[index], match[2])
        offset = int(match[3])
        if offset >= len(items) or match[4] not in type(items[offset]).model_fields:
            return None
        return index
    match = re.fullmatch(
        r"(REQ-\d+)\.(?:(title|description)|(implementation_details|acceptance_scenarios)\[(\d{1,6})\])",
        path,
    )
    if not match or (index := owners.get(match[1])) is None:
        return None
    if match[3] and int(match[4]) >= len(getattr(rows[index], match[3])):
        return None
    return index


def _scope(
    before: StoryPlan | RequirementsBaselineOutput,
    after: StoryPlan | RequirementsBaselineOutput,
    failure: QualityReviewError,
) -> tuple[str, set[int], dict[str, int]] | None:
    """Return absolute candidate positions and one required proof per prior finding."""
    review = failure.review
    if (
        type(before) is not type(after)
        or not failure.usage
        or before.open_questions != after.open_questions
        or before.assumptions != after.assumptions
        or any(c.status != "consistent" for c in review.decision_checks)
        or any(c.status == "conflict" for c in review.coverage)
    ):
        return None
    field = (
        "requirements" if isinstance(after, RequirementsBaselineOutput) else "stories"
    )
    old, rows = getattr(before, field), getattr(after, field)
    if len(old) != len(rows) or len(rows) < 3:
        return None
    changed = {i for i, row in enumerate(rows) if row != old[i]}
    if not 1 <= len(changed) <= 3 or any(not _stable(old[i], rows[i]) for i in changed):
        return None
    owners = {row.requirement_id: i for i, row in enumerate(rows)}
    if len(owners) != len(rows):
        return None
    checks = {}
    for n, finding in enumerate(review.findings, 1):
        # An advisory comment on unchanged text cannot invalidate an otherwise
        # complete review. Every edited row still needs a material finding.
        if finding.severity == "minor" and all(
            c.status == "covered" for c in review.coverage
        ):
            continue
        path = candidate_pointer(finding.location, type(after).__name__)
        if path.startswith("ref:") and isinstance(before, RequirementsBaselineOutput):
            # Accept only a checked handle and same-owner scenario collection.
            scoped = re.fullmatch(
                r"ref:(R[a-f0-9]{10}-\d+) \(((/requirements/\d+)/[^)]+)\)"
                r"; \3/acceptance_scenarios",
                path,
            )
            if not scoped or requirement_references(before).get(scoped[1]) != scoped[2]:
                return None
            path = scoped[2]
        match = re.match(rf"^/{field}/(\d{{1,6}})(?:/|$)", path)
        index = int(match[1]) if match else owners.get(path.strip("/"))
        if index is None and isinstance(after, RequirementsBaselineOutput):
            index = _story_field_owner(path, owners, after.requirements)
        if (
            finding.severity != "material"
            or index not in changed
            or (finding.item_key and owners.get(finding.item_key) != index)
        ):
            return None
        checks[f"FIX-{n}"] = index
    if set(checks.values()) != changed:
        return None
    impacted = set().union(*(_links(rows[i]) for i in changed))
    visible = {i for i, row in enumerate(rows) if _links(row) & impacted}
    # A single stable story change can touch a shared rule. Keep all linked
    # stories visible and require proof for each, even on a fully linked graph.
    if len(visible) == len(rows) and (
        len(changed) != 1 or not isinstance(after, RequirementsBaselineOutput)
    ):
        return None
    checks.update({rows[i].requirement_id: i for i in sorted(visible)})
    return field, visible, checks


async def review_story_patch(
    provider: AIProvider,
    request: AIRequest,
    before: StoryPlan | RequirementsBaselineOutput,
    after: StoryPlan | RequirementsBaselineOutput,
    failure: QualityReviewError,
    storage: ArtifactStorage | None,
) -> AIResult | None:
    """Fall back to whole-candidate review on uncertain scope or unverifiable proof."""
    scope = _scope(before, after, failure)
    if scope is None:
        return None
    field, visible, checks = scope
    rows = getattr(before, field)
    current = getattr(after, field)
    changed = sorted({i for key, i in checks.items() if key.startswith("FIX-")})
    outcomes = {}
    if field == "requirements":
        for i in changed:
            previous = len(rows[i].acceptance_scenarios)
            for j, scenario in enumerate(
                current[i].acceptance_scenarios[previous:], previous
            ):
                outcomes[scenario.scenario_id] = (
                    f"/{field}/{i}/acceptance_scenarios/{j}/then"
                )
                checks[scenario.scenario_id] = i
    data = {
        "checks": {
            key: outcomes.get(key, f"/{field}/{i}") for key, i in checks.items()
        },
        "findings": [f.model_dump() for f in failure.review.findings],
        "before": {
            rows[i].requirement_id: rows[i].model_dump(
                include={
                    name
                    for name, value in rows[i]
                    if value != getattr(current[i], name)
                }
            )
            for i in changed
        },
    }
    scoped = replace(
        request,
        recovery=True,
        sources=compact_sources(request.sources),
        prompt_version="story-patch-review-v1",
        messages=(
            *request.messages,
            AIMessage("user", json.dumps(data, ensure_ascii=False)),
        ),
    )
    try:
        result = await review_artifact(
            provider,
            scoped,
            after,
            storage=storage,
            require_candidate_quotes=True,
            review_instruction=render_prompt(
                "requirements/story_generation_messages", "review_patch"
            ),
            include_generation_contract=False,
            review_rows={field: visible},
            required_coverage_ids=set(checks),
            enforce_source_inventory=False,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
            resume_coverage=True,
        )
    except InvalidReviewResponseError:
        return None
    verified = {
        key[1]
        for proof in result.output.coverage
        if (key := COVERAGE_ID.match(proof.evidence))
        and key[1] in checks
        and proof.status == "covered"
        and proof.candidate_location.startswith(f"/{field}/{checks[key[1]]}/")
        and (key[1] not in outcomes or proof.candidate_location == outcomes[key[1]])
    }
    return result if verified == checks.keys() else None
