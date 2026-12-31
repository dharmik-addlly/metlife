"""Partition broad HTML corrections by screen and validate independent edits.

Keep each group anchored to the original application so that shared changes
and overlapping edits can be detected before the merged HTML is reviewed.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import replace

from pydantic import BaseModel, ValidationError

from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import (
    read_draft,
    repair_groups,
    save_draft,
)
from core.v1.services.agents.runtime.quality_review import COVERAGE_ID
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.prototype.application_revision import (
    InvalidApplicationRevisionError,
    PrototypeApplicationRevision,
    apply_revision,
    apply_revision_with_anchor_repair,
)
from core.v1.services.prototype.schemas import PrototypeApplication
from core.v1.storage.artifact_storage import ArtifactStorage

_REPAIR_OWNER = re.compile(r"SCR-\d+\b|[A-Za-z_$][\w$]*\(\)(?=[,\s]|$)")


class _CompletedRepairs(BaseModel):
    """Keep completed groups only until their conflicting edits can be rebased."""

    patches: list[PrototypeApplicationRevision]


def screen_groups(review: ArtifactQualityReview) -> list[set[str]]:
    """Keep common controls together. Unassigned findings need a shared repair."""
    gaps = {
        (r.candidate_location, r.explanation, r.evidence, r.coverage_correction)
        for r in review.coverage
        if r.status != "covered"
    }
    decisions = {
        (d.candidate_location, d.explanation, d.pending_decision, d.decision_correction)
        for d in review.decision_checks
        if d.status != "consistent"
    }
    owners = {}
    unassigned_screens: dict[str, set[str]] = {}
    for f in review.findings:
        if f.severity == "minor":
            continue
        if (f.location, f.issue, f.evidence, f.correction) in gaps | decisions:
            continue
        screen = _REPAIR_OWNER.match(f.location)
        if not screen or f.repair_source_ids is None:
            return []
        if not f.item_key:
            unassigned_screens.setdefault(screen[0], set()).add(f.issue)
            continue
        if owners.setdefault(f.item_key, screen[0]) != screen[0]:
            return []
    if len(owners) < 4:
        return []
    covered = set()
    for row in review.coverage:
        match = COVERAGE_ID.match(row.evidence)
        if not match or (row.status != "covered" and match[1] not in owners):
            return []
        covered.add(match[1])
    if not owners.keys() <= covered:
        return []
    screens: dict[str, set[str]] = {}
    for key, screen_id in owners.items():
        screens.setdefault(screen_id, set()).add(key)
    # Only split a decision conflict with an explicitly assigned screen.
    for location, *_ in decisions:
        screen = _REPAIR_OWNER.match(location)
        if not screen or screen[0] not in screens:
            return []
    if len(screens) < 2 or not set(unassigned_screens) <= set(screens):
        return []
    groups = [set() for _ in range(min(3, len(screens), max(2, len(owners) // 3)))]
    for keys in sorted(screens.values(), key=len, reverse=True):
        min(groups, key=len).update(keys)
    return groups


def _feedback(review: ArtifactQualityReview, keys: set[str]) -> str:
    """Retain the exact coverage evidence and inferred gaps for assigned owners."""
    rows = [r for r in review.coverage if COVERAGE_ID.match(r.evidence)[1] in keys]
    screens = {
        match[0]
        for f in review.findings
        if f.item_key in keys and (match := _REPAIR_OWNER.match(f.location))
    }
    decisions = [
        d
        for d in review.decision_checks
        if d.status == "consistent"
        or (
            (match := _REPAIR_OWNER.match(d.candidate_location)) and match[0] in screens
        )
    ]
    evidence = {r.evidence for r in rows} | {d.pending_decision for d in decisions}
    findings = [
        f
        for f in review.findings
        if f.item_key in keys
        or (
            not f.item_key
            and (
                f.evidence in evidence
                or (
                    (match := _REPAIR_OWNER.match(f.location)) is not None
                    and match[0] in screens
                )
            )
        )
    ]
    return review.model_copy(
        update={"coverage": rows, "findings": findings, "decision_checks": decisions}
    ).model_dump_json()


def _apply_spans(html: str, spans: list[tuple[int, int, str]]) -> str:
    """Use original offsets so adjacent edits never consume inserted text."""
    for start, end, text in sorted(spans, reverse=True):
        html = html[:start] + text + html[end:]
    return html


def _independent_edits(
    base: PrototypeApplication,
    patch: PrototypeApplicationRevision,
    merged: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]] | None:
    """Reject a whole group if it depends on edits or intersects another group."""
    try:
        applied = apply_revision(base, patch)
    except InvalidApplicationRevisionError:
        return None
    spans = []
    for edit in patch.edits:
        start = base.html.find(edit.old_text)
        end = start + len(edit.old_text)
        if base.html.count(edit.old_text) != 1 or any(
            a < end and start < b for a, b, _ in merged + spans
        ):
            return None
        spans.append((start, end, edit.new_text))
    return spans if _apply_spans(base.html, spans) == applied.html else None


async def repair_screens(
    provider: AIProvider,
    base: PrototypeApplication,
    review: ArtifactQualityReview,
    groups: list[set[str]],
    request_for: Callable[[PrototypeApplication, str], AIRequest],
    usage: list[AIResult],
    *,
    storage: ArtifactStorage | None = None,
    scope: str | None = None,
) -> tuple[PrototypeApplication, PrototypeApplicationRevision | None]:
    """Apply only unique disjoint spans from the exact original document."""
    requests = [
        replace(request_for(base, _feedback(review, keys)), recovery=True)
        for keys in groups
    ]
    checkpoint = None
    saved = None
    if storage is not None and scope:
        contract = replace(requests[0], response_schema=_CompletedRepairs)
        checkpoint = (
            "prototype-repair-groups/"
            + request_digest(
                contract,
                provider,
                scope=scope,
                base=hashlib.sha256(base.html.encode()).hexdigest(),
                groups=[sorted(keys) for keys in groups],
                requests=[request_digest(r, provider) for r in requests],
            )
            + ".json"
        )
        saved = await read_draft(storage, checkpoint, contract)
        if saved is not None and len(saved.output.patches) != len(groups):
            saved = None
    if saved is not None:
        patches = saved.output.patches
    else:
        results = await repair_groups(provider, requests, storage, scope)
        usage.extend(results)
        patches = [
            PrototypeApplicationRevision.model_validate(result.output)
            for result in results
        ]
    merged = []
    edits = []
    retry = set()
    for keys, patch in zip(groups, patches, strict=True):
        spans = _independent_edits(base, patch, merged)
        if spans is None:
            retry.update(keys)
        else:
            merged.extend(spans)
            edits.extend(patch.edits)
    candidate = PrototypeApplication(html=_apply_spans(base.html, merged))
    if not retry:
        if storage is not None and checkpoint and saved is not None:
            await storage.delete(checkpoint)
        # Only supply a patch to the scope checker if replay against the
        # original proves the complete edit list reproduces the merged HTML.
        try:
            combined = PrototypeApplicationRevision(
                html_sha256=hashlib.sha256(base.html.encode()).hexdigest(), edits=edits
            )
            if apply_revision(base, combined) == candidate:
                return candidate, combined
        except InvalidApplicationRevisionError, ValidationError:
            pass
        return candidate, None
    # Never guess an anchor or overwrite a concurrent change. Regroup only
    # conflicting repairs and bind the new request to the edited document.
    # A timeout here must not discard the successful independent requests.
    # Consume this working copy before review so a rejected merged patch cannot
    # be restored as a fresh repair on the next cycle.
    if storage is not None and checkpoint and saved is None:
        await save_draft(storage, checkpoint, _CompletedRepairs(patches=patches))
    request = replace(request_for(candidate, _feedback(review, retry)), recovery=True)
    result = await provider.generate(request)
    usage.append(result)
    rebased = await apply_revision_with_anchor_repair(
        provider, request, candidate, result.output, usage
    )
    if storage is not None and checkpoint:
        await storage.delete(checkpoint)
    return rebased, None
