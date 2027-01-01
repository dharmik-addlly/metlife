"""Validate and render structured Requirements-stage outputs.

The renderer validates stable identifiers, citations and requirement-to-test
relationships in structured model output. It produces deterministic Markdown plus
normalized drafts for persistence.
"""

import json
import re
from collections.abc import Iterable

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import ProviderUnavailableError


class RequirementsRenderer:
    """Define the data and behavior for requirements renderer."""

    @staticmethod
    def requirements(
        output: object,
        evidence: ApprovedEvidence,
        *,
        change_request_id: str | None = None,
    ) -> RenderedDeliverable:
        """Build the governed requirements for requirements renderer."""
        if not isinstance(output, RequirementsBaselineOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        RequirementsRenderer._require_unique(
            item.requirement_id for item in output.requirements
        )
        canonical = f"{evidence.source.display_name} | {evidence.artifact_id}"
        evidence_label = "[Approved Context Package]"
        if change_request_id:
            canonical = f"Conversation change request | {change_request_id}"
            evidence_label = f"[{canonical}]"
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
                    *(
                        [f"- **AIAE recommendation:** {item.priority_recommendation}"]
                        if item.priority_recommendation
                        else []
                    ),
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
        lines = ["# Acceptance Test Case Baseline", ""]
        if output.retirements:
            lines.extend(["## Case revisions", ""])
            for entry in output.retirements:
                change = (
                    f"replaced by {entry.replacement_case_id}"
                    if entry.replacement_case_id
                    else "retired"
                )
                lines.append(
                    f"- {entry.prior_case_id} {change}. "
                    + " ".join(entry.reason.split())
                )
            lines.append("")
        drafts: list[WorkItemDraft] = []
        referenced_requirement_ids: set[str] = set()
        referenced_scenario_ids: set[str] = set()
        for item in output.cases:
            if (
                len(item.requirement_ids) != 1
                or item.requirement_ids[0] not in requirement_ids
            ):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Give {item.case_id} exactly one approved owning requirement."
                )
                raise error
            valid_scenarios = {
                key
                for key in scenario_ids
                if key.startswith(f"{item.requirement_ids[0]}-SC-")
            }
            if not set(item.scenario_ids).issubset(valid_scenarios):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Use only approved scenarios of {item.requirement_ids[0]} "
                    f"for {item.case_id}: " + ", ".join(sorted(valid_scenarios)) + "."
                )
                raise error
            referenced_requirement_ids.update(item.requirement_ids)
            referenced_scenario_ids.update(item.scenario_ids)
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
                    f"- **Audience:** {item.audience}",
                    *(
                        [f"- **Business workflow:** {item.business_workflow}"]
                        if item.audience == "business" and item.business_workflow
                        else []
                    ),
                    *(
                        [f"- **Business UAT:** {item.business_uat.model_dump_json()}"]
                        if item.business_uat is not None
                        else []
                    ),
                    *(
                        [
                            "- **Prerequisite records:** "
                            + json.dumps(
                                item.prerequisite_records, ensure_ascii=False
                            )
                        ]
                        if item.prerequisite_records
                        else []
                    ),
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
        missing_ids = (requirement_ids - referenced_requirement_ids) | (
            scenario_ids - referenced_scenario_ids
        )
        if missing_ids:
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Restore executable coverage for: "
                + ", ".join(sorted(missing_ids))
                + "."
            )
            raise error
        return RequirementsRenderer._finish(
            lines,
            drafts,
            title="Acceptance Test Case Baseline",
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
            error.detail = render_prompt(
                "requirements/rendering_messages", "story_format_correction"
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
