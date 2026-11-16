"""Validate and render structured Requirements-stage outputs.

The renderer validates stable identifiers, citations and requirement-to-test
relationships in structured model output. It produces deterministic Markdown plus
normalized drafts for persistence.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.requirements.evidence_service import ApprovedEvidence
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import ProviderUnavailableError

_CORE_CASE_CATEGORIES = {
    "positive",
    "negative",
    "boundary",
    "edge",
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
    prerequisite_keys: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderedDeliverable:
    """Define the data and behavior for rendered deliverable."""

    markdown: str
    message_body: str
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
        evidence_label = "[Approved Context Package]"
        lines = ["# Requirement Story Baseline", ""]
        drafts: list[WorkItemDraft] = []
        all_scenario_ids: list[str] = []
        for item in output.requirements:
            RequirementsRenderer._require_story_format(item.description)
            scenario_ids = [
                scenario.scenario_id for scenario in item.acceptance_scenarios
            ]
            RequirementsRenderer._require_unique(scenario_ids)
            expected_prefix = f"{item.requirement_id}-SC-"
            if any(not value.startswith(expected_prefix) for value in scenario_ids):
                raise ProviderUnavailableError("provider_invalid_response")
            all_scenario_ids.extend(scenario_ids)
            scenario_types = {
                scenario.scenario_type for scenario in item.acceptance_scenarios
            }
            if not _CORE_CASE_CATEGORIES.issubset(scenario_types):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"{item.requirement_id} is missing scenario categories: "
                    f"{sorted(_CORE_CASE_CATEGORIES - scenario_types)}. "
                    "Use positive, negative, boundary and edge for the core cases; "
                    "permission or consent labels do not replace these categories. "
                    "Preserve every other story and its stable ID."
                )
                raise error
            references = RequirementsRenderer._references(
                item.source_references,
                canonical,
            )
            implementation_details = "\n".join(
                (
                    f"- **{detail.area.replace('_', ' ').title()} "
                    f"({detail.status.replace('_', ' ')}):** {detail.detail}"
                )
                for detail in item.implementation_details
            )
            dependencies = (
                "\n".join(f"- {value}" for value in item.dependencies)
                or "- None recorded"
            )
            criteria = "\n".join(
                (
                    f"### {scenario.scenario_id} · "
                    f"{scenario.scenario_type.title()} · {scenario.title}\n\n"
                    f"- **Coverage status:** {scenario.coverage_status}\n"
                    f"- **Coverage rationale:** {scenario.coverage_rationale}\n"
                    f"- **Given:** {scenario.given}\n"
                    f"- **When:** {scenario.when}\n"
                    f"- **Then:** {scenario.then}"
                )
                for scenario in item.acceptance_scenarios
            )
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
                    f"- **Evidence:** {evidence_label}",
                    "- **Implementation details:**",
                    implementation_details,
                    "- **Dependencies:**",
                    dependencies,
                    "",
                    "### Acceptance scenarios",
                    "",
                    criteria,
                ]
            )
            if item.exclusions:
                lines.extend(("- **Exclusions:**", exclusions))
            lines.append("")
            drafts.append(
                WorkItemDraft(
                    item_type="requirement",
                    item_key=item.requirement_id,
                    title=item.title,
                    description=(
                        f"Type: {item.requirement_type}\nPriority: {item.priority}\n"
                        f"{item.description}\nImplementation details:\n"
                        f"{implementation_details}\nDependencies:\n{dependencies}\n"
                        f"Exclusions:\n{exclusions}"
                    ),
                    acceptance_criteria=criteria,
                    references=tuple(references),
                )
            )
        RequirementsRenderer._require_unique(all_scenario_ids)
        RequirementsRenderer._append_list(lines, "Assumptions", output.assumptions)
        RequirementsRenderer._append_list(
            lines, "Open questions", output.open_questions
        )
        lines.extend(
            ("## Evidence Source", "", f"- {evidence_label}: [{canonical}]", "")
        )
        return RequirementsRenderer._finish(
            lines,
            drafts,
            title="Requirement Story Baseline",
        )

    @staticmethod
    def test_cases(
        output: object,
        requirement_ids: set[str],
        scenario_ids: set[str],
    ) -> RenderedDeliverable:
        """Build the governed test cases for cases."""
        if not isinstance(output, TestCaseBaselineOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        RequirementsRenderer._require_unique(item.case_id for item in output.cases)
        lines = ["# Test and Draft UAT Case Baseline", ""]
        drafts: list[WorkItemDraft] = []
        referenced_requirement_ids: set[str] = set()
        referenced_scenario_ids: set[str] = set()
        coverage: dict[str, set[str]] = {
            requirement_id: set() for requirement_id in requirement_ids
        }
        for item in output.cases:
            if not set(item.requirement_ids).issubset(requirement_ids):
                raise ProviderUnavailableError("provider_invalid_response")
            if not set(item.scenario_ids).issubset(scenario_ids):
                raise ProviderUnavailableError("provider_invalid_response")
            if any(
                not any(
                    scenario_id.startswith(f"{requirement_id}-SC-")
                    for requirement_id in item.requirement_ids
                )
                for scenario_id in item.scenario_ids
            ):
                raise ProviderUnavailableError("provider_invalid_response")
            referenced_requirement_ids.update(item.requirement_ids)
            referenced_scenario_ids.update(item.scenario_ids)
            for requirement_id in item.requirement_ids:
                coverage[requirement_id].add(item.category)
            preconditions = "\n".join(f"- {value}" for value in item.preconditions)
            if not preconditions:
                preconditions = "- None recorded"
            steps = "\n".join(
                f"{index}. {re.sub(r'^\s*\d+[.)]\s+', '', value)}"
                for index, value in enumerate(item.steps, 1)
            )
            lines.extend(
                [
                    f"## {item.case_id} · {item.title}",
                    "",
                    f"- **Requirements:** {', '.join(item.requirement_ids)}",
                    f"- **Scenarios:** {', '.join(item.scenario_ids)}",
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
                        f"Scenarios: {', '.join(item.scenario_ids)}\n"
                        f"Preconditions:\n{preconditions}\nSteps:\n{steps}"
                    ),
                    acceptance_criteria=item.expected_result,
                    references=tuple(item.requirement_ids),
                    dependency_keys=tuple(item.requirement_ids),
                )
            )
        if referenced_requirement_ids != requirement_ids:
            raise ProviderUnavailableError("provider_invalid_response")
        if referenced_scenario_ids != scenario_ids:
            raise ProviderUnavailableError("provider_invalid_response")
        if any(
            not _CORE_CASE_CATEGORIES.issubset(categories)
            for categories in coverage.values()
        ):
            missing = {
                requirement_id: sorted(_CORE_CASE_CATEGORIES - categories)
                for requirement_id, categories in coverage.items()
                if not _CORE_CASE_CATEGORIES.issubset(categories)
            }
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Test coverage is missing mandatory core categories: "
                f"{missing}. Add those cases without replacing supported consent, "
                "permission, failure, or recovery cases. Preserve all requirement "
                "and acceptance-scenario coverage."
            )
            raise error
        return RequirementsRenderer._finish(
            lines,
            drafts,
            title="Test and Draft UAT Case Baseline",
        )

    @staticmethod
    def _references(values: list[str], canonical: str) -> list[str]:
        """Normalize and return references for requirements renderer."""
        if not values:
            raise ProviderUnavailableError("provider_invalid_response")
        return [f"[{canonical}]"]

    @staticmethod
    def _require_story_format(description: str) -> None:
        """Require one correctly formed user story."""
        story = " ".join(description.casefold().split())
        starts_with_actor = story.startswith("as ")
        want_at = story.find(" i want ")
        value_at = story.find(" so that ")
        if not starts_with_actor or want_at < 0 or value_at <= want_at:
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "A story description must state its actor, capability and value: "
                "As <actor>, I want <capability>, so that <value>. "
                "Correct the description while preserving story IDs and scope."
            )
            raise error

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
    def _finish(
        lines: list[str],
        drafts: list[WorkItemDraft],
        *,
        title: str,
    ) -> RenderedDeliverable:
        """Finish and validate the rendered requirements renderer."""
        markdown = "\n".join(lines).strip()
        if len(markdown.encode("utf-8")) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
            raise ProviderUnavailableError("provider_invalid_response")
        message_lines = [
            f"# {title}",
            "",
            (
                f"Generated {len(drafts)} detailed items in the attached "
                "baseline artifact."
            ),
            "",
            *[f"- {draft.item_key} · {draft.title}" for draft in drafts],
        ]
        message_body = "\n".join(message_lines)
        return RenderedDeliverable(markdown, message_body, tuple(drafts))
