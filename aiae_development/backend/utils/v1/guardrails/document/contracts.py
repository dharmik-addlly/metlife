"""Shared contracts for deterministic document guardrails."""

from dataclasses import dataclass
from enum import StrEnum


class GuardrailVerdict(StrEnum):
    CLEAN = "clean"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class GuardrailFinding:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class DocumentGuardrailResult:
    verdict: GuardrailVerdict
    guardrail: str
    findings: tuple[GuardrailFinding, ...] = ()


class DocumentRejectedError(ValueError):
    """Raised when uploaded content violates a safety rule."""

    def __init__(self, finding: GuardrailFinding) -> None:
        self.finding = finding
        super().__init__(finding.message)
