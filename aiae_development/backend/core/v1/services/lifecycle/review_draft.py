"""Keep unresolved review metadata separate from generated business content."""

import json
from dataclasses import dataclass

from core.v1.services.agents.runtime.contracts import AIResult

FLOW_REVIEW_PENDING = "Data Flow draft saved. Complete the review before approval."
RECHECK_FLOW = (
    "Resolve the outstanding Data Flow review findings and recheck the affected paths."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewDraft(AIResult):
    """A renderable candidate that has not passed independent review."""

    findings: list[dict]
    incomplete: bool

    def summary(self) -> str:
        """Attach findings to this exact execution without changing its evidence."""
        return json.dumps(
            {
                "review_status": "needs_revision",
                "review_incomplete": self.incomplete,
                "review_findings": self.findings,
            },
            ensure_ascii=False,
        )


def review_metadata(summary: str | None) -> dict:
    """Read only the public fields of a pending draft, including historical ones."""
    if not summary or not summary.startswith("{"):
        return {}
    try:
        data = json.loads(summary)
    except ValueError:
        return {}
    if data.get("review_status") != "needs_revision":
        return {}
    return {
        "review_findings": data["review_findings"],
        "review_incomplete": data["review_incomplete"],
    }
