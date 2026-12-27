"""Route a governed pause to the executor that owns this conversation.

An answer is supplied only by a validated resume. Older conversations still
use their original interrupt mechanism until their lifecycle finishes.
"""

from langgraph.types import interrupt as legacy_interrupt

from core.v1.services.agents.runtime.transitions import Pause, current_step


def interrupt(gate: dict) -> dict:
    """Return the supplied answer or request one from the authorized user."""
    step = current_step.get()
    if step is None:
        return legacy_interrupt(gate)
    if step.answer is None:
        raise Pause(gate)
    return step.answer
