"""Bound sign-in attempts before credential lookup or password hashing.

Keep recent budgets and opaque account identifiers in the API process.
"""

from hashlib import sha256
from math import ceil
from time import monotonic

from fastapi import Request

from model.api.v1.auth import LoginRequest
from utils.v1.errors import LoginRateLimitError

_WINDOW_SECONDS = 60
_MAX_TRACKED_KEYS = 4096


class LoginAdmission:
    """Per API process minute budgets, independent of password correctness."""

    def __init__(self) -> None:
        """Initialize a bounded window for this application process."""
        self._expires_at = 0.0
        self._counts: dict[tuple[str, str], int] = {}

    def admit(self, client: str, account: str, now: float) -> None:
        """Charge the peer and peer-account budgets before accessing credentials."""
        if now >= self._expires_at:
            self._counts.clear()
            self._expires_at = now + _WINDOW_SECONDS
        account_digest = sha256(account.encode()).hexdigest()
        budgets = [((client, ""), 30), ((client, account_digest), 8)]
        retry_after = max(1, ceil(self._expires_at - now))
        if len(self._counts) + sum(key not in self._counts for key, _ in budgets) > (
            _MAX_TRACKED_KEYS
        ):
            raise LoginRateLimitError(retry_after)
        if any(self._counts.get(key, 0) >= limit for key, limit in budgets):
            raise LoginRateLimitError(retry_after)
        for key, _ in budgets:
            self._counts[key] = self._counts.get(key, 0) + 1


def admit_login(request: Request, payload: LoginRequest) -> None:
    """Use the transport peer as resolved by the ASGI server's proxy policy."""
    state = request.app.state
    if not hasattr(state, "login_admission"):
        state.login_admission = LoginAdmission()
    state.login_admission.admit(
        request.client.host if request.client else "",
        str(payload.email or payload.username),
        monotonic(),
    )
