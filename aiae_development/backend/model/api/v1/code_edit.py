"""Explicit AI edit decisions allow abstention without fabricating source changes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.api.v1.code_context import RepositorySelection


class CodeEdit(BaseModel):
    """Describe one exact, nonempty change to a hash-identified source file."""

    model_config = ConfigDict(extra="forbid")
    path: str
    expected_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    old_text: str = Field(max_length=100_000)
    new_text: str = Field(max_length=100_000)

    @model_validator(mode="after")
    def meaningful_change(self) -> CodeEdit:
        """Reject an unchanged replacement before it can consume a patch attempt."""
        if not self.old_text and self.expected_sha256 != "0" * 64:
            raise ValueError("Only a new file may use an empty anchor.")
        if self.old_text == self.new_text:
            raise ValueError("An edit must change the selected text.")
        return self


class CodeConsultation(BaseModel):
    """Ask a read-only specialist about an explicitly selected source subset."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    role: Literal["interfaces", "behavior", "tests"]
    question: str = Field(min_length=5, max_length=500)
    paths: list[str] = Field(min_length=1, max_length=6)


class CodeAdvice(BaseModel):
    """Require a source citation for advisory findings from delegated analysis."""

    model_config = ConfigDict(extra="forbid")
    path: str
    quote: str = Field(min_length=1, max_length=400)
    finding: str = Field(min_length=1, max_length=1000)


class CodeEditProposal(BaseModel):
    """Return edits or a reasoned request for context or operator intervention."""

    model_config = ConfigDict(extra="forbid")
    decision: Literal[
        "edit", "needs_context", "blocked", "consult", "apply_layout", "run_tools"
    ] = "edit"
    rationale: str = Field(min_length=1, max_length=4000)
    edits: list[CodeEdit] = Field(default_factory=list, max_length=12)
    context_request: RepositorySelection | None = None
    tools: list[str] = Field(default_factory=list, max_length=3)
    consultations: list[CodeConsultation] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def consistent_decision(self) -> CodeEditProposal:
        """Keep safe abstentions separate from proposals that actually modify code."""
        if (self.decision == "run_tools") != bool(self.tools):
            raise ValueError("Only tool decisions may request diagnostics.")
        if (self.decision == "consult") != bool(self.consultations):
            raise ValueError("Only consultations can dispatch specialist questions.")
        if self.context_request is not None and self.decision != "needs_context":
            raise ValueError("Only an inspection may request repository context.")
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
