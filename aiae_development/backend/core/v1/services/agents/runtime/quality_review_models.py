"""Structured evidence coverage and behavioral review findings.

These schemas separate capability coverage from comparisons between unresolved
business decisions and the executable behavior asserted by a generated artifact.
"""

from typing import Literal

from pydantic import Field

from core.v1.services.agents.runtime.schemas import StructuredOutput


class ReviewFinding(StructuredOutput):
    """Describe a material defect with enough evidence to repair it."""

    item_key: str | None = Field(
        default=None,
        description=(
            "Exact REQ or test-case identifier affected by this finding; null only "
            "when the defect applies to the complete artifact."
        ),
    )
    location: str = Field(min_length=1)
    issue: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    correction: str = Field(min_length=1)
    severity: Literal["blocker", "material", "minor"]
    confidence: Literal["high", "medium", "low"]


class CoverageCheck(StructuredOutput):
    """Make the evidence comparison inspectable instead of an unexplained pass."""

    evidence: str = Field(min_length=1)
    candidate_location: str = Field(min_length=1)
    status: Literal["covered", "missing", "conflict", "unsupported"]
    explanation: str = Field(min_length=1)
    candidate_quote: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "Exact contiguous candidate text supporting a covered verdict, "
            "not the source evidence or your own paraphrase. Null when missing "
            "or when a host-provided candidate_reference is selected."
        ),
    )
    candidate_reference: str | None = Field(
        default=None,
        min_length=1,
        description="Exact host-provided source reference for this coverage item, "
        "when available. The host resolves it to the original code excerpt.",
    )


class DecisionCheck(StructuredOutput):
    """Compare an executable assertion with the decision it depends on."""

    pending_decision: str = Field(min_length=1)
    candidate_assertion: str = Field(min_length=1)
    candidate_location: str = Field(min_length=1)
    status: Literal["consistent", "unsupported", "conflict"]
    explanation: str = Field(min_length=1)


class ArtifactQualityReview(StructuredOutput):
    """Return only material correctness or completeness findings."""

    coverage: list[CoverageCheck] = Field(min_length=1)
    decision_checks: list[DecisionCheck]
    findings: list[ReviewFinding]


class ScopedRepairReview(StructuredOutput):
    """Keep only the evidence and findings relevant to one repair target."""

    coverage: list[CoverageCheck]
    decision_checks: list[DecisionCheck]
    findings: list[ReviewFinding]
