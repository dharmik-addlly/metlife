"""Compare stable failure identities and preserve dependency-closed progress.

Only retain verified outcomes whose prerequisite capabilities are still available.
"""

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Set
from typing import Literal


def progress(
    previous: Set[str] | None, current: Set[str]
) -> Literal["first", "improving", "stalled", "regressed"]:
    """A smaller count cannot hide a newly broken obligation."""
    if previous is None:
        return "first"
    if current - previous:
        return "regressed"
    return "improving" if current < previous else "stalled"


def blocked_dependants(
    dependencies: Mapping[str, Iterable[str]], failed: Set[str]
) -> set[str]:
    """Exclude downstream work transitively, regardless of plan ordering."""
    children = defaultdict(set)
    for task, parents in dependencies.items():
        for parent in parents:
            children[parent].add(task)
    blocked = set(failed)
    queue = deque(blocked)
    while queue:
        for child in children[queue.popleft()] - blocked:
            queue.append(child)
            blocked.add(child)
    return blocked - failed
