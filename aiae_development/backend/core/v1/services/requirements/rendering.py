"""Validate and render structured Requirements-stage outputs.

The renderer validates stable identifiers, citations and requirement-to-test
relationships in structured model output. It produces deterministic Markdown plus
normalized drafts for persistence.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.requirements.evidence_service import ApprovedEvidence
from utils.v1.constant import MAX_MESSAGE_BODY_LENGTH
from utils.v1.errors import ProviderUnavailableError

_REQUIRED_CASE_CATEGORIES = {
    "positive",
    "negative",
    "boundary",
    "failure",
    "consent",
    "permission",
    "recovery",
}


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


@dataclass(frozen=True, slots=True)
class RenderedDeliverable:
    """Define the data and behavior for rendered deliverable."""

    markdown: str
    work_items: tuple[WorkItemDraft, ...]


class RequirementsRenderer:
    """Define the data and behavior for requirements renderer."""

    @staticmethod
    def requirements(
        output: object,
        evidence: ApprovedEvidence,
    ) -> RenderedDeliverable:
        """Build the governed requirements for requirements renderer."""
        if not isinstance(output, RequirementsBaselineOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        RequirementsRenderer._require_unique(
            item.requirement_id for item in output.requirements
        )
        canonical = f"{evidence.source.display_name} | {evidence.artifact_id}"
        lines = ["# Requirement Baseline", ""]
        drafts: list[WorkItemDraft] = []
        for item in output.requirements:
            references = RequirementsRenderer._references(
                item.source_references,
                canonical,
            )
            criteria = "\n".join(f"- {value}" for value in item.acceptance_criteria)
            exclusions = (
                "\n".join(f"- {value}" for value in item.exclusions)
                or "- None recorded"
            )
            lines.extend(
                [
                    f"## {item.requirement_id} · {item.title}",
                    "",
                    f"- **Type:** {item.requirement_type}",
                    f"- **Priority:** {item.priority}",
                    f"- **Description:** {item.description}",
                    f"- **Evidence:** {' '.join(references)}",
                    "- **Acceptance criteria:**",
                    criteria,
                    "- **Exclusions:**",
                    exclusions,
                    "",
                ]
            )
            drafts.append(
                WorkItemDraft(
                    item_type="requirement",
                    item_key=item.requirement_id,
                    title=item.title,
                    description=(
                        f"Type: {item.requirement_type}\nPriority: {item.priority}\n"
                        f"{item.description}\nExclusions:\n{exclusions}"
                    ),
                    acceptance_criteria=criteria,
                    references=tuple(references),
                )
            )
        RequirementsRenderer._append_list(lines, "Assumptions", output.assumptions)
        RequirementsRenderer._append_list(
            lines, "Open questions", output.open_questions
        )
        return RequirementsRenderer._finish(lines, drafts)

    @staticmethod
    def test_cases(
        output: object,
        requirement_ids: set[str],
    ) -> RenderedDeliverable:
        """Build the governed test cases for cases."""
        if not isinstance(output, TestCaseBaselineOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        RequirementsRenderer._require_unique(item.case_id for item in output.cases)
        categories = {item.category for item in output.cases}
        if not _REQUIRED_CASE_CATEGORIES.issubset(categories):
            raise ProviderUnavailableError("provider_invalid_response")
        lines = ["# Test and Draft UAT Case Baseline", ""]
        drafts: list[WorkItemDraft] = []
        for item in output.cases:
            if not set(item.requirement_ids).issubset(requirement_ids):
                raise ProviderUnavailableError("provider_invalid_response")
            preconditions = "\n".join(f"- {value}" for value in item.preconditions)
            if not preconditions:
                preconditions = "- None recorded"
            steps = "\n".join(
                f"{index}. {value}" for index, value in enumerate(item.steps, 1)
            )
            lines.extend(
                [
                    f"## {item.case_id} · {item.title}",
                    "",
                    f"- **Requirements:** {', '.join(item.requirement_ids)}",
                    f"- **Category:** {item.category}",
                    f"- **Mandatory:** {'Yes' if item.mandatory else 'No'}",
                    "- **Preconditions:**",
                    preconditions,
                    "- **Steps:**",
                    steps,
                    f"- **Expected result:** {item.expected_result}",
                    "",
                ]
            )
            drafts.append(
                WorkItemDraft(
                    item_type="test_scenario",
                    item_key=item.case_id,
                    title=item.title,
                    description=(
                        f"Category: {item.category}\nMandatory: {item.mandatory}\n"
                        f"Requirements: {', '.join(item.requirement_ids)}\n"
                        f"Preconditions:\n{preconditions}\nSteps:\n{steps}"
                    ),
                    acceptance_criteria=item.expected_result,
                    references=tuple(item.requirement_ids),
                    dependency_keys=tuple(item.requirement_ids),
                )
            )
        return RequirementsRenderer._finish(lines, drafts)

    @staticmethod
    def _references(values: list[str], canonical: str) -> list[str]:
        """Normalize and return references for requirements renderer."""
        if not values:
            raise ProviderUnavailableError("provider_invalid_response")
        return [f"[{canonical}]"]

    @staticmethod
    def _require_unique(values: Iterable[str]) -> None:
        """Require unique before allowing the operation to continue."""
        identifiers = list(values)
        if len(identifiers) != len(set(identifiers)):
            raise ProviderUnavailableError("provider_invalid_response")

    @staticmethod
    def _append_list(lines: list[str], heading: str, values: list[str]) -> None:
        """Record list in the authoritative store."""
        lines.extend((f"## {heading}", ""))
        lines.extend(f"- {value}" for value in values)
        if not values:
            lines.append("- None recorded")
        lines.append("")

    @staticmethod
    def _finish(lines: list[str], drafts: list[WorkItemDraft]) -> RenderedDeliverable:
        """Finish and validate the rendered requirements renderer."""
        markdown = "\n".join(lines).strip()
        if len(markdown) > MAX_MESSAGE_BODY_LENGTH:
            raise ProviderUnavailableError("provider_invalid_response")
        return RenderedDeliverable(markdown, tuple(drafts))
