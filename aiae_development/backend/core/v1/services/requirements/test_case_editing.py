"""Revise one test case while retaining the prior baseline and its evidence.

Check that scoped changes preserve baseline links and required coverage before
reopening the review.
"""

import re
from dataclasses import replace
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.lifecycle.manual_revision import save_manual_revision
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Artifact, WorkItem
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError

_SECTION = re.compile(r"^## (TC-\d+) · .+\n[\s\S]*?(?=^## |\Z)", re.M)
_CASE_DETAILS = re.compile(r"^- \*\*Preconditions:\*\*\n[\s\S]*?(?=^## |\Z)", re.M)
_BUSINESS_UAT = re.compile(r"^- \*\*Business UAT:\*\* [^\n]+\n?", re.M)
CaseLine = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"^[^\r\n]+$")]


class TestCaseEdit(StrictRequest):
    """Edit an existing test case without changing its traceability."""

    title: Annotated[str, Field(min_length=1, max_length=240, pattern=r"^[^\r\n]+$")]
    preconditions: list[CaseLine] = Field(max_length=50)
    steps: list[CaseLine] = Field(min_length=1, max_length=100)
    expected_result: CaseLine

    @model_validator(mode="after")
    def bound_text_fields(self) -> TestCaseEdit:
        """Limit each multiline field to the size accepted by the stored work item."""
        for label, values in [
            ("Preconditions", self.preconditions),
            ("Steps", self.steps),
        ]:
            if len("\n".join(values)) > 2000:
                raise ValueError(f"{label} must be 2,000 characters or fewer.")
        return self


def _render_change(
    markdown: str, rows: list[WorkItem], case_id: str, edit: TestCaseEdit | None
) -> RenderedDeliverable:
    """Apply a scoped edit or deletion and rebuild the test-case deliverable."""
    sections = {match[1]: match for match in _SECTION.finditer(markdown)}
    case = sections.get(case_id)
    if case is None:
        raise NotFoundError("Test case not found in this version.")
    if set(sections) != {row.item_key for row in rows}:
        raise ConflictError("The saved test cases and their review records differ.")

    def links(section: str) -> tuple[str, ...]:
        """Read the unique requirement IDs from a test-case section."""
        match = re.search(r"^- \*\*Requirements:\*\* (.+)$", section, re.M)
        return (
            tuple(dict.fromkeys(re.findall(r"\bREQ-\d+\b", match[1]))) if match else ()
        )

    drafts = {
        row.item_key: WorkItemDraft(
            item_type=row.item_type,
            item_key=row.item_key,
            title=row.title,
            description=row.description,
            acceptance_criteria=row.acceptance_criteria,
            references=links(sections[row.item_key].group()),
            dependency_keys=links(sections[row.item_key].group()),
        )
        for row in rows
    }
    if edit is None:
        remaining = markdown[: case.start()] + markdown[case.end() :]

        # Read the requirement/scenario fields only. A mention in a test step does
        # not substitute for a coverage link.
        def coverage(value: str) -> set[str]:
            """Collect traceability keys used to compare coverage after the edit."""
            return {
                token
                for line in re.findall(
                    r"^- \*\*(?:Requirements|Scenarios):\*\* (.+)$", value, re.M
                )
                for token in re.findall(r"\bREQ-\d+(?:-SC-\d+)?\b", line)
            }

        remaining_coverage = set().union(
            *(
                coverage(item.group())
                for key, item in sections.items()
                if key != case_id
            )
        )
        missing = coverage(case.group()) - remaining_coverage
        if len(sections) == 1 or missing:
            detail = (
                f" Move coverage for {', '.join(sorted(missing))}"
                " to another test case first."
                if missing
                else ""
            )
            raise ConflictError(
                "This test case is required for baseline coverage." + detail
            )
        del drafts[case_id]
        markdown = remaining
        summary = f"Deleted {case_id} from the new review version."
    else:
        # A changed test case needs a refreshed business projection, not stale steps.
        original = _BUSINESS_UAT.sub("", case.group())
        details = _CASE_DETAILS.search(original)
        if details is None:
            raise ConflictError("This test case uses an unsupported format.")
        preconditions = (
            "\n".join(f"- {value}" for value in edit.preconditions) or "- None recorded"
        )
        steps = "\n".join(
            f"{index}. {step}" for index, step in enumerate(edit.steps, 1)
        )
        replacement = (
            f"## {case_id} · {edit.title}\n"
            + original[original.index("\n") + 1 : details.start()]
            + f"- **Preconditions:**\n{preconditions}\n- **Steps:**\n{steps}\n"
            + f"- **Expected result:** {edit.expected_result}\n\n"
        )
        if replacement.rstrip() == original.rstrip():
            raise BadRequestError("Change at least one field before saving.")
        markdown = markdown[: case.start()] + replacement + markdown[case.end() :]
        draft = drafts[case_id]
        prefix = draft.description.partition("\nPreconditions:\n")[0]
        drafts[case_id] = replace(
            draft,
            title=edit.title,
            description=f"{prefix}\nPreconditions:\n{preconditions}\nSteps:\n{steps}",
            acceptance_criteria=edit.expected_result,
        )
        summary = f"Updated {case_id}. The new version is ready for review."
    return RenderedDeliverable(
        markdown=markdown, message_body=summary, work_items=tuple(drafts.values())
    )


async def revise_test_case(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    case_id: str,
    edit: TestCaseEdit | None,
    storage: ArtifactStorage,
    correlation_id: UUID,
) -> RequirementsArtifactResponse:
    """Save a manual case revision under the normal Test Cases review gate."""

    async def render(
        artifact: Artifact, evidence: ApprovedEvidence
    ) -> RenderedDeliverable:
        """Load the exact test baseline and apply the requested case change."""
        assert evidence.prior is not None
        rows = list(
            await session.scalars(
                select(WorkItem)
                .where(
                    WorkItem.system_version_id == evidence.system_version_id,
                    WorkItem.item_type == "test_scenario",
                    WorkItem.item_revision == artifact.artifact_revision,
                )
                .order_by(WorkItem.item_key)
            )
        )
        return _render_change(str(evidence.prior.source.content), rows, case_id, edit)

    return await save_manual_revision(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        correlation_id,
        kind="test_case_baseline",
        action="edit" if edit else "delete",
        render=render,
    )
