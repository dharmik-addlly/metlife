from typing import TypeVar

from pydantic import BaseModel

DataT = TypeVar("DataT")


class APIResponse[DataT](BaseModel):
    success: bool
    message: str | None = None
    data: DataT | None = None
    status_code: int
