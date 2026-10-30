"""Stable facade for build, review, and bounded repair.

The facade combines build runner, assessment, review and decision components behind one
public workflow type. Agent-stream code calls this interface instead of individual build
components.
"""

from core.v1.services.code_change.build_assessment import _BuildAssessment
from core.v1.services.code_change.build_decision import _BuildDecision
from core.v1.services.code_change.build_review import _BuildReview
from core.v1.services.code_change.build_runner import _BuildRunner


class CodeBuildWorkflow(_BuildRunner, _BuildAssessment, _BuildReview, _BuildDecision):
    """Compose build stages behind the existing workflow interface."""
