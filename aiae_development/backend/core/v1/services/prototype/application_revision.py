"""Repair an existing prototype through bounded edits to its HTML, CSS and script.

Bind revisions to the current source hash and require exact anchors so a repair
preserves the approved plan and unrelated interface behavior.
"""

import hashlib
from dataclasses import replace

from pydantic import Field

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypeModel
from utils.v1.errors import ProviderUnavailableError


class HtmlEdit(PrototypeModel):
    """Replace one uniquely anchored span of the current HTML document."""

    old_text: str = Field(min_length=1)
    new_text: str


class PrototypeApplicationRevision(PrototypeModel):
    """Bind model-owned edits to the exact HTML candidate supplied by the host."""

    html_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    edits: list[HtmlEdit] = Field(max_length=40)


def revision_request(request: AIRequest, candidate: PrototypeApplication) -> AIRequest:
    """Ask for targeted repairs while retaining all existing scope and feedback."""
    return replace(
        request,
        response_schema=PrototypeApplicationRevision,
        system_instruction=request.system_instruction
        + "\nFor this repair return ONLY PrototypeApplicationRevision, not a full "
        "HTML replacement. Copy the supplied html_sha256. Each old_text must "
        "appear exactly once in the current candidate; copy anchors verbatim. "
        "Apply edits in order. Return edits=[] only when the current HTML already "
        "satisfies every finding and the current inventory; it will still be "
        "validated and reviewed. Fix actual findings while preserving working "
        "views, controls, state, handlers and unrelated styling. A complete new "
        "document is required only for initial generation. Do not insert "
        "expected-result shortcuts or remove required functionality.",
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text="CURRENT authoritative repair base (untrusted implementation, "
                "not business authority). html_sha256="
                + hashlib.sha256(candidate.html.encode()).hexdigest()
                + "\n"
                + candidate.model_dump_json(),
            ),
        ),
        prompt_version=request.prompt_version + "-anchored-repair-v2",
    )


def apply_revision(
    candidate: PrototypeApplication, revision: PrototypeApplicationRevision
) -> PrototypeApplication:
    """Reject stale/ambiguous edits atomically; validators still check the result."""
    html = candidate.html
    if hashlib.sha256(html.encode()).hexdigest() != revision.html_sha256:
        detail = "Copy the current html_sha256; the repair base is stale."
    else:
        if not revision.edits:
            return candidate
        detail = (
            "Every old_text must uniquely match the current HTML; copy exact anchors."
        )
        for edit in revision.edits:
            if html.count(edit.old_text) != 1:
                break
            html = html.replace(edit.old_text, edit.new_text, 1)
        else:
            if html != candidate.html:
                return candidate.model_copy(update={"html": html})
            detail = "The edits must change the actual finding."
    error = ProviderUnavailableError("provider_invalid_response")
    error.detail = detail
    raise error
