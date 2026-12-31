"""Bound Context repairs to reviewed evidence and verify the actual edits.

Keep the original citation paths when limiting review to changed sections.
Only reuse earlier checks for statements that remain unchanged.
"""

import re
from dataclasses import dataclass, replace

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    ArtifactQualityReview,
    QualityReviewError,
    candidate_pointer,
    source_need_inventory,
)
from core.v1.services.agents.runtime.quality_review_models import (
    CoverageCheck,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.context.source_inventory import owning_paths

_LOCATION = re.compile(r"/sections/(\d{1,6})(?:/statements(?:/(\d{1,6})(?:/text)?)?)?")
_IDENTIFIER = re.compile(r"\b[A-Z][A-Z0-9_]*(?:-[A-Z0-9]+)*-?\d+\b")
_REFERENCE_ID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
_MAX_LOCAL_EDITS = 10

# This vocabulary only admits the cheaper path. Unrecognized, multilingual,
# behavioural and mixed requests keep the full review. Inspect both sides of
# replacements so a style addition cannot silently remove a business rule.
_STYLE_GRAMMAR = """
    a an the all of on in at with for from to and as use using change set make
    apply update replace switch should be is are by instead please our
    we want would like current existing new"""
_STYLE_LANGUAGE = """
    style styling design ui visual theme layout palette primary secondary
    color colors colour colours accent foreground background backgrounds text
    label labels heading headings title titles button buttons page pages card
    cards panel panels sidebar nav navbar navigation header headers footer
    border borders radius rounded square spacing padding margin font fonts
    family weight size typography typeface sans serif regular medium semibold
    bold system inter roboto noto jp px pt rem em grid column columns row rows
    one two three left right top bottom alignment aligned gap compact horizontal
    vertical inspiration interface navy blue green red amber purple teal gray
    grey slate black white light dark neutral"""
_STYLE_DETAILS = frozenset(_STYLE_LANGUAGE.split())
_STYLE_WORDS = _STYLE_DETAILS.union(_STYLE_GRAMMAR.split())


def _style_text(text: str) -> bool:
    """Recognize a narrowly stated presentation preference, preserving unknown terms."""
    text = re.sub(r"#[a-fA-F0-9]{3,8}\b", " color ", text)
    if not re.fullmatch(r"[a-zA-Z0-9\s.,:()/-]+", text):
        return False
    words = set(re.findall(r"[a-z]+", text.lower()))
    return not words.isdisjoint(_STYLE_DETAILS) and words <= _STYLE_WORDS


def _section(package: ContextPackageOutput, location: str) -> int | None:
    """Accept equivalent pointers or one exact, unambiguous section heading."""
    headings = {i for i, s in enumerate(package.sections) if s.heading == location}
    # A reviewer may give both the exact heading and a pointer, with
    # optional closing punctuation. Require independent agreement.
    title, separator, suffix = location.rpartition(" (")
    if separator and suffix.startswith("/sections/"):
        pointer = suffix.removesuffix(")")
        named = {i for i, s in enumerate(package.sections) if s.heading == title}
        if (
            not _LOCATION.fullmatch(pointer)
            or len(named) != 1
            or headings
            or any(s.heading == pointer for s in package.sections)
        ):
            return None
        headings = named
    else:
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


def grant_retention_checks(
    findings: list[str], package: ContextPackageOutput
) -> dict[str, str]:
    """Bind each disputed grant to a fresh check of its remaining obligations.

    Only host-created permission checks carry the grant ID, statement text and
    conflicting status together. Prior wording supplies a comparison target,
    never authority. The reviewer must resolve meaning against original sources.
    """
    checks: dict[str, str] = {}
    reserved = {item.identifier for item in package.source_inventory}
    for detail in findings:
        try:
            review = ScopedRepairReview.model_validate_json(detail)
        except ValidationError:
            continue
        for row in review.coverage:
            if (
                row.status != "conflict"
                or not row.candidate_quote
                or not row.candidate_quote.startswith("Permission · ")
                or not re.fullmatch(r"GRANT[0-9]+", row.evidence.partition(" ")[0])
                or row.candidate_quote in checks.values()
            ):
                continue
            key = f"PRIOR-GRANT-{len(checks) + 1}"
            while key in reserved:
                key += "_"
            checks[key] = row.candidate_quote
    return checks


@dataclass(frozen=True)
class ContextChange:
    """Bind a reviewer's request to the edits that would actually be published."""

    changed_paths: list[str]
    removed: list[tuple[str, str, str]]

    def proof_paths(self) -> dict[str, str]:
        """Keep the whole-request verdict and bind a distinct citation to each edit."""
        return {
            "CONTEXT-CHANGE" if index == 1 else f"CONTEXT-CHANGE-{index}": path
            for index, path in enumerate(self.changed_paths, 1)
        }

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

    def visual_edits(
        self,
        before: ContextPackageOutput,
        after: ContextPackageOutput,
        note: str,
        note_id: str,
    ) -> dict[str, dict[str, str]]:
        """Recognize bounded presentation edits, including appended design sections."""
        if not _style_text(note) or before.source_inventory != after.source_inventory:
            return {}
        appended = after.sections[len(before.sections) :]
        if appended:
            headings = [s.heading for s in after.sections]
            if any(
                not s.statements
                or not _style_text(s.heading)
                or headings.count(s.heading) != 1
                for s in appended
            ):
                return {}
            before = before.model_copy(
                update={
                    "sections": [
                        *before.sections,
                        *(s.model_copy(update={"statements": []}) for s in appended),
                    ]
                }
            )
        edits = _local_edits(before, after, set(range(len(after.sections))))
        if not edits or set(self.changed_paths) != {path for path, _, _ in edits}:
            return {}
        if not all(
            note_id in row.source_references
            and _style_text(row.text)
            and (old is None or _style_text(old.text))
            for _, old, row in edits
        ):
            return {}
        return {
            f"EDIT{n}": {"path": path, "previous": old.text if old else ""}
            for n, (path, old, _) in enumerate(edits, 1)
        }


def unchanged_inventory_proofs(
    before: ContextPackageOutput,
    after: ContextPackageOutput,
    previous: ArtifactQualityReview,
    note: str,
) -> dict[str, CoverageCheck]:
    """Carry only exact, uniquely owned proofs outside the edited rule set."""
    if (
        not before.source_inventory
        or before.source_inventory != after.source_inventory
        or previous.findings
        or previous.decision_checks
        or len(before.sections) != len(after.sections)
    ):
        return {}
    inventory = {item.identifier: item.quote for item in before.source_inventory}
    if len(inventory) != len(before.source_inventory):
        return {}
    if not all(re.fullmatch(r"[A-Z][A-Z0-9_-]*[0-9]", key) for key in inventory):
        return {}
    covered = {
        match[1]
        for proof in previous.coverage
        if proof.status == "covered" and (match := COVERAGE_ID.match(proof.evidence))
    }
    if not inventory.keys() <= covered or any(
        proof.status != "covered" for proof in previous.coverage
    ):
        return {}
    old_paths = owning_paths(before, inventory)
    new_paths = owning_paths(after, inventory)
    if old_paths.keys() != inventory.keys() or new_paths.keys() != inventory.keys():
        return {}
    affected = set(_IDENTIFIER.findall(note))
    unchanged = {}
    for i, (old, new) in enumerate(zip(before.sections, after.sections, strict=True)):
        if old.heading != new.heading or len(new.statements) < len(old.statements):
            return {}
        for j, row in enumerate(new.statements):
            path = f"/sections/{i}/statements/{j}/text"
            prior = old.statements[j] if j < len(old.statements) else None
            if prior == row:
                unchanged[path] = row
                continue
            for item in (prior, row):
                if item is not None:
                    affected.update(_IDENTIFIER.findall(item.text))
                    if item.permission:
                        if not item.permission.rule_id:
                            return {}
                        affected.add(item.permission.rule_id)
    # A changed rule also invalidates every example that cites it and
    # any downstream rule or case which depends on that example.
    if not affected.intersection(inventory):
        return {}
    pending = set(affected)
    while pending:
        current = pending
        pending = {
            key
            for key, text in inventory.items()
            if key not in affected and current.intersection(_IDENTIFIER.findall(text))
        }
        affected.update(pending)
    verified = {}
    for proof in previous.coverage:
        match = COVERAGE_ID.match(proof.evidence)
        if not match or match[1] not in inventory or match[1] in affected:
            continue
        key = match[1]
        path = proof.candidate_location
        row = unchanged.get(path)
        if (
            key in verified
            or row is None
            or old_paths[key] != new_paths[key]
            or path not in old_paths[key]
            or proof.status != "covered"
            or not proof.candidate_quote
            or proof.candidate_quote not in row.text
        ):
            return {}
        verified[key] = proof
    return verified


@dataclass(frozen=True)
class PatchReview:
    """A full review can be reused only for statements this patch leaves intact."""

    request: AIRequest
    candidate: ContextPackageOutput
    checks: dict[str, dict[str, str]]
    previous_sections: list[dict | None]
    answer_append: bool = False

    @property
    def edited_paths(self) -> set[str]:
        """Only an actual edit can close a FIX or EDIT proof."""
        return {
            check["path"]
            for key, check in self.checks.items()
            if key.startswith("EDIT")
        }

    def verified(self, result: ArtifactQualityReview) -> bool:
        """Require proof at the changed field, even if another quote is valid."""
        edited = self.edited_paths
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
            or any(f.severity not in {"material", "minor"} for f in review.findings)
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

    def _answer_evidence(
        self,
        request: AIRequest,
        package: ContextPackageOutput,
        edits: tuple[Edit, ...] = (),
    ) -> AIRequest | None:
        """Omit unlinked samples for one independently identified answer omission.

        Keep all policy documents, answers and related examples. An answer is
        selected only by a typed review ID, never by text in an uploaded file.
        """
        if (
            len(self.sections) != 1
            or request.revision_binding
            or not request.messages
            or any(len(m.decision_records) != 1 for m in request.messages)
            or not any(s.category == "data_sample" for s in request.sources)
        ):
            return None
        answers = {m.decision_records[0][0] for m in request.messages}
        docs = {str(s.artifact_id) for s in request.sources}
        selected = {
            key for f in self.review.findings for key in f.repair_source_ids or ()
        }
        if (
            len(answers) != len(request.messages)
            or len(docs) != len(request.sources)
            or answers & docs
            or len(selected) != 1
            or not selected <= answers
            or not _references(package) <= answers | docs
            or not selected <= _references(self.repair_view(package))
            or any(
                old is not None or set(row.source_references) != selected
                for _, old, row in edits
            )
        ):
            return None
        answer = next(iter(selected))
        # The review gate can synthesize a second finding from a missing
        # coverage row. It must identify this same answer unambiguously.
        aliases = {answer}
        if sum(key.startswith(answer[:8]) for key in answers | docs) == 1:
            aliases.add(answer[:8])
        for finding in self.review.findings:
            if finding.repair_source_ids:
                continue
            refs = {
                key
                for key in re.findall(r"[\w-]+", finding.evidence)
                if _REFERENCE_ID.fullmatch(key)
                or re.fullmatch(r"[0-9a-f]{8}", key, re.I)
            }
            if finding.repair_source_ids == [] or not refs or not refs <= aliases:
                return None
            if not any(
                check.status == "missing"
                and check.candidate_location == finding.location
                and check.explanation == finding.issue
                and check.coverage_correction == finding.correction
                and check.evidence == finding.evidence
                for check in self.review.coverage
            ):
                return None
        affected = self.sections | _related_sections(package, list(edits), selected)
        keep = _references(_visible(package, affected))
        keep.update(
            ref
            for section in package.sections
            for row in section.statements
            if row.permission or row.classification != "supported"
            for ref in row.source_references
        )
        sources = tuple(
            s
            for s in request.sources
            if s.category != "data_sample" or str(s.artifact_id) in keep
        )
        return (
            replace(request, sources=sources)
            if sources and sources != request.sources
            else None
        )

    def evidence(self, request: AIRequest, package: ContextPackageOutput) -> AIRequest:
        """Resolve links against the entire package before hiding unrelated sections."""
        return self._answer_evidence(request, package) or self._document_evidence(
            request, self.repair_view(package)
        )

    def _document_evidence(
        self, request: AIRequest, view: ContextPackageOutput
    ) -> AIRequest:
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
        if before.source_inventory != after.source_inventory:
            return None
        inventory = source_need_inventory(
            request.sources, source_inventory=after.source_inventory
        )
        if not inventory.keys() <= owning_paths(after, inventory).keys():
            return None
        # The original reviewer selects the evidence and related rules. A
        # missing or unknown source set cannot justify a narrower comparison.
        available = {str(source.artifact_id) for source in request.sources}
        selected = set()
        for finding in self.review.findings:
            if not finding.repair_source_ids or not available.issuperset(
                finding.repair_source_ids
            ):
                # A coverage-only omission has no source selection. Keep all
                # evidence and every statement visible for append-only checks.
                affected = set(range(len(after.sections)))
                break
            selected.update(finding.repair_source_ids)
        else:
            affected = self.sections | _related_sections(after, edits, selected)
        # When all sections share a document, an append-only correction
        # leaves every prior proof intact. Show the reviewer the entire
        # package to check interactions with the additions.
        # Replacements with package-wide dependencies still need a full audit.
        whole = len(affected) == len(after.sections)
        if whole and any(old is not None for _, old, _ in edits):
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
        scoped = self._answer_evidence(request, after, tuple(edits)) if whole else None
        return PatchReview(
            (scoped or request)
            if whole
            else self._document_evidence(request, candidate),
            candidate,
            checks,
            previous,
            answer_append=scoped is not None,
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
    package: ContextPackageOutput, edits: list[Edit], selected: set[str]
) -> set[int]:
    """Follow sources chosen by review and actual shared citations across sections."""

    def links(row: ContextPackageStatementOutput) -> set[str]:
        """Use evidence identity even when the source has no numbered rules."""
        refs = set(row.source_references)
        # A rendered conversation citation and its bare ID name the same answer.
        # Preserve existing links even when an unfamiliar label contains an ID.
        ids = {uid.lower() for ref in refs for uid in _REFERENCE_ID.findall(ref)}
        return refs | ids

    # Follow the affected statements, not every rule in their section.
    # An unchanged case can connect an edited rule to a downstream exception.
    changed = selected | {key for _, _, row in edits for key in links(row)}
    pending = [
        (i, links(row))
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
