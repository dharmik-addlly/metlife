"""Document guardrail contracts and construction helpers.

This module marks the document package and exposes its supported public interface to
callers.
"""

from utils.v1.guardrails.document.contracts import (
    DocumentGuardrailResult,
    DocumentRejectedError,
    GuardrailFinding,
    GuardrailVerdict,
)
from utils.v1.guardrails.document.document_guardrail import DocumentGuardrail
from utils.v1.guardrails.document.factory import get_document_guardrail

__all__ = [
    "DocumentGuardrail",
    "DocumentGuardrailResult",
    "DocumentRejectedError",
    "GuardrailFinding",
    "GuardrailVerdict",
    "get_document_guardrail",
]
