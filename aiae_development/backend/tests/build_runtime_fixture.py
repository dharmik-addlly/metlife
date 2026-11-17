"""Supply explicit runtime decisions for the original Build container fixtures."""

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.build.schemas import BuildDiagnosis
from model.api.v1.build_runtime import BuildRuntimeSelection
from tests.agent_stream_results import LifecycleProvider, _agent_result


class LegacyBuildProvider(LifecycleProvider):
    """Model a compatible environment decision without changing coding fixtures."""

    async def generate(self, request: AIRequest) -> AIResult:
        """Choose the compatible runtime before existing QA/code fixture calls."""
        if request.response_schema is BuildRuntimeSelection:
            self.requests.append(request)
            return _agent_result(
                BuildRuntimeSelection(
                    profile_id="python-stdlib",
                    rationale="Fixture fits the stdlib runtime",
                    blockers=[],
                ),
                "environment",
            )
        if request.response_schema is BuildDiagnosis:
            self.requests.append(request)
            return _agent_result(
                BuildDiagnosis(
                    category="application",
                    explanation="Fixture source fails its contract.",
                    evidence="Actual assertion failed.",
                    affected_paths=["app.py"],
                ),
                "diagnosis",
            )
        return await super().generate(request)


def project_repair(before, after):
    """Express fixture revisions using the same exact-anchor repair contract."""
    from core.v1.services.build.editing import ProjectRepair

    originals = {file.path: file for file in before.files}
    return ProjectRepair(
        edits=[
            dict(
                path=file.path,
                old_text=originals[file.path].content,
                new_text=file.content,
            )
            for file in after.files
            if file.path in originals and file.content != originals[file.path].content
        ],
        new_files=[file for file in after.files if file.path not in originals],
    )
