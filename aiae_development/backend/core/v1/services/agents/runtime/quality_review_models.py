"""Structured evidence coverage and behavioral review findings.

These schemas separate capability coverage from comparisons between unresolved
business decisions and the executable behavior asserted by a generated artifact.
"""

import re
from typing import Literal

from pydantic import Field, StrictInt

from core.v1.services.agents.runtime.schemas import (
    RequirementImplementationDetailOutput,
    RequirementScenarioOutput,
    StructuredOutput,
)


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


class StatementMatch(StructuredOutput):
    """An explicit positive judgment bound to one published statement."""

    evidence: str = Field(min_length=1)
    ref: str = Field(min_length=1)


class ReviewGap(ReviewFinding):
    """One negative verdict supplies both the coverage row and the finding."""

    status: Literal["missing", "conflict", "unsupported"]


class ContextGap(ReviewGap):
    """A discrepancy in a published Context section."""

    location: str = Field(
        min_length=1,
        description=(
            "One exact section heading, or ContextPackageOutput for a global issue."
        ),
    )


_SCENARIO_FIELDS = {"G": "given", "W": "when", "T": "then", "R": "coverage_rationale"}
_SCENARIO_CODES = {name: code for code, name in _SCENARIO_FIELDS.items()}


def _story_coordinate(path: str) -> str:
    """Encode visible fields in the coordinate system decoded by _story_pointer."""
    match path.split("/"):
        case ["", "requirements", i, "description"]:
            return f"P{i}"
        case ["", "requirements", i, "implementation_details", j, "detail"]:
            return f"D{i}.{j}"
        case ["", "requirements", i, "exclusions", j]:
            return f"X{i}.{j}"
        case ["", "requirements", i, "acceptance_scenarios", j, field_name]:
            if key := _SCENARIO_CODES.get(field_name):
                return f"{key}{i}.{j}"
    return path


def _story_pointer(ref: str) -> str:
    """Expand exact rule or outcome coordinates before field and owner checks."""
    if re.fullmatch(r"P(0|[1-9][0-9]*)", ref):
        return f"/requirements/{ref[1:]}/description"
    match = re.fullmatch(r"([DXGWTR])(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", ref)
    if not match:
        return ref
    if match[1] == "X":
        return f"/requirements/{match[2]}/exclusions/{match[3]}"
    if match[1] != "D":
        field = _SCENARIO_FIELDS[match[1]]
        return f"/requirements/{match[2]}/acceptance_scenarios/{match[3]}/{field}"
    return f"/requirements/{match[2]}/implementation_details/{match[3]}/detail"


class IndexedReview(StructuredOutput):
    """Avoid retyping quotations and duplicating discrepancies in long reviews."""

    gaps: list[ReviewGap]
    matches: list[StatementMatch]
    decision_checks: list[DecisionCheck]

    def expand(self, *, pointers: bool = False) -> ArtifactQualityReview:
        """Keep positive and negative judgments explicit for the normal gate."""
        return ArtifactQualityReview(
            coverage=[
                *(
                    CoverageCheck(
                        evidence=row.evidence,
                        candidate_location="ref" if pointers else row.ref,
                        candidate_reference=_story_pointer(row.ref)
                        if pointers
                        else None,
                        status="covered",
                        explanation="Matched",
                    )
                    for row in self.matches
                ),
                *(
                    CoverageCheck(
                        evidence=gap.evidence,
                        candidate_location=gap.location,
                        status=gap.status,
                        explanation=gap.issue,
                    )
                    for gap in self.gaps
                ),
            ],
            decision_checks=self.decision_checks,
            findings=[
                ReviewFinding.model_validate(gap.model_dump(exclude={"status"}))
                for gap in self.gaps
            ],
        )


class StoryScenarioReview(IndexedReview):
    """A proposed fix is separate from the verdict on the original story."""

    corrected_index: StrictInt | None = Field(default=None, ge=0)
    corrected_detail: str | None = Field(default=None, min_length=1)
    new_details: list[RequirementImplementationDetailOutput] = Field(
        default_factory=list
    )
    acceptance_scenarios: list[RequirementScenarioOutput] = Field(default_factory=list)


class IndexedContextReview(IndexedReview):
    """Use section-specific locations for Context findings."""

    gaps: list[ContextGap]


class PassageReview(IndexedContextReview):
    """Explicit positive verdicts on original text selected by the draft."""

    confirmed_lines: list[StrictInt]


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

    def defect_anchors(self) -> tuple:
        """Identify the disputed evidence independently of the repair wording.

        Use with an exact candidate and approved-input identity. This is
        only a convergence check. It cannot certify or reuse a verdict.
        """
        coverage = sorted(
            (row.evidence, row.candidate_location, row.status)
            for row in self.coverage
            if row.status != "covered"
        )
        decisions = sorted(
            (
                row.pending_decision,
                row.candidate_location,
                row.status,
                row.candidate_assertion,
            )
            for row in self.decision_checks
            if row.status != "consistent"
        )
        findings = sorted(
            (
                row.item_key or "",
                row.location,
                " ".join(row.evidence.split()).lower(),
                getattr(row, "status", ""),
            )
            for row in self.findings
        )
        return (coverage, decisions, findings)
