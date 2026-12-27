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
            "Exact affected identifier from this stage's review subjects. "
            "Use null for a global or unassignable finding."
        ),
    )
    location: str = Field(min_length=1)
    issue: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    correction: str = Field(min_length=1)
    severity: Literal["blocker", "material", "minor"]
    confidence: Literal["high", "medium", "low"]
    repair_source_ids: list[str] | None = Field(
        default=None,
        exclude_if=lambda ids: ids is None,
        description=(
            "For a local correction, list every supplemental document "
            "artifact ID needed. Use null if uncertain or all evidence is needed."
        ),
    )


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
        "when available. The host resolves it to the original field or code excerpt.",
    )

    @property
    def coverage_correction(self) -> str:
        """Keep inferred findings identifiable when a saved review is resumed."""
        return f"Resolve the {self.status} coverage item without inventing policy."


class DecisionCheck(StructuredOutput):
    """Compare an executable assertion with the decision it depends on."""

    pending_decision: str = Field(min_length=1)
    candidate_assertion: str = Field(min_length=1)
    candidate_location: str = Field(min_length=1)
    status: Literal["consistent", "unsupported", "conflict"]
    explanation: str = Field(min_length=1)

    @property
    def decision_correction(self) -> str:
        """Use the recorded answer or retain the open decision."""
        return (
            "Use the recorded answer when available. Keep behavior "
            "conditional while a required decision is open. Revise: "
            + self.candidate_assertion
        )


class ArtifactQualityReview(StructuredOutput):
    """Return only material correctness or completeness findings."""

    coverage: list[CoverageCheck] = Field(min_length=1)
    decision_checks: list[DecisionCheck]
    findings: list[ReviewFinding]


class SubjectVerdict(StructuredOutput):
    """Judge one indexed claim whose exact location the host already knows."""

    evidence: str = Field(min_length=1)
    status: Literal["covered", "missing", "conflict", "unsupported"]
    explanation: str = Field(min_length=1)


class SubjectReview(StructuredOutput):
    """Carry the same material findings and decisions with smaller coverage rows."""

    coverage: list[SubjectVerdict] = Field(min_length=1)
    decision_checks: list[DecisionCheck]
    findings: list[ReviewFinding]

    def expand(self) -> ArtifactQualityReview:
        """Restore the canonical representation before the normal binding checks."""
        return ArtifactQualityReview(
            coverage=[
                CoverageCheck(candidate_location=row.evidence, **row.model_dump())
                for row in self.coverage
            ],
            decision_checks=self.decision_checks,
            findings=self.findings,
        )


class ArchitectureSubjectReview(SubjectReview):
    """Keep requirement quotations separate from host-bound component verdicts."""

    requirements: list[CoverageCheck] = Field(min_length=1)

    def expand(self) -> ArtifactQualityReview:
        """Restore the complete coverage ledger before binding or validation."""
        review = super().expand()
        review.coverage.extend(self.requirements)
        return review


class CoverageCorrection(CoverageCheck):
    """Replace one coverage row while retaining its source evidence."""

    coverage_index: int = Field(ge=0)


class ReviewCoveragePatch(StructuredOutput):
    """Return only the requested citation corrections and missing verdicts."""

    corrections: list[CoverageCorrection]
    missing_coverage: list[CoverageCheck]


class ScopedRepairReview(StructuredOutput):
    """Keep only the evidence and findings relevant to one repair target."""

    coverage: list[CoverageCheck]
    decision_checks: list[DecisionCheck]
    findings: list[ReviewFinding]
