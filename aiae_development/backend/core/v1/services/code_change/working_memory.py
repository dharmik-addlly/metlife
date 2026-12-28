"""Compact read-only support and summarize previous candidates for repairs.

Preserve hashes for re-expansion while keeping editable files complete.
"""

from config.v1.code_change_config import CodeChangeConfig


def context_budget(settings: CodeChangeConfig, count: int, attempts: int = 0) -> int:
    """Allow larger change sets more evidence turns within deployment limits."""
    base = settings.AIAE_CODE_CONTEXT_ROUNDS
    return min(
        max(base, settings.AIAE_CODE_ADAPTIVE_ROUNDS),
        base + count // 5 + min(2, attempts),
    )


def support(
    files: list[dict], editable: dict, expanded: set[str]
) -> tuple[list[dict], set[str]]:
    """Keep complete edit targets and explicitly requested supporting evidence."""
    result = []
    compact = set()
    used = 0
    for row in files:
        path = row["path"]
        if path in editable:
            continue
        text = row["content"]
        if (
            path in expanded
            or path.endswith("AGENTS.md")
            or len(text) < 2048
            or used + len(text) <= 48000
        ):
            result.append(row)
            used += len(text)
        else:
            compact.add(path)
            result.append(
                dict(
                    path=path,
                    sha256=row["sha256"],
                    excerpt=text[:800],
                    omitted_characters=len(text) - 800,
                )
            )
    return result, compact


def repair_memory(rows: list) -> list[dict]:
    """Reconstruct bounded per-run history from committed events without code copies."""
    return [
        dict(
            sequence=row.sequence,
            paths=row.payload.get("changed_paths", []),
            rationale=row.payload.get("rationale", "")[:320],
            candidate=row.payload.get("candidate_hash"),
        )
        for row in sorted(rows, key=lambda row: row.sequence)[-5:]
    ]
