"""Normalize reviewed implementation tasks for existing work-item persistence.

The JSON bundle remains the immutable plan artifact; task rows and typed dependency
edges make requirement links and prerequisite tasks queryable without a new schema.
"""

from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.rendering import RenderedDeliverable, WorkItemDraft


def render_tasks(bundle: PlanningBundle) -> RenderedDeliverable:
    """Build task work items while preserving requirement and task dependency links."""
    return RenderedDeliverable(
        markdown=bundle.model_dump_json(),
        message_body=(
            f"{bundle.plan.title}: {len(bundle.plan.tasks)} "
            "implementation tasks ready for review."
        ),
        work_items=tuple(
            WorkItemDraft(
                item_type="implementation_task",
                item_key=task.task_id,
                title=task.title,
                description=task.model_dump_json(),
                acceptance_criteria="\n".join(task.acceptance_criteria),
                references=tuple((*task.requirement_ids, *task.test_ids)),
                dependency_keys=tuple(task.requirement_ids),
                prerequisite_keys=tuple(task.depends_on),
            )
            for task in bundle.plan.tasks
        ),
    )
