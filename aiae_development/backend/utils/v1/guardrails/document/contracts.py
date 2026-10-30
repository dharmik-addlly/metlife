"""Shared contracts for deterministic document guardrails.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from dataclasses import dataclass
from enum import StrEnum


class GuardrailVerdict(StrEnum):
    """List the supported values for guardrail verdict."""

    CLEAN = "clean"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class GuardrailFinding:
    """Define the data and behavior for guardrail finding."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class DocumentGuardrailResult:
    """Store the values that define document guardrail result."""

    verdict: GuardrailVerdict
    guardrail: str
    findings: tuple[GuardrailFinding, ...] = ()


class DocumentRejectedError(ValueError):
    """Raised when uploaded content violates a safety rule."""

    def __init__(self, finding: GuardrailFinding) -> None:
        """Initialize the document rejected error with its required dependencies."""
        self.finding = finding
        super().__init__(finding.message)
