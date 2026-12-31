"""An explicit selection on an immutable artifact revision."""

import re
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from model.api.v1.conversation import StrictRequest
from utils.v1.enum import ContextDecision


class RevisionSelection(StrictRequest):
    """An absent selection keeps the existing whole-artifact workflow."""

    target_id: str | None = Field(
        default=None, min_length=1, max_length=240, exclude_if=lambda v: v is None
    )
    revision_mode: Literal["appearance_only"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        """Validate the selected item and the requested type of revision."""
        if self.target_id and not self.target_id.isprintable():
            raise ValueError("Select a valid item on the saved revision.")
        if self.revision_mode and not re.fullmatch(r"SCR-\d+", self.target_id or ""):
            raise ValueError("Appearance changes require a selected screen.")
        if (
            self.target_id
            and getattr(self, "decision", ContextDecision.REQUEST_CHANGES)
            != ContextDecision.REQUEST_CHANGES
        ):
            raise ValueError("Select an item only when requesting changes.")
        return self

    def feedback_text(self) -> str | None:
        """Keep the selected ID visible to reviewers and legacy draft readers."""
        text = self.comment
        if not self.target_id or not text:
            return text
        prefix = self.target_id + " · "
        return prefix + text.removeprefix(prefix)

    def selection_for(self, artifact_id: UUID, kind: str) -> dict | None:
        """Limit target syntax to the subject kind. Writers verify actual membership."""
        if not self.target_id:
            return None
        patterns = {
            "requirement_baseline": r"REQ-\d+",
            "test_case_baseline": r"TC-\d+",
            "data_mapping_feasibility": r"MAP-\d+",
            "data_flow_design": r"REQ-\d+-SC-\d+",
            "entity_relationship_design": r"ENT-\d+",
            "architecture_design": r"infrastructure|ai",
            "html_prototype": r"SCR-\d+",
            "implementation_plan": r"TASK-\d+",
            "synthetic_dataset": r"ENT-\d+/[1-9]\d*(?:/[^/]+)?",
        }
        if kind not in patterns or not re.fullmatch(patterns[kind], self.target_id):
            from utils.v1.errors import ConflictError

            raise ConflictError("Select an item from the reviewed artifact.")
        return {
            "artifact_id": str(artifact_id),
            "target_id": self.target_id,
            **({"revision_mode": self.revision_mode} if self.revision_mode else {}),
        }


def message_selection(selection: dict | None, prior_id: UUID | None) -> dict:
    """A selection on an older revision cannot restrict review of a newer one."""
    if (
        not selection
        or prior_id is None
        or selection.get("artifact_id") != str(prior_id)
    ):
        return {}
    return {
        "revision_target": selection["target_id"],
        "revision_mode": selection.get("revision_mode"),
    }
