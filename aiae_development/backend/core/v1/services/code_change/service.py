"""Stable interface for the bounded code-change services.

CodeChangeService composes the smaller planning, editing, checking, control, review and
persistence components. Existing callers keep one stable interface while implementation
responsibilities remain separated.
"""

from core.v1.services.code_change.service_check import _CodeChangeCheck
from core.v1.services.code_change.service_context import _CodeChangeContext
from core.v1.services.code_change.service_control import _CodeChangeControl
from core.v1.services.code_change.service_core import _CodeChangeCore
from core.v1.services.code_change.service_decision import _CodeChangeDecision
from core.v1.services.code_change.service_edit import _CodeChangeEdit
from core.v1.services.code_change.service_events import _CodeChangeEvents
from core.v1.services.code_change.service_plan import _CodeChangePlan
from core.v1.services.code_change.service_review import _CodeChangeReview


class CodeChangeService(
    _CodeChangePlan,
    _CodeChangeEvents,
    _CodeChangeDecision,
    _CodeChangeEdit,
    _CodeChangeCheck,
    _CodeChangeControl,
    _CodeChangeReview,
    _CodeChangeContext,
    _CodeChangeCore,
):
    """Compose the small services behind the existing public interface."""
