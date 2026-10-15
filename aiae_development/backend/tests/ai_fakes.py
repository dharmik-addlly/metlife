"""Deterministic AI provider doubles shared by service tests."""

from collections import deque
from collections.abc import Iterable

from core.v1.services.agents.provider_contracts import AIRequest, AIResult


class FakeAIProvider:
    """Return queued results without credentials or network access."""

    def __init__(self, results: Iterable[AIResult] = ()) -> None:
        self.results = deque(results)
        self.requests: list[AIRequest] = []
        self.closed = False

    async def generate(self, request: AIRequest) -> AIResult:
        self.requests.append(request)
        if not self.results:
            raise AssertionError("FakeAIProvider has no queued result.")
        return self.results.popleft()

    async def aclose(self) -> None:
        self.closed = True
