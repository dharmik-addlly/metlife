"""Strengthen fresh browser journeys when an HTML review finds a false positive.

Bind corrections to the reviewed plan and preserve every existing browser step.
Only new observations may be inserted before the unchanged HTML is checked again.
"""

import hashlib
import json
import re
from dataclasses import replace

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.prototype.application_revision import (
    InvalidApplicationRevisionError,
    PrototypePlanRevision,
    apply_plan_revision,
)
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan

_CHECK = re.compile(
    r"reviewed-screen-plan\.json\s*->\s*/evidence/browser_checks/(?:rows/)?(\d{1,2})"
)
_ASSERTIONS = {"text", "item_text", "count", "visible", "value"}


class BrowserCheckGap(QualityReviewError):
    """Carry the rejected HTML and all open issues out of the HTML-only editor."""

    def __init__(
        self,
        application: PrototypeApplication,
        review: ArtifactQualityReview,
        targets: set[str],
    ) -> None:
        """Bind a proposed check correction to the candidate the reviewer saw."""
        super().__init__(review)
        self.application = application
        self.targets = targets


def check_findings(review: ArtifactQualityReview) -> ArtifactQualityReview:
    """Separate plan edits only. The full rejection still goes to application review."""
    return review.model_copy(
        update={
            "findings": [f for f in review.findings if _CHECK.fullmatch(f.location)]
        }
    )


def plan_check_targets(plan: PrototypePlan, review: ArtifactQualityReview) -> set[str]:
    """Require the exact plan pointer and matching title in each blocking finding."""
    if any(c.status != "covered" for c in review.coverage) or any(
        d.status != "consistent" for d in review.decision_checks
    ):
        return set()
    titles = [check.title for check in plan.browser_checks]
    targets = set()
    for finding in review.findings:
        if finding.severity == "minor":
            continue
        match = _CHECK.fullmatch(finding.location)
        if not match or finding.confidence != "high" or int(match[1]) >= len(titles):
            return set()
        title = titles[int(match[1])]
        if titles.count(title) != 1 or not any(
            left + title + right in finding.issue
            for left, right in (
                ("'", "'"),
                ('"', '"'),
                ("`", "`"),
                ("“", "”"),
                ("‘", "’"),
            )
        ):
            return set()
        targets.add(title)
    return targets


def check_revision_request(
    request: AIRequest,
    plan: PrototypePlan,
    application: PrototypeApplication,
    review: ArtifactQualityReview,
    targets: set[str],
) -> AIRequest:
    """Send only the identified checks, their evidence and the exact implementation."""
    digest = hashlib.sha256(plan.model_dump_json().encode()).hexdigest()
    rows = [c.model_dump() for c in plan.browser_checks if c.title in targets]
    findings = list(
        dict.fromkeys(
            (f.issue, f.correction) for f in review.findings if f.severity != "minor"
        )
    )
    from core.v1.services.prototype.controls import compact_controls

    return replace(
        request,
        sources=(),
        thinking_level="low",
        system_instruction=render_prompt(
            "interactive_prototype/application_revision_messages", "strengthen_checks"
        ),
        messages=(
            AIMessage(
                "user",
                json.dumps(
                    {
                        "plan_sha256": digest,
                        "checks": rows,
                        "findings": findings,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            ),
            AIMessage("user", compact_controls(application.html)),
        ),
        response_schema=PrototypePlanRevision,
        revision_binding=("plan_sha256", digest),
        prompt_version=request.prompt_version + "-check-assertions-v1",
        recovery=True,
    )


def apply_check_revision(
    plan: PrototypePlan, revision: PrototypePlanRevision, targets: set[str]
) -> PrototypePlan:
    """Reject any change beyond inserting new observations into the named checks."""
    if (
        not targets
        or {c.title for c in revision.update_checks} != targets
        or revision.model_dump(
            exclude_defaults=True, exclude={"plan_sha256", "update_checks"}
        )
    ):
        raise InvalidApplicationRevisionError(
            "Update only the targeted browser checks."
        )
    revised = apply_plan_revision(plan, revision)
    for old, new in zip(plan.browser_checks, revised.browser_checks, strict=True):
        if old.title not in targets:
            continue
        if new.model_copy(update={"steps": old.steps}) != old:
            raise InvalidApplicationRevisionError(
                "Preserve the check's title, test IDs, screens and design reason."
            )
        position = 0
        additions = []
        for step in new.steps:
            if position < len(old.steps) and step == old.steps[position]:
                position += 1
            elif (
                step.action in _ASSERTIONS
                and step not in old.steps
                and step not in additions
            ):
                additions.append(step)
            else:
                raise InvalidApplicationRevisionError(
                    "Only add unique passive assertions."
                )
        if position != len(old.steps) or not additions or new.limit_issues():
            raise InvalidApplicationRevisionError(
                "Preserve and strengthen each journey."
            )
    return revised
