"""Expose workspace notification reads and live update signals.

The service projects committed workflow events into recipient-specific inboxes.
Browser streams signal when an authorized inbox read should be refreshed.
"""

from core.v1.services.notifications.live import recipient_key, signals

__all__ = ["recipient_key", "service", "signals"]
