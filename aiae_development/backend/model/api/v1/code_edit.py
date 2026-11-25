"""Explicit AI edit decisions allow abstention without fabricating source changes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.api.v1.code_context import RepositorySelection


class CodeEdit(BaseModel):
    """Describe one exact, nonempty change to a hash-identified source file."""

    model_config = ConfigDict(extra="forbid")
    path: str
    expected_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    old_text: str = Field(min_length=1)
    new_text: str

    @model_validator(mode="after")
    def meaningful_change(self) -> CodeEdit:
        """Reject an unchanged replacement before it can consume a patch attempt."""
        if self.old_text == self.new_text:
            raise ValueError("An edit must change the selected text.")
        return self


class CodeEditProposal(BaseModel):
    """Return edits or a reasoned request for context or operator intervention."""

    model_config = ConfigDict(extra="forbid")
    decision: Literal["edit", "needs_context", "blocked"] = "edit"
    rationale: str = Field(min_length=1, max_length=4000)
    edits: list[CodeEdit] = Field(default_factory=list, max_length=12)
    context_request: RepositorySelection | None = None

    @model_validator(mode="after")
    def consistent_decision(self) -> CodeEditProposal:
        """Keep safe abstentions separate from proposals that actually modify code."""
        if self.decision == "edit":
            if not self.edits or self.context_request is not None:
                raise ValueError(
                    "An edit decision requires edits and no context request."
                )
        elif self.edits:
            raise ValueError("Abstention decisions cannot contain edits.")
        elif self.decision == "needs_context" and self.context_request is None:
            raise ValueError("Describe the required evidence in context_request.")
        return self
