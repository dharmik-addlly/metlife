"""Safety guardrails used at untrusted input boundaries.

This module marks the guardrails package and exposes its supported public interface
to callers.
"""

from utils.v1.guardrails.document import (
    DocumentGuardrail,
    DocumentGuardrailResult,
    DocumentRejectedError,
    GuardrailFinding,
    GuardrailVerdict,
    get_document_guardrail,
)

__all__ = [
    "DocumentGuardrail",
    "DocumentRejectedError",
    "DocumentGuardrailResult",
    "GuardrailFinding",
    "GuardrailVerdict",
    "get_document_guardrail",
]
