"""Provider-neutral asynchronous AI request and response contracts.

These dataclasses describe model messages, evidence sources, requests and results
without depending on Gemini. The AIProvider protocol lets workflow services use any
compliant asynchronous model integration.
"""

from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel

OutputT = TypeVar("OutputT", bound=BaseModel, default=BaseModel, covariant=True)


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Carry one ordered user or assistant message into an AI request."""

    role: Literal["user", "assistant"]
    text: str
    questions_with_replies: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject message roles outside the provider-neutral contract."""
        if self.role not in {"user", "assistant"}:
            raise ValueError("AI message role must be user or assistant.")


@dataclass(frozen=True, slots=True)
class AISource:
    """Carry one approved source artifact and its content into an AI request."""

    artifact_id: UUID
    display_name: str
    category: str
    media_type: str
    content: str | bytes


@dataclass(frozen=True, slots=True)
class AIRequest:
    """Define a complete provider-neutral request for structured AI output."""

    system_instruction: str
    messages: tuple[AIMessage, ...]
    sources: tuple[AISource, ...]
    response_schema: type[BaseModel]
    model: str
    prompt_version: str
    thinking_level: Literal["low", "medium", "high"]


@dataclass(frozen=True, slots=True)
class AIResult(Generic[OutputT]):
    """Return validated model output with usage, timing, and integrity metadata."""

    output: OutputT
    provider: str
    model: str
    input_token_count: int | None
    output_token_count: int | None
    latency_ms: int
    response_hash: str
    cached_input_token_count: int | None = None


class AIProvider(Protocol):
    """Define the asynchronous AI operations available to workflow services."""

    async def generate(self, request: AIRequest) -> AIResult:
        """Generate and validate structured output for an approved request."""
        ...

    async def aclose(self) -> None:
        """Close the provider client and release network resources."""
        ...
