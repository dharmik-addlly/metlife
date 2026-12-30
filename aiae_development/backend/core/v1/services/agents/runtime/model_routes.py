"""Choose only explicitly approved routes before reserving model capacity.

Keep the caller's logical identity across fallback while recording and charging
each physical model attempt separately.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from math import ceil
from time import monotonic

from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.model_deadlines import request_watch
from utils.v1.errors import ProviderUnavailableError


@dataclass(frozen=True)
class Route:
    """Bind a provider and optional model override to a capability check."""

    name: str
    provider: AIProvider
    model: str | None = None
    supports: Callable[[AIRequest], bool] | None = None

    def accepts(self, request: AIRequest) -> bool:
        """Check support for the requested input and output contract."""
        return self.supports is None or self.supports(request)

    def resolve(self, request: AIRequest) -> AIRequest:
        """Apply the model override only to a supported request."""
        if not self.accepts(request):
            raise ProviderUnavailableError("provider_invalid_request")
        return replace(request, model=self.model) if self.model else request


class RoutedProvider:
    """Own scoped clients. Only the metered workflow may authorize fallback."""

    def __init__(
        self,
        primary: Route,
        fallback: Route | None = None,
        nodes: frozenset[str] = frozenset(),
    ) -> None:
        """Keep both route identities and the explicitly eligible fallback stages."""
        self.primary, self.fallback, self.nodes = primary, fallback, nodes
        self.route_identity = (
            primary.name,
            primary.model,
            fallback.name if fallback else None,
            fallback.model if fallback else None,
            sorted(nodes),
        )

    def alternate(self, node: str, request: AIRequest) -> Route | None:
        """Find a distinct compatible fallback for an authorized stage."""
        route = self.fallback
        if (
            route
            and node in self.nodes
            and route.accepts(request)
            and (route.name, route.model)
            != (self.primary.name, self.primary.model or request.model)
        ):
            return route
        return None

    def bind_worker_cache(self, *args: object, **kwargs: object) -> None:
        """Pass worker-scoped cache handles only to Gemini clients."""
        for route in (self.primary, self.fallback):
            if route and route.name == "gemini":
                route.provider.bind_worker_cache(*args, **kwargs)

    async def generate(self, request: AIRequest) -> AIResult:
        """Run the primary route under the request deadline."""
        async with request_watch(request):
            return await self.primary.provider.generate(self.primary.resolve(request))

    async def aclose(self) -> None:
        """Release both clients even if closing the primary raises."""
        try:
            await self.primary.provider.aclose()
        finally:
            if self.fallback:
                await self.fallback.provider.aclose()


@dataclass
class ModelHealth:
    """Isolate outages by model within a workflow. Permit one recovery probe."""

    failures: int = 0
    until: float = 0
    probing: bool = False
    completions: int = 0
    interruptions: int = 0

    def blocked(self) -> bool:
        """Report whether recovery is delayed or another probe is active."""
        return self.probing or self.until > monotonic()

    def check(self) -> None:
        """Reject traffic during cooldown and expose the remaining wait."""
        if self.blocked():
            failure = ProviderUnavailableError("provider_unavailable")
            failure.retry_after_seconds = max(1, ceil(self.until - monotonic()))
            raise failure

    def admit(self) -> bool:
        """Reserve the single probe after a cooldown expires."""
        self.check()
        if self.until:
            self.probing = True
        return self.probing

    def finish(self, code: str | None, delay: int = 0, *, probe: bool = False) -> None:
        """Update route health without letting stale successes release the probe."""
        if probe:
            self.probing = False
        if code is None:
            self.completions += 1
            if probe or not self.until:
                self.failures = self.until = 0
        elif code in TRANSPORT_ERRORS:
            self.interruptions += 1
            self.failures += 1
            if self.failures >= 3 or delay or probe:
                self.until = max(self.until, monotonic() + (delay or 30))


TRANSPORT_ERRORS = frozenset(
    {
        "provider_timeout",
        "provider_unavailable",
        "provider_rate_limit",
        "provider_quota",
    }
)


@dataclass(frozen=True)
class Dispatch:
    """Carry the original work key alongside one approved model destination."""

    node: str
    scope: str
    digest: str
    route: Route
    health: ModelHealth
    fallback: bool
    has_alternate: bool

    @classmethod
    def select(
        cls,
        provider: AIProvider,
        request: AIRequest,
        node: str,
        failures: dict[tuple[str, str], int],
        health: dict[tuple[str, str], ModelHealth],
    ) -> Dispatch:
        """Select an eligible route and preserve the original request identity."""
        task = request.recovery_task
        scope = f"{node}/{task}" if task else node
        digest = request_digest(request, provider)
        name = getattr(type(provider), "route_name", type(provider).__name__)
        route = Route(name, provider)
        alternate = None
        if isinstance(provider, RoutedProvider):
            route = provider.primary
            alternate = provider.alternate(node, request)
        state = health[route.name, route.model or request.model]
        if alternate and ((scope, digest) in failures or state.blocked()):
            route = alternate
            state = health[route.name, route.model or request.model]
        return cls(
            node,
            scope,
            digest,
            route,
            state,
            route is alternate,
            alternate is not None,
        )
