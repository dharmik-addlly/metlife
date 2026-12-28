"""Typed tools registered by an authorized application, never by model input.

Validate the entire batch before dispatch. Only reads can overlap or retry.
Side effects require separate exact approval. Trusted resolvers may declare
independent resources. Unscoped side effects exclude the entire session.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from core.v1.services.agents.runtime.concurrency import gather_ordered


class Contract(BaseModel):
    """Disallow coercion and unrecognized tool fields."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Action(Contract):
    """A named tool request with JSON arguments."""

    name: str = Field(min_length=1)
    arguments: dict[str, JsonValue]


class Observation(Contract):
    """A checked tool result and its actual attempt metrics."""

    name: str
    output: dict[str, JsonValue]
    attempts: int
    elapsed_ms: float
    queue_ms: float = 0.0
    execution_ms: float = 0.0


class Policy(Contract):
    """Define the capability required and the maximum cost of one call."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    permission: str = Field(min_length=1)
    risk: Literal["read", "write", "execute"]
    seconds: float = Field(default=30, gt=0, le=3600)
    retries: int = Field(default=0, ge=0, le=3)


@dataclass(frozen=True, slots=True)
class Tool:
    """Bind typed input and output schemas to a trusted async handler."""

    policy: Policy
    inputs: type[BaseModel]
    outputs: type[BaseModel]
    handler: Callable[[BaseModel], Awaitable[dict]]
    resources: Callable[[BaseModel], frozenset[str]] | None = None


@dataclass(frozen=True, slots=True, eq=False)
class _Claim:
    """Claim every key atomically to avoid lock ordering deadlocks."""

    keys: frozenset[str]
    exclusive: bool

    def conflicts(self, other: _Claim) -> bool:
        """An empty key set spans the session, including newly registered resources."""
        return (self.exclusive or other.exclusive) and (
            not self.keys or not other.keys or not self.keys.isdisjoint(other.keys)
        )


class ToolSession:
    """Issue observations only from validated results in this permission scope."""

    def __init__(
        self,
        tools: Sequence[Tool],
        permissions: frozenset[str],
        *,
        parallelism: int = 4,
        approve: Callable[[Action], Awaitable[bool]] | None = None,
    ) -> None:
        """Capture the permissions granted to this execution only."""
        self.tools = {tool.policy.name: tool for tool in tools}
        if len(self.tools) != len(tools) or not 1 <= parallelism <= 32:
            raise ValueError("Invalid tool registry or concurrency")
        self.permissions, self.parallelism, self.approve = (
            permissions,
            parallelism,
            approve,
        )
        self._active: set[_Claim] = set()
        self._waiting: dict[_Claim, asyncio.Future[None]] = {}

    def prepare(self, action: Action) -> tuple[Tool, BaseModel]:
        """Reject unavailable tools or invalid arguments before running a batch."""
        tool = self.tools.get(action.name)
        if not tool or tool.policy.permission not in self.permissions:
            raise PermissionError("Tool not permitted in this session")
        return tool, tool.inputs.model_validate(action.arguments, strict=True)

    async def _invoke(
        self, tool: Tool, inputs: BaseModel, submitted: float
    ) -> Observation:
        """Validate approval and output within a single deadline."""
        policy = tool.policy
        started = asyncio.get_running_loop().time()
        retries = policy.retries if policy.risk == "read" else 0
        if policy.risk != "read":
            action = Action(name=policy.name, arguments=inputs.model_dump(mode="json"))
            if not self.approve or not await self.approve(action):
                raise PermissionError("This action needs approval")
        for attempt in range(retries + 1):
            if asyncio.get_running_loop().time() >= submitted + policy.seconds:
                raise TimeoutError("Tool expired before invocation")
            try:
                raw = await tool.handler(inputs)
            except TimeoutError, ConnectionError:
                if attempt == retries:
                    raise
                await asyncio.sleep(0.1 * 2**attempt)
            else:
                output = tool.outputs.model_validate(raw, strict=True)
                finished = asyncio.get_running_loop().time()
                return Observation(
                    name=policy.name,
                    attempts=attempt + 1,
                    elapsed_ms=1000 * (finished - submitted),
                    queue_ms=1000 * (started - submitted),
                    execution_ms=1000 * (finished - started),
                    output=output.model_dump(mode="json", exclude_unset=True),
                )
        raise AssertionError("Tool did not return a result")

    def _admit_waiters(self) -> None:
        """Reserve only free slots, preserving priority for earlier conflicting jobs."""
        blocked = []
        granted = []
        for claim, ready in self._waiting.items():
            if len(self._active) >= self.parallelism:
                break
            if ready.cancelled():
                continue
            if any(claim.conflicts(c) for c in self._active) or any(
                claim.conflicts(c) for c in blocked
            ):
                blocked.append(claim)
                continue
            self._active.add(claim)
            granted.append(claim)
            ready.set_result(None)
        for claim in granted:
            del self._waiting[claim]

    async def _dispatch(
        self, tool: Tool, inputs: BaseModel, claim: _Claim, submitted: float
    ) -> Observation:
        """Respect both the session limit and earlier conflicting waiters."""
        deadline = submitted + tool.policy.seconds
        async with asyncio.timeout_at(deadline):
            try:
                if (
                    len(self._active) < self.parallelism
                    and not any(claim.conflicts(c) for c in self._active)
                    and not any(claim.conflicts(c) for c in self._waiting)
                ):
                    self._active.add(claim)
                else:
                    ready = asyncio.get_running_loop().create_future()
                    self._waiting[claim] = ready
                    await ready
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("Tool expired in queue")
                return await self._invoke(tool, inputs, submitted)
            finally:
                # Cancellation can race with a grant before the task resumes.
                self._active.discard(claim)
                self._waiting.pop(claim, None)
                if self._waiting and len(self._active) < self.parallelism:
                    self._admit_waiters()

    async def run(self, actions: Sequence[Action]) -> list[Observation]:
        """Check every claim before running reads or one approved effect."""
        if len(actions) > 64:
            raise ValueError("Tool batch exceeds 64 actions")
        submitted = asyncio.get_running_loop().time()
        jobs = []
        for action in actions:
            tool, inputs = self.prepare(action)
            exclusive = tool.policy.risk != "read"
            if exclusive and len(actions) != 1:
                raise ValueError("Submit a side effect separately")
            keys = frozenset()
            if tool.resources is not None:
                keys = tool.resources(inputs)
                if not isinstance(keys, frozenset) or any(
                    not isinstance(k, str) or not k.strip() for k in keys
                ):
                    raise ValueError("Invalid tool resource keys")
            jobs.append((tool, inputs, _Claim(keys, exclusive)))
        if len(jobs) == 1:
            return [await self._dispatch(*jobs[0], submitted)]
        # All deadlines start together. The session itself limits active handlers.
        return await gather_ordered(self._dispatch(*job, submitted) for job in jobs)
