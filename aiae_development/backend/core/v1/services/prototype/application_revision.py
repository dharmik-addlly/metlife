"""Repair an existing prototype through bounded edits to its HTML, CSS and script.

Bind revisions to the current source hash and require exact anchors so a repair
preserves the approved plan and unrelated interface behavior.
"""

import hashlib
import re
from dataclasses import replace

from pydantic import Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypeModel
from utils.v1.errors import ProviderUnavailableError


class InvalidApplicationRevisionError(ProviderUnavailableError):
    """The returned patch cannot be replayed on its exact source document."""

    def __init__(self, detail: str) -> None:
        """Keep the invalid edit diagnostic available for the next repair."""
        super().__init__("provider_invalid_response")
        self.detail = detail


def has_document_end(html: str) -> bool:
    """Distinguish a complete document boundary from truncated repair input."""
    return re.search(r"</html\s*>\s*\Z", html, re.I) is not None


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
        system_instruction=render_prompt(
            "interactive_prototype/application_revision_messages",
            "for_this_repair_return_only_prototypeapplicationrevision_not",
            request_system_instruction=request.system_instruction,
        ),
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "interactive_prototype/application_revision_messages",
                    "current_authoritative_repair_base_untrusted_implementation_not",
                    encode_hexdigest=hashlib.sha256(
                        candidate.html.encode()
                    ).hexdigest(),
                    candidate_html=candidate.html,
                ),
            ),
        ),
        prompt_version=request.prompt_version + "-anchored-repair-v3",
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
    raise InvalidApplicationRevisionError(detail)
