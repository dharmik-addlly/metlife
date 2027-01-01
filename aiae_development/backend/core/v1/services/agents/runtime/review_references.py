"""Bind review citations to the exact choices supplied for one request.

Limit the provider grammar to complete sets of visible keys. Normalize
redundant labels before the reviewer checks the cited text and its owner.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import replace

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review_models import (
    CoverageCheck,
    IndexedReview,
)


def _key_pattern(keys: tuple[str, ...]) -> str | None:
    """Keep the draft digest or coordinate format when an enum is too large.

    Only host-generated key formats can become expressions. Membership and
    ownership are checked against the complete local index in every case.
    """
    shapes = set()
    for key in keys:
        if match := re.fullmatch(r"(R[0-9a-f]{10}-)[1-9][0-9]*", key):
            shapes.add(match[1] + "[1-9][0-9]*")
        elif re.fullmatch(r"[A-Za-z0-9_./@-]+", key):
            # Keep list positions variable, escaping all literal delimiters.
            name, marker, digest = key.rpartition("@")
            if marker and re.fullmatch(r"[0-9a-f]{10}", digest):
                shape = re.sub(r"[0-9]+", "[0-9]+", name.replace(".", r"\."))
                shapes.add(shape + "@[0-9a-f]{10}")
            else:
                shapes.add(re.sub(r"[0-9]+", "[0-9]+", key.replace(".", r"\.")))
        else:
            return None
    if sum(map(len, shapes)) >= sum(map(len, keys)) and len(shapes) > 1:
        return None
    return "^(" + "|".join(sorted(shapes)) + ")$"


def reference_choices(keys: tuple[str, ...], *, story: bool) -> dict:
    """Apply the configured wire limit without dropping any local evidence."""
    limit = (
        gemini_config.GEMINI_STORY_REFERENCE_LIMIT
        if story
        else gemini_config.GEMINI_REVIEW_REFERENCE_LIMIT
    )
    if len(keys) <= limit:
        return dict(candidate_reference_ids=keys, candidate_reference_pattern=None)
    return dict(
        candidate_reference_ids=(),
        candidate_reference_pattern=_key_pattern(keys) if limit else None,
    )


def assertion_choices(
    references: dict[str, dict[str, tuple[str, str]]], subjects: Iterable[str]
) -> tuple[str, ...]:
    """Expose only the assertion keys of the cases included in this review."""
    return tuple(
        dict.fromkeys(
            key for subject in sorted(subjects) for key in references.get(subject, {})
        )
    )


def bind_reference_choices(
    request: AIRequest,
    full_request: AIRequest,
    fields: tuple[str, ...],
    *,
    story: bool,
) -> tuple[AIRequest, AIRequest]:
    """Bind the same grammar to the initial review and its full-effort retry."""
    choices = reference_choices(fields, story=story)
    if (
        request.candidate_reference_ids == choices["candidate_reference_ids"]
        and request.candidate_reference_pattern
        == choices["candidate_reference_pattern"]
    ):
        return request, full_request
    bound = replace(request, **choices)
    if request is full_request:
        return bound, bound
    return bound, replace(full_request, **choices)


def _offered_key(value: str | None, offered: Collection[str]) -> str | None:
    """Recognize one optional marker, preserving the entire case-sensitive key."""
    if not value or value in offered:
        return value
    if value.startswith("ref:"):
        key = value.removeprefix("ref:").strip()
        if key in offered:
            return key
    return value


def normalize_matches(review: IndexedReview, offered: Collection[str]) -> IndexedReview:
    """Check compact keys before passage validation or story pointer expansion."""
    if not any(row.ref.startswith("ref:") for row in review.matches):
        return review
    keys = set(offered)
    matches = [
        row.model_copy(update={"ref": _offered_key(row.ref, keys)})
        for row in review.matches
    ]
    return review.model_copy(update={"matches": matches})


def normalize_reference(row: CoverageCheck, offered: Collection[str]) -> None:
    """Canonicalize redundant labels without guessing, resolving or approving proof.

    A conflicting reference, explicit location or quotation stays intact for
    the field, owner and scope checks. Unknown keys cannot override evidence.
    """
    if not offered or row.status != "covered":
        return
    key = _offered_key(row.candidate_reference, offered)
    location = _offered_key(row.candidate_location, offered)
    if location in offered:
        if key is not None and key != location:
            return
        key = location
        row.candidate_location = "ref"
    if key in offered:
        row.candidate_reference = key
