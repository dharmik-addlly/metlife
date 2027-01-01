"""Atomic model admission and restart-safe accounting for a project version.

Keep admission policy independent of the database transaction used to persist it.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.budget_store import locked_budget
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.transport_schema import request_schema
from utils.v1.connections import database
from utils.v1.errors import ProviderUnavailableError


class BudgetExhausted(ProviderUnavailableError):
    """Do not let automatic retries reset a spent allowance."""

    def __init__(self, reason: str) -> None:
        """Identify the exhausted allowance while preserving saved work."""
        self.reason = reason
        super().__init__(
            "lifecycle_budget_exhausted",
            message=f"Project budget reached ({reason}). Saved work is preserved.",
        )


def charged_output(row: Mapping, incoming: int, outgoing: int) -> int:
    """Normalize provider usage once for both the workflow and project limits."""
    reasoning = (
        0 if row.get("output_includes_reasoning") else row.get("reasoning_tokens")
    )
    return max(
        outgoing + (reasoning or 0),
        (row.get("provider_total_tokens") or 0) - incoming,
        outgoing,
    )


type Pool = Literal["primary", "recovery", "final", "extension"]


@dataclass(frozen=True)
class Limit:
    """Disjoint call and token allowances for the small project profile."""

    calls: int
    incoming: int
    outgoing: int


LIMITS: dict[Pool, Limit] = {
    "primary": Limit(32, 367_000, 68_000),
    "recovery": Limit(10, 110_000, 16_000),
    "final": Limit(4, 55_000, 8_000),
    "extension": Limit(4, 68_000, 8_000),
}
FINAL_NODES = frozenset(
    {
        "final_tests_agent",
        "post_build_tests_agent",
        "final_tests_decision_gate",
        "handover",
        "handover_agent",
    }
)


@lru_cache(maxsize=128)
def _schema_size(schema: type[BaseModel]) -> int:
    """Count the encoded schema bytes charged to each request."""
    return len(json.dumps(schema.model_json_schema()).encode())


def payload_components(
    request: AIRequest, schema: dict | None = None
) -> dict[str, int]:
    """Account for the complete logical request, including estimated framing."""
    if schema is None:
        schema = request_schema(request)
    framing = 256 + 64 * len(request.messages)
    evidence = 0
    for source in request.sources:
        framing += 128 + sum(
            len(value.encode())
            for value in (source.display_name, source.media_type, source.category)
        )
        content = source.content
        evidence += len(content if isinstance(content, bytes) else content.encode())
    return {
        "instruction_bytes": len(request.system_instruction.encode()),
        "message_bytes": sum(len(m.text.encode()) for m in request.messages),
        "source_bytes": evidence,
        "schema_bytes": _schema_size(request.response_schema)
        if schema is None
        else len(json.dumps(schema).encode()),
        "framing_bytes": framing,
    }


def request_payload_bytes(request: AIRequest) -> int:
    """Size the assembled payload including schema, framing and source labels."""
    return sum(payload_components(request).values())


def input_allowance(request: AIRequest) -> int:
    """Reserve a conservative text allowance. Binary sizes cannot bound tokens."""
    if any(isinstance(s.content, bytes) for s in request.sources):
        raise BudgetExhausted("unmetered binary input")
    return request_payload_bytes(request)


class Charge(BaseModel):
    """Unsettled calls retain their full reservation even after process loss."""

    model_config = ConfigDict(extra="forbid", strict=True)
    pool: Pool
    incoming: int = Field(ge=0)
    outgoing: int = Field(ge=0)
    digest: str
    scope: str
    settled: bool = False


class Ledger(BaseModel):
    """Store only counters, opaque identifiers and verified task receipts."""

    model_config = ConfigDict(extra="forbid", strict=True)
    profile: Literal["small-v5.1"] = "small-v5.1"
    started: float
    authorized_extension: bool
    charges: dict[str, Charge] = Field(default_factory=dict)
    verified: dict[str, str] = Field(default_factory=dict)
    overrun: bool = False
    last_progress: float | None = None

    @property
    def extension(self) -> bool:
        """Require authorization and at least one verified task receipt."""
        return self.authorized_extension and bool(self.verified)

    def may_extend(self, now: float) -> bool:
        """Require recent new integrated work for discretionary extra calls."""
        return (
            self.extension
            and self.last_progress is not None
            and (0 <= now - self.last_progress < 240)
        )

    def remaining(self, node: str, now: float) -> float:
        """A ten-minute tail stays available to final testing and packaging."""
        minutes = 36 if node in FINAL_NODES else 26
        if self.may_extend(now) or (node in FINAL_NODES and self.extension):
            minutes += 4
        left = self.started + minutes * 60 - now
        if left <= 0:
            raise BudgetExhausted("elapsed time")
        return left

    def reserve(
        self,
        key: str,
        node: str,
        scope: str,
        digest: str,
        recovery: bool,
        incoming: int,
        outgoing: int,
        now: float,
    ) -> Charge:
        """Spend only the appropriate pool and preserve unresolved reservations."""
        self.remaining(node, now)
        if self.overrun or key in self.charges:
            raise BudgetExhausted("accounting")
        repeats = sum(
            c.scope == scope
            and c.digest == digest
            and not (c.settled and c.incoming == 0 and c.outgoing == 0)
            for c in self.charges.values()
        )
        if repeats >= 4:
            raise BudgetExhausted("unchanged request")
        if node in FINAL_NODES:
            pools = ["final"]
        elif recovery or repeats:
            pools = ["recovery", "primary"]
        else:
            pools = ["primary"]
        if self.may_extend(now) and node not in FINAL_NODES:
            pools.append("extension")
        for pool in pools:
            if pool == "primary" and now - self.started >= 22 * 60:
                continue
            if pool == "recovery" and now - self.started >= 26 * 60:
                continue
            limit = LIMITS[pool]
            rows = [
                c
                for c in self.charges.values()
                if c.pool == pool
                and not (c.settled and c.incoming == 0 and c.outgoing == 0)
            ]
            available = limit.outgoing - sum(c.outgoing for c in rows)
            if (
                len(rows) >= limit.calls
                or incoming + sum(c.incoming for c in rows) > limit.incoming
                or min(available, outgoing) <= 0
            ):
                continue
            charge = Charge(
                pool=pool,
                digest=digest,
                scope=scope,
                incoming=incoming,
                outgoing=min(available, outgoing),
            )
            self.charges[key] = charge
            return charge
        raise BudgetExhausted("model calls or tokens")

    def reconcile(self, row: dict) -> None:
        """Release only known unused allowance. A repeated receipt is idempotent."""
        charge = self.charges[row["id"]]
        if charge.settled:
            return
        incoming = row.get("input_tokens")
        outgoing = row.get("output_tokens")
        if type(incoming) is not int or type(outgoing) is not int:
            return
        if incoming < 0 or outgoing < 0:
            return
        outgoing = charged_output(row, incoming, outgoing)
        if incoming > charge.incoming or outgoing > charge.outgoing:
            self.overrun = True
        charge.incoming, charge.outgoing = incoming, outgoing
        charge.settled = True


class ProjectBudget:
    """Serialize reservations in short transactions independent of stage writes."""

    def __init__(
        self,
        system_id: UUID,
        version_id: UUID,
        extension: bool,
        session_factory: Callable[[], AsyncSession] = database.session,
    ) -> None:
        """Bind reservations and local waiters to one project version."""
        self.system_id, self.version_id = system_id, version_id
        self.authorized = extension
        self.session = session_factory
        self._available = asyncio.Condition()
        self._pending: dict[str, Pool] = {}

    @asynccontextmanager
    async def locked(self) -> AsyncIterator[tuple[Ledger, float]]:
        """A new command, conversation or worker cannot refresh an existing cap."""
        async with locked_budget(
            self.session,
            self.system_id,
            self.version_id,
            lambda start: Ledger(
                started=start, authorized_extension=self.authorized
            ).model_dump(),
        ) as (row, now):
            ledger = Ledger.model_validate(row.body)
            yield ledger, now.timestamp()
            row.body = ledger.model_dump()

    async def admit(
        self, row: dict, node: str, request: AIRequest
    ) -> tuple[Charge, float]:
        """Wait only for live siblings that can return unused capacity locally."""
        incoming = input_allowance(request)
        outgoing = request.max_output_tokens or 16_384
        key = row["id"]
        async with self._available:
            while True:
                try:
                    async with self.locked() as (ledger, now):
                        charge = ledger.reserve(
                            key,
                            node,
                            row["recovery_scope"],
                            row["input_hash"],
                            row["recovery"],
                            incoming,
                            outgoing,
                            now,
                        )
                        if (
                            charge.outgoing < outgoing
                            and charge.pool in self._pending.values()
                        ):
                            # Avoid a truncated reply while a sibling holds this pool.
                            del ledger.charges[key]
                            raise BudgetExhausted("model calls or tokens")
                        timeout = ledger.remaining(node, now)
                except BudgetExhausted as error:
                    if not self._pending or error.reason != "model calls or tokens":
                        raise
                    await self._available.wait()
                    continue
                self._pending[key] = charge.pool
                return charge, timeout

    async def release(self, key: str) -> None:
        """Settle a reservation that failed locally before any model send."""
        try:
            async with self.locked() as (ledger, _):
                charge = ledger.charges.get(key)
                if charge is not None and not charge.settled:
                    charge.incoming = 0
                    charge.outgoing = 0
                    charge.settled = True
        finally:
            self._pending.pop(key, None)
            async with self._available:
                self._available.notify_all()

    async def settle(self, row: dict) -> None:
        """Release local waiters even when a worker loses its lease."""
        try:
            if (
                row.get("input_tokens") is not None
                and row.get("output_tokens") is not None
            ):
                async with self.locked() as (ledger, _):
                    ledger.reconcile(row)
        except Exception:
            if row["status"] != "failed":
                raise
            row["reconciliation"] = "reservation_retained"
        finally:
            self._pending.pop(row["id"], None)
            async with self._available:
                self._available.notify_all()

    async def remaining(self, node: str) -> float:
        """Bound local execution even in nodes without model calls."""
        async with self.locked() as (ledger, now):
            return ledger.remaining(node, now)

    async def checkpoint(self, task_id: str, artifact_id: str) -> None:
        """Only a persisted, integrated task passing checks can unlock extension."""
        async with self.locked() as (ledger, now):
            if task_id not in ledger.verified:
                ledger.last_progress = now
            ledger.verified[task_id] = artifact_id
