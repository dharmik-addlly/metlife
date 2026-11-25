"""Model-selected repository evidence, independent of project language or framework."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RepositorySelection(BaseModel):
    """Choose supporting files and literal queries in an authorized repository."""

    model_config = ConfigDict(extra="forbid")
    status: Literal["inspect", "ready", "blocked"] = "inspect"

    paths: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=20
    )
    queries: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(
        default_factory=list, max_length=6
    )
    gaps: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=10
    )

    @field_validator("queries")
    @classmethod
    def literal_queries(cls, values: list[str]) -> list[str]:
        """Reject empty or multiline searches instead of accepting command syntax."""
        if any(
            not value.strip() or any(ord(c) < 32 for c in value) for value in values
        ):
            raise ValueError("Search terms must be nonempty single-line literals.")
        return list(dict.fromkeys(values))
