"""Init support for the AIAE backend.

This module marks the v1 package and exposes its supported public interface to
callers.
"""

from typing import TypeVar

from pydantic import BaseModel, Field

from model.api.v1.source import (
    ArtifactObjectResponse,
    ArtifactResponse,
    SourceCategoryResponse,
)
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT

DataT = TypeVar("DataT")


class APIResponse[DataT](BaseModel):
    """Serialize standard JSON envelopes with the HTTP status code last."""

    success: bool
    message: str | None = None
    data: DataT | None = None
    status_code: int


class Page[DataT](BaseModel):
    """Define the data and behavior for page."""

    items: list[DataT]
    total: int = Field(ge=0)
    limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT)
    offset: int = Field(default=0, ge=0)


__all__ = [
    "APIResponse",
    "ArtifactObjectResponse",
    "ArtifactResponse",
    "Page",
    "SourceCategoryResponse",
]
