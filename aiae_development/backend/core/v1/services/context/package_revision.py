"""Repair specific context statements without regenerating unrelated evidence.

Preserve unaffected claims and citations, reject stale anchors, and validate the
assembled package before its complete independent evidence review.
"""

import hashlib
from collections.abc import Callable
from dataclasses import replace

from pydantic import Field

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
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    StructuredOutput,
)
from utils.v1.errors import ProviderUnavailableError


class StatementEdit(StructuredOutput):
    """Append, replace or retract one exact statement under a named topic."""

    heading: str
    old_text: str | None
    statement: ContextPackageStatementOutput | None


class PackageRevision(StructuredOutput):
    """Let the model choose the minimal evidence-backed corrections."""

    edits: list[StatementEdit] = Field(min_length=1, max_length=40)


def apply_revision(
    package: ContextPackageOutput, revision: PackageRevision
) -> ContextPackageOutput:
    """Reject uncertain anchors; retain all sections and untouched statements."""
    candidate = package.model_copy(deep=True)
    for edit in revision.edits:
        sections = [s for s in candidate.sections if s.heading == edit.heading]
        if not sections and edit.old_text is None and edit.statement is not None:
            candidate.sections.append(
                ContextPackageSectionOutput(
                    heading=edit.heading, statements=[edit.statement]
                )
            )
            continue
        if len(sections) != 1:
            raise ValueError("Choose an exact existing section heading.")
        statements = sections[0].statements
        if edit.old_text is None:
            if edit.statement is None:
                raise ValueError("Appending requires a statement.")
            if edit.statement.text in {s.text for s in statements}:
                raise ValueError("Do not append an existing statement.")
            statements.append(edit.statement)
        else:
            matches = [i for i, s in enumerate(statements) if s.text == edit.old_text]
            if len(matches) != 1:
                raise ValueError("old_text must uniquely match an existing statement.")
            if edit.statement is None:
                del statements[matches[0]]
            else:
                statements[matches[0]] = edit.statement
    if candidate == package:
        raise ValueError("Revision must correct the observed finding.")
    return candidate


async def revise_package(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: str,
    validate: Callable[[AIResult], object],
) -> AIResult:
    """Repair selected statements; retain full citation validation and review."""
    revision_request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REPAIR),
        response_schema=PackageRevision,
        prompt_version=request.prompt_version + "-statement-repair-v2",
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "context/package_revision_messages",
                    "current_package",
                    package_model_dump_json=package.model_dump_json(),
                    findings=findings,
                ),
            ),
        ),
    )
    for attempt in range(3):
        result = None
        try:
            result = await provider.generate(revision_request)
            edits = PackageRevision.model_validate(result.output)
            candidate = apply_revision(package, edits)
            assembled = replace(
                result,
                output=candidate,
                response_hash=hashlib.sha256(
                    candidate.model_dump_json().encode()
                ).hexdigest(),
            )
            validate(assembled)
            return assembled
        except (ValueError, ProviderUnavailableError) as error:
            if attempt == 2 or (
                isinstance(error, ProviderUnavailableError)
                and error.error_code != "provider_invalid_response"
            ):
                raise
            revision_request = replace(
                revision_request,
                messages=(
                    *revision_request.messages,
                    *(
                        (
                            AIMessage(
                                role="assistant", text=result.output.model_dump_json()
                            ),
                        )
                        if result is not None
                        else ()
                    ),
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "context/package_revision_messages",
                            "correct_this_rejected_edit",
                            str_error=getattr(error, "detail", str(error)),
                        ),
                    ),
                ),
            )
    raise AssertionError("unreachable")
