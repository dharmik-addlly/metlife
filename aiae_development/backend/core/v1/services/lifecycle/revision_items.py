"""Merge typed edits by immutable item ID without trusting output order.

Keep replacement positions stable and append new IDs.
Reject conflicting operations before changing anything.
"""

from pydantic import BaseModel


def merge_items[T: BaseModel](
    existing: list[T], replacements: list[T], removals: list[str], key: str
) -> list[T]:
    """Retain order and reject ambiguous, stale or contradictory operations."""
    rows = {getattr(row, key): row for row in existing}
    changes = {getattr(row, key): row for row in replacements}
    deleted = set(removals)
    if len(rows) != len(existing) or len(changes) != len(replacements):
        raise ValueError(f"Use each {key} only once.")
    if (
        len(deleted) != len(removals)
        or deleted - rows.keys()
        or deleted & changes.keys()
    ):
        raise ValueError(
            f"Remove only existing {key} values once, without replacing them."
        )
    rows.update(changes)
    return [row for identifier, row in rows.items() if identifier not in deleted]
