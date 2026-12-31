"""Carry generation results from stage-specific renderers to lifecycle persistence.

The rendered payload contains the artifact text, conversation message, and any work
items associated with the reviewed deliverable.
"""

from dataclasses import dataclass

PENDING_TEST_DECISIONS = (
    "Resolve blocked scenarios or approve an explicit exception before test approval."
)
PENDING_ARCHITECTURE_DECISIONS = (
    "Resolve the open architecture questions before approval."
)


@dataclass(frozen=True, slots=True)
class WorkItemDraft:
    """Store the values that define work item draft."""

    item_type: str
    item_key: str
    title: str
    description: str
    acceptance_criteria: str
    references: tuple[str, ...]
    dependency_keys: tuple[str, ...] = ()
    prerequisite_keys: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderedDeliverable:
    """Define the data and behavior for rendered deliverable."""

    markdown: str
    message_body: str
    work_items: tuple[WorkItemDraft, ...]
    approval_blocker: str | None = None
    test_coverage: dict | None = None
