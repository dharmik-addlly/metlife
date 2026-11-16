"""Enforce the byte budget for grounded model-message collections.

Context workflows use this boundary immediately before provider calls so formal
answers and generated summaries cannot create an unexpectedly unbounded prompt.
"""

from collections.abc import Iterable

from core.v1.services.agents.runtime.contracts import AIMessage
from utils.v1.errors import ProviderUnavailableError


def require_message_budget(messages: Iterable[AIMessage], max_bytes: int) -> None:
    """Reject an oversized message set before it reaches a model provider."""
    if sum(len(message.text.encode("utf-8")) for message in messages) > max_bytes:
        raise ProviderUnavailableError("source_evidence_too_dense")


__all__ = ["require_message_budget"]
