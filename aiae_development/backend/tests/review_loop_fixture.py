"""Shared deterministic fixtures for live backend regression tests."""

import hashlib
import json
from collections import Counter
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
from core.v1.services.planning.drafting import (
    _plan_review_subjects,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TaskPlanRevision,
)
from core.v1.services.planning.validation import validate_task_plan
from core.v1.services.prototype.draft_cache import reviewed_draft


def fixture(count: int) -> tuple[TaskPlan, str, PlanningObligations]:
    """Make independent task contracts with traceable original quotes."""
    baseline = []
    tasks = []
    coverage = []
    for i in range(1, count + 1):
        owner, task = f"REQ-{i:03}", f"TASK-{i:03}"
        quote = f"The user can view report {i} and export its filtered rows."
        criteria = [
            f"Display report {i} for the current filter.",
            f"Export only filtered rows for report {i}.",
        ]
        baseline.append(f"## {owner}\n{quote}\n")
        tasks.append(
            dict(
                task_id=task,
                title=f"Report {i}",
                description=quote,
                requirement_ids=[owner],
                acceptance_criteria=criteria,
                depends_on=[],
                test_ids=[],
                data_references=[],
                ui_impact="screens",
                ui_intent=quote,
                open_decisions=[],
                source_criteria=[
                    dict(
                        requirement_id=owner,
                        source_quote=quote,
                        acceptance_criteria=criteria,
                    )
                ],
            )
        )
        coverage.append(dict(requirement_id=owner, task_ids=[task], rationale=quote))
    plan = TaskPlan(
        title="Reports",
        summary="Independent reports",
        tasks=tasks,
        coverage=coverage,
        open_decisions=[],
    )
    ledger = PlanningObligations(criteria=[t.source_criteria[0] for t in plan.tasks])
    return plan, "\n".join(baseline), ledger


class Reviewer:
    """Return a fixed defect per incorrect state and record actual requests."""

    def __init__(self, plan: TaskPlan, repairs: list[str]) -> None:
        """Use a fresh script and counters for each sample."""
        self.plan = plan
        self.repairs = iter(repairs)
        self.calls = Counter()
        self.rows = []
        self.response_bytes = self.input_bytes = 0

    async def generate(self, request: AIRequest) -> AIResult:
        """Answer the exact response schema requested by the production loop."""
        schema = request.response_schema
        self.calls[schema.__name__] += 1
        self.input_bytes += sum(len(s.content.encode()) for s in request.sources)
        self.input_bytes += sum(len(m.text.encode()) for m in request.messages)
        self.input_bytes += len(request.system_instruction.encode())
        if schema is TaskPlan:
            output = self.plan.model_copy(deep=True)
        elif schema is TaskPlanRevision:
            edit = self.plan.tasks[0].model_copy(
                update={"description": next(self.repairs)}
            )
            output = TaskPlanRevision(tasks=[edit], remove_task_ids=[])
        else:
            subjects = next(
                json.loads(m.text.partition("Coverage subjects: ")[2])
                for m in request.messages
                if "Coverage subjects: " in m.text
            )
            from core.v1.services.planning.schemas import expand_plan_payload

            candidate = TaskPlan.model_validate(
                expand_plan_payload(json.loads(request.sources[-1].content))
            )
            current = candidate.tasks[0].description
            self.rows.append(len(subjects))
            assert "OBL-001" in subjects
            rows = []
            for key in subjects:
                row = dict(
                    evidence=key,
                    status="covered",
                    explanation="The owning task covers the quoted report outcome.",
                )
                if (
                    key == "OBL-001"
                    and current != "Show and export only filtered report 1 rows."
                ):
                    row.update(
                        status="conflict",
                        explanation=(
                            "Remove the unsupported report behavior "
                            f"(check {len(self.rows)})."
                        ),
                    )
                if schema.__name__ == "ArtifactQualityReview":
                    row["candidate_location"] = key
                rows.append(row)
            output = schema.model_validate(
                dict(coverage=rows, decision_checks=[], findings=[])
            )
        raw = output.model_dump_json().encode()
        self.response_bytes += len(raw)
        return AIResult(
            output, "script", request.model, 0, 0, 0, hashlib.sha256(raw).hexdigest()
        )

    async def aclose(self) -> None:
        """No network resources are used during local measurement."""


async def sample(count: int, cycle: bool) -> dict:
    """Force an edit back to rejected bytes before the successful correction."""
    plan, baseline, ledger = fixture(count)
    plan.tasks[0].description = "Export all rows without the filter."
    finish = "Show and export only filtered report 1 rows."
    repairs = (
        ["Hide all filtered rows.", plan.tasks[0].description, finish]
        if cycle
        else [finish]
    )
    provider = Reviewer(plan, repairs)
    request = AIRequest(
        "Implement approved reports.",
        (),
        (
            AISource(
                UUID(int=1),
                "requirements.md",
                "requirement_baseline",
                "text/plain",
                baseline,
            ),
        ),
        TaskPlan,
        "script",
        "probe",
        "medium",
    )
    owners = {row.requirement_id for row in plan.coverage}

    def validate(candidate: TaskPlan) -> None:
        """Require every original outcome and valid task relationships."""
        validate_task_plan(
            candidate,
            owners,
            set(),
            requirement_text=baseline,
            obligations=ledger.criteria,
        )

    actual = await reviewed_draft(
        provider,
        request,
        validate,
        "Verify all outcomes.",
        [],
        None,
        stage="planning",
        max_attempts=5,
        coverage_subjects=lambda p: _plan_review_subjects(p, ledger, []),
    )
    expected = plan.model_copy(deep=True)
    expected.tasks[0].description = finish
    assert actual == expected
    return dict(
        calls=dict(provider.calls),
        review_rows=provider.rows,
        input_bytes=provider.input_bytes,
        response_bytes=provider.response_bytes,
        exact_result=True,
    )
