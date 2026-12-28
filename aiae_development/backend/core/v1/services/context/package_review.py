"""Bound Context repairs to reviewed evidence and verify the actual edits.

Keep the original citation paths when limiting review to changed sections.
Only reuse earlier checks for statements that remain unchanged.
"""

import re
from dataclasses import dataclass, replace

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    ArtifactQualityReview,
    QualityReviewError,
    candidate_pointer,
    source_need_inventory,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.context.package_revision import present_case_ids

_LOCATION = re.compile(r"/sections/(\d{1,6})(?:/statements(?:/(\d{1,6})(?:/text)?)?)?")
_IDENTIFIER = re.compile(r"\b[A-Z][A-Z0-9_]*(?:-[A-Z0-9]+)*-?\d+\b")
_REFERENCE_ID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
_MAX_LOCAL_EDITS = 6


def _section(package: ContextPackageOutput, location: str) -> int | None:
    """Accept equivalent pointers or one exact, unambiguous section heading."""
    headings = {i for i, s in enumerate(package.sections) if s.heading == location}
    pointer = candidate_pointer(location, ContextPackageOutput.__name__)
    if match := _LOCATION.fullmatch(pointer):
        i = int(match[1])
        if headings - {i}:
            return None
        if i < len(package.sections) and (
            match[2] is None or int(match[2]) < len(package.sections[i].statements)
        ):
            return i
        return None
    return headings.pop() if len(headings) == 1 else None


def _visible(package: ContextPackageOutput, sections: set[int]) -> ContextPackageOutput:
    """Preserve citation paths while omitting unrelated bodies."""
    return ContextPackageOutput(
        sections=[
            s if i in sections else s.model_copy(update={"statements": []})
            for i, s in enumerate(package.sections)
        ]
    )


def _references(package: ContextPackageOutput) -> set[str]:
    """Collect distinct evidence references from the visible statements."""
    return {
        ref
        for section in package.sections
        for row in section.statements
        for ref in row.source_references
    }


def _statements(
    package: ContextPackageOutput | None,
) -> dict[tuple[str, str, str], str]:
    """Index visible claims independently of citation labels and the source register."""
    if package is None:
        return {}
    return {
        (
            " ".join(section.heading.split()),
            row.classification,
            " ".join(row.text.split()),
        ): f"/sections/{i}/statements/{j}/text"
        for i, section in enumerate(package.sections)
        for j, row in enumerate(section.statements)
    }


@dataclass(frozen=True)
class ContextChange:
    """Bind a reviewer's request to the edits that would actually be published."""

    changed_paths: list[str]
    removed: list[tuple[str, str, str]]

    @classmethod
    def between(
        cls, before: ContextPackageOutput | None, after: ContextPackageOutput
    ) -> ContextChange:
        """Compare against the saved package, including after a repair or resume."""
        previous, current = _statements(before), _statements(after)
        return cls(
            [path for key, path in current.items() if key not in previous],
            [key for key in previous if key not in current],
        )

    def require_proof(self, review: ArtifactQualityReview) -> None:
        """A valid quote from an untouched row cannot verify a new requirement."""
        for row in review.coverage:
            match = COVERAGE_ID.match(row.evidence)
            if (
                match
                and match[1] == "CONTEXT-CHANGE"
                and row.status == "covered"
                and row.candidate_quote
                and (
                    not self.changed_paths
                    or row.candidate_location in self.changed_paths
                )
            ):
                return
        raise QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="CONTEXT-CHANGE",
                        candidate_location="ContextPackageOutput",
                        status="missing",
                        explanation=(
                            "Apply the current change in the relevant statements "
                            "and verify it with a quote from the actual edit."
                        ),
                    )
                ],
                findings=[],
                decision_checks=[],
            )
        )


@dataclass(frozen=True)
class PatchReview:
    """A full review can be reused only for statements this patch leaves intact."""

    request: AIRequest
    candidate: ContextPackageOutput
    checks: dict[str, dict[str, str]]
    previous_sections: list[dict | None]

    def verified(self, result: ArtifactQualityReview) -> bool:
        """Require proof at the changed field, even if another quote is valid."""
        edited = {
            check["path"]
            for key, check in self.checks.items()
            if key.startswith("EDIT")
        }
        verified = set()
        for row in result.coverage:
            match = COVERAGE_ID.match(row.evidence)
            if row.status != "covered" or not row.candidate_quote:
                return False
            if match and match[1] in self.checks:
                path = self.checks[match[1]]["path"]
                if (
                    row.candidate_location not in edited
                    or not row.candidate_location.startswith(path)
                ):
                    return False
                verified.add(match[1])
        return verified == self.checks.keys()


@dataclass(frozen=True)
class RepairScope:
    """Use only explicit locations from a completed independent review."""

    sections: set[int]
    review: ArtifactQualityReview

    @classmethod
    def local(
        cls, package: ContextPackageOutput, review: ArtifactQualityReview
    ) -> RepairScope | None:
        """Limit repair to named sections when the review supports a local fix."""
        if (
            not review.findings
            or len(review.findings) > _MAX_LOCAL_EDITS
            or any(f.severity != "material" for f in review.findings)
            or any(c.status != "consistent" for c in review.decision_checks)
            or any(c.status not in {"missing", "covered"} for c in review.coverage)
            or not any(c.status == "covered" for c in review.coverage)
        ):
            return None
        sections = set()
        locations = [f.location for f in review.findings]
        locations.extend(
            c.candidate_location for c in review.coverage if c.status != "covered"
        )
        for location in locations:
            index = _section(package, location)
            if index is None:
                return None
            sections.add(index)
        if len(sections) >= len(package.sections):
            return None
        return cls(sections, review)

    def repair_view(self, package: ContextPackageOutput) -> ContextPackageOutput:
        """Expose only the affected statements at their original section indices."""
        return _visible(package, self.sections)

    def evidence(self, request: AIRequest, view: ContextPackageOutput) -> AIRequest:
        """Keep answers, notes and all evidence when selection is uncertain."""
        selected = set()
        for finding in self.review.findings:
            if not finding.repair_source_ids:
                return request
            selected.update(finding.repair_source_ids)
        available = {str(s.artifact_id) for s in request.sources}
        for ref in _references(view):
            if ref in available:
                selected.add(ref)
            elif not any(ref in message.text for message in request.messages):
                # Noncanonical document labels need the original source set.
                return request
        return replace(request, sources=repair_sources(request.sources, selected))

    def after_patch(
        self,
        request: AIRequest,
        before: ContextPackageOutput,
        after: ContextPackageOutput,
    ) -> PatchReview | None:
        """Build checks for each finding and edit, falling back to a full review."""
        edits = _local_edits(before, after, self.sections)
        if not edits:
            return None
        inventory = source_need_inventory(request.sources, include_context_tables=True)
        if not inventory.keys() <= present_case_ids(after):
            return None
        affected = self.sections | _related_sections(after, edits, request)
        if len(affected) == len(after.sections):
            return None
        candidate = _visible(after, affected)
        checks = {
            f"FIX{i}": {
                "path": f"/sections/{_section(before, finding.location)}/statements/",
                "issue": finding.issue,
                "evidence": finding.evidence,
                "correction": finding.correction,
            }
            for i, finding in enumerate(self.review.findings, 1)
        }
        for n, (path, old, _) in enumerate(edits, 1):
            checks[f"EDIT{n}"] = {"path": path, "previous": old.text if old else ""}
            prior = [
                c.evidence
                for c in self.review.coverage
                if c.status == "covered" and c.candidate_location == path
            ]
            if prior:
                checks[f"EDIT{n}"]["retain"] = "\n".join(prior)
        # Keep only changed sections. On recovery the reconstructed baseline
        # still needs its own matching, independently validated review.
        previous = [
            old.model_dump(mode="json") if old != new else None
            for old, new in zip(before.sections, after.sections, strict=True)
        ]
        return PatchReview(
            self.evidence(request, candidate), candidate, checks, previous
        )


type Edit = tuple[
    str, ContextPackageStatementOutput | None, ContextPackageStatementOutput
]


def _preserves_evidence(
    old: ContextPackageStatementOutput | None, row: ContextPackageStatementOutput
) -> bool:
    """Require supported claims to retain prior citations and identifiers."""
    if row.classification != "supported" or row.permission or (old and old.permission):
        return False
    if old is None:
        return True
    prefix = _IDENTIFIER.match(old.text)
    return (
        old.classification == row.classification
        and set(old.source_references) <= set(row.source_references)
        and set(_IDENTIFIER.findall(old.text)) <= set(_IDENTIFIER.findall(row.text))
        and (prefix is None or row.text.startswith(prefix[0]))
    )


def _local_edits(
    before: ContextPackageOutput, after: ContextPackageOutput, allowed: set[int]
) -> list[Edit]:
    """Deletions, policy changes and lost evidence always need a full check."""
    if len(before.sections) != len(after.sections):
        return []
    edits = []
    for i, (previous, current) in enumerate(
        zip(before.sections, after.sections, strict=True)
    ):
        if previous == current:
            continue
        if (
            i not in allowed
            or previous.heading != current.heading
            or len(previous.statements) > len(current.statements)
        ):
            return []
        for j, row in enumerate(current.statements):
            old = previous.statements[j] if j < len(previous.statements) else None
            if row == old:
                continue
            if not _preserves_evidence(old, row):
                return []
            edits.append((f"/sections/{i}/statements/{j}/text", old, row))
    if len(edits) > _MAX_LOCAL_EDITS:
        return []
    return edits


def _related_sections(
    package: ContextPackageOutput, edits: list[Edit], request: AIRequest
) -> set[int]:
    """Follow rule and scenario identifiers and shared formal answers."""
    documents = {str(source.artifact_id) for source in request.sources}

    def links(row: ContextPackageStatementOutput) -> set[str]:
        """Find shared rules and answers without linking the entire source file."""
        refs = set(row.source_references) - documents
        # A rendered conversation citation and its bare ID name the same answer.
        # Preserve existing links even when an unfamiliar label contains an ID.
        ids = {uid.lower() for ref in refs for uid in _REFERENCE_ID.findall(ref)}
        return set(_IDENTIFIER.findall(row.text)) | refs | (ids - documents)

    # Follow the affected statements, not every rule in their section.
    # An unchanged case can connect an edited rule to a downstream exception.
    changed = {key for _, _, row in edits for key in links(row)}
    pending = [
        (i, links(row) | set(_IDENTIFIER.findall(section.heading)))
        for i, section in enumerate(package.sections)
        for row in section.statements
    ]
    sections = set()
    while changed and pending:
        remaining = []
        next_links = set()
        for i, refs in pending:
            if refs.isdisjoint(changed):
                remaining.append((i, refs))
            else:
                sections.add(i)
                next_links.update(refs)
        pending = remaining
        changed = next_links
    return sections
