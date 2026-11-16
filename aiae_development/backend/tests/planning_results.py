"""Explicit provider doubles for requirement-to-task and task-to-screen regressions."""

from core.v1.services.planning.schemas import TaskCriterion, TaskPlan


def task_plan(title="Permission implementation"):
    plan = TaskPlan(
        title=title,
        summary="Implement the approved contact-permission requirement.",
        tasks=[
            dict(
                task_id="TASK-001",
                title="Review permission in the UI",
                requirement_ids=["REQ-001"],
                description="Display permission before contact.",
                acceptance_criteria=["Permission is inspectable before contact."],
                depends_on=["TASK-002"],
                test_ids=["TC-001"],
                data_references=["Mapping pending"],
                ui_impact="screens",
                ui_intent="Review permission and confirm the permitted local action.",
                open_decisions=[],
            ),
            dict(
                task_id="TASK-002",
                title="Enforce backend permission checks",
                requirement_ids=["REQ-001"],
                description="Block contact without permission.",
                acceptance_criteria=["Unknown permission blocks the effect."],
                depends_on=[],
                test_ids=["TC-001"],
                data_references=["Mapping pending"],
                ui_impact="no_ui",
                ui_intent="Backend-only enforcement; no extra screen.",
                open_decisions=[],
            ),
        ],
        coverage=[
            dict(
                requirement_id="REQ-001",
                task_ids=["TASK-001", "TASK-002"],
                rationale="UI review and backend enforcement implement one need.",
            )
        ],
        open_decisions=[],
    )
    for task in plan.tasks:
        task.source_criteria = [
            TaskCriterion(
                requirement_id="REQ-001",
                source_quote="Only contact leads with confirmed consent.",
                acceptance_criteria=task.acceptance_criteria,
            )
        ]
    return TaskPlan.model_validate(plan.model_dump())
