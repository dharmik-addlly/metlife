"""Application-specific exception types.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from pathlib import Path
from traceback import walk_tb

QUALITY_REVIEW_PAUSE = (
    "The generated work needs another check against the approved requirements. "
    "Retry this step to continue."
)
PROVIDER_REQUEST_REJECTED = "The AI service rejected the request sent by AIAE."


# These codes identify model output, infrastructure or platform configuration.
# Safety refusals and generic workflow errors can require a change to project inputs.
ENGINEERING_PROVIDER_ERRORS = frozenset(
    {
        "provider_invalid_response",
        "provider_invalid_request",
        "provider_output_truncated",
        "provider_unavailable",
        "provider_timeout",
        "provider_rate_limit",
        "provider_quota",
        "provider_authentication",
        "provider_disabled",
        "provider_not_configured",
    }
)


def public_build_pause(error_code: str | None, *, earlier: bool = False) -> str | None:
    """Describe a technical Build stop without exposing internal repair instructions."""
    if (
        error_code != "build_checks_failed"
        and error_code not in ENGINEERING_PROVIDER_ERRORS
    ):
        return None
    if earlier:
        if error_code == "provider_invalid_response":
            return "The generated output did not pass validation in this attempt."
        if error_code == "build_checks_failed":
            return "The build checks or review did not pass in this attempt."
        return "This Build attempt ended because of a technical issue."
    if error_code == "provider_authentication":
        return (
            "Build could not continue because the AI service could not sign in. "
            "Ask your workspace administrator to restore access, then retry."
        )
    if error_code in {"provider_not_configured", "provider_disabled"}:
        return (
            "Build could not continue because the AI service is not ready. "
            "Ask your workspace administrator to check its setup, then retry."
        )
    return "Build is paused for technical review."


def public_review_message(message: str) -> str:
    """Translate historical review messages that embedded private findings."""
    if message.startswith("Generated output failed quality review:"):
        return QUALITY_REVIEW_PAUSE
    return message


def error_path(error: BaseException) -> str:
    """Identify failing code without logging source, inputs, or local variables."""
    return " > ".join(
        f"{Path(frame.f_code.co_filename).name}:{line}:{frame.f_code.co_name}"
        for frame, line in walk_tb(error.__traceback__)
    )


class DomainError(Exception):
    """Expected application error safe to expose through the API."""

    status_code = 500

    def __init__(self, message: str) -> None:
        """Initialize the domain error with its required dependencies."""
        self.message = message
        super().__init__(message)


class BadRequestError(DomainError):
    """Report a bad request error failure with a stable backend meaning."""

    status_code = 400


class AuthenticationError(DomainError):
    """Report a authentication error failure with a stable backend meaning."""

    status_code = 401


class AuthorizationError(DomainError):
    """Report a authorization error failure with a stable backend meaning."""

    status_code = 403


class NotFoundError(DomainError):
    """Report a not found error failure with a stable backend meaning."""

    status_code = 404


class ConflictError(DomainError):
    """Report a conflict error failure with a stable backend meaning."""

    status_code = 409


class ArtifactInputsChanged(ConflictError):
    """The approved evidence or project feedback changed while a draft was running."""


class MappingRevisionRequired(ConflictError):
    """An independently reviewed ER design needs a change to its approved mapping."""


class ConversationBusyError(ConflictError):
    """The conversation's PostgreSQL lock still belongs to another execution."""


class BuildChecksFailedError(DomainError):
    """The source or its review failed and the exact evidence remains available."""

    status_code = 422
    error_code = "build_checks_failed"

    def __init__(
        self,
        message: str,
        *,
        task_id: str | None = None,
        artifact_id: str | None = None,
        repair_key: str | None = None,
        candidate_key: str | None = None,
    ) -> None:
        """Bind a saved repair without exposing code or private findings."""
        super().__init__(message)
        self.task_id = task_id
        self.artifact_id = artifact_id
        self.repair_key = repair_key
        self.candidate_key = candidate_key


class BuildDecisionRequired(ConflictError):
    """A build can continue once owners answer these exact scoped decisions."""

    def __init__(
        self,
        message: str,
        scope_key: str,
        decision_ids: list[str],
        reviewed_answers: dict[str, str] | None = None,
    ) -> None:
        """Keep the reviewed answers so the worker can detect concurrent replies."""
        super().__init__(message)
        self.scope_key = scope_key
        self.decision_ids = decision_ids
        self.reviewed_answers = reviewed_answers or {}


class LoginRateLimitError(DomainError):
    """Report a temporary login admission limit with a retry hint."""

    status_code = 429

    def __init__(self, retry_after: int) -> None:
        """Return a generic login error and the safe time before retry."""
        self.retry_after = retry_after
        super().__init__("Too many sign-in attempts. Try again shortly.")


class ProviderUnavailableError(DomainError):
    """Safe provider failure with an internal operational code."""

    status_code = 503
    recovery_checkpoint_id: str | None = None
    recoverable_response = False
    rejected_build_checkpoint: tuple[str, str] | None = None

    @property
    def recoverable(self) -> bool:
        """Whether another provider attempt could succeed with the same inputs."""
        return self.recoverable_response or self.error_code in {
            "provider_unavailable",
            "provider_timeout",
            "provider_rate_limit",
            "provider_quota",
        }

    @property
    def retryable_generation(self) -> bool:
        """Allow a fresh reply for transport or response-format failures."""
        return self.recoverable or (
            type(self) is ProviderUnavailableError
            and self.error_code
            in {"provider_invalid_response", "provider_output_truncated"}
        )

    def __init__(self, error_code: str, *, message: str | None = None) -> None:
        """Keep a stable operational code and a safe message for the project."""
        self.error_code = error_code
        default_message = {
            "provider_invalid_response": "The AI response could not be validated.",
            "provider_invalid_request": PROVIDER_REQUEST_REJECTED,
        }.get(error_code, "AI provider is temporarily unavailable.")
        super().__init__(message or default_message)


class SavedBuildRepairError(ProviderUnavailableError):
    """An unfinished source repair can resume from its saved corrections."""

    recoverable_response = True
