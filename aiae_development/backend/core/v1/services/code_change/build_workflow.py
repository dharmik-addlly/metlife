"""Stable facade for build, review, and bounded repair."""

from core.v1.services.code_change.build_assessment import _BuildAssessment
from core.v1.services.code_change.build_decision import _BuildDecision
from core.v1.services.code_change.build_review import _BuildReview
from core.v1.services.code_change.build_runner import _BuildRunner


class CodeBuildWorkflow(_BuildRunner, _BuildAssessment, _BuildReview, _BuildDecision):
    """Compose build stages behind the existing workflow interface."""
