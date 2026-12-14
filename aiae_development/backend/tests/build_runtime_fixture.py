"""Supply explicit Python runtime decisions for Build fixtures."""

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.build.schemas import BuildDiagnosis, BuildProject, ProjectFile
from model.api.v1.build_runtime import BuildRuntimeProfile, BuildRuntimeSelection
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.native_build_fixture import native_profile
from tests.test_build import project

_PROFILE_ID = "python-pytest"


def build_test_profile() -> BuildRuntimeProfile:
    """Run the fixture with the bundled Python pipeline and its fixed commands."""
    return native_profile(_PROFILE_ID).model_copy(
        update={"allow_project_commands": False}
    )


def profiled_project(status: int = 200) -> BuildProject:
    candidate = project(status)
    candidate.runtime_id = _PROFILE_ID
    candidate.files.append(
        ProjectFile(
            path="requirements-dev.txt", content="pytest==9.0.3\nruff==0.14.14\n"
        )
    )
    return candidate


class ProfiledBuildProvider(LifecycleProvider):
    """Model the choice of the explicit Python test profile."""

    async def generate(self, request: AIRequest) -> AIResult:
        """Choose the compatible runtime before existing QA/code fixture calls."""
        if request.response_schema is BuildRuntimeSelection:
            self.requests.append(request)
            return _agent_result(
                BuildRuntimeSelection(
                    profile_id=_PROFILE_ID,
                    rationale="Fixture fits the provisioned Python test runtime",
                    blockers=[],
                ),
                "environment",
            )
        if request.response_schema.__name__ == BuildDiagnosis.__name__:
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
