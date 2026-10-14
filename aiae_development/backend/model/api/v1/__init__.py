from typing import TypeVar

from pydantic import BaseModel, Field

from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT

DataT = TypeVar("DataT")


class APIResponse[DataT](BaseModel):
    success: bool
    message: str | None = None
    data: DataT | None = None
    status_code: int


class Page[DataT](BaseModel):
    items: list[DataT]
    total: int = Field(ge=0)
    limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT)
    offset: int = Field(default=0, ge=0)
