"""Operator-provisioned verification commands selectable by the planning model."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CodeCheckProfile(BaseModel):
    """Bind an exact trusted command to its purpose and observable test evidence."""

    model_config = ConfigDict(extra="forbid")
    argv: list[str] = Field(min_length=1, max_length=80)
    purpose: str = Field(min_length=10, max_length=1000)
    kind: Literal["quality", "test"]
    report_format: Literal["junit"] | None = None

    @model_validator(mode="after")
    def report_contract(self) -> CodeCheckProfile:
        """Require test commands to write an independently parsed execution report."""
        if any(
            not token or len(token) > 2000 or "\x00" in token for token in self.argv
        ):
            raise ValueError("Command arguments must be bounded nonempty strings.")
        marker = any("${REPORT}" in token for token in self.argv)
        if self.kind == "test" and (self.report_format != "junit" or not marker):
            raise ValueError("Test profiles require JUnit output using ${REPORT}.")
        if self.kind == "quality" and (self.report_format or marker):
            raise ValueError("Quality profiles cannot claim behavioral test evidence.")
        return self
