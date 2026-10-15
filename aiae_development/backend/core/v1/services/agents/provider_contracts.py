"""Provider-neutral asynchronous AI request and response contracts."""

from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class AIMessage:
    role: Literal["user", "assistant"]
    text: str

    def __post_init__(self) -> None:
        if self.role not in {"user", "assistant"}:
            raise ValueError("AI message role must be user or assistant.")


@dataclass(frozen=True, slots=True)
class AISource:
    artifact_id: UUID
    display_name: str
    category: str
    media_type: str
    content: str | bytes


@dataclass(frozen=True, slots=True)
class AIRequest:
    system_instruction: str
    messages: tuple[AIMessage, ...]
    sources: tuple[AISource, ...]
    response_schema: type[BaseModel]
    model: str
    prompt_version: str
    max_output_tokens: int
    thinking_level: Literal["low"]


@dataclass(frozen=True, slots=True)
class AIResult:
    output: BaseModel
    provider: str
    model: str
    input_token_count: int | None
    output_token_count: int | None
    latency_ms: int
    response_hash: str


class AIProvider(Protocol):
    async def generate(self, request: AIRequest) -> AIResult: ...

    async def aclose(self) -> None: ...
