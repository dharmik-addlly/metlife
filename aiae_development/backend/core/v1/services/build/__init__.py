"""Public application Build interface using folders and isolated checks instead of Git.

Generation consumes approved lifecycle artifacts; readers expose immutable candidates,
check evidence and source ZIPs. GitHub remains an independent optional integration.
"""

from typing import TYPE_CHECKING

from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle

if TYPE_CHECKING:
    from core.v1.services.build.activity import read_build_task_activity
    from core.v1.services.build.decisions import project_build_decisions
    from core.v1.services.build.generation import BuildGenerationService
    from core.v1.services.build.handover import handover_zip


def __getattr__(name: str) -> object:
    """Load orchestration only when requested, keeping readers independent of
    GitHub.
    """
    if name == "BuildGenerationService":
        from core.v1.services.build.generation import BuildGenerationService

        return BuildGenerationService
    if name == "FinalTestReader":
        from core.v1.services.build.final_evidence import FinalTestReader

        return FinalTestReader
    if name == "FinalTestReport":
        from core.v1.services.build.final_testing import FinalTestReport

        return FinalTestReport
    if name == "handover_zip":
        from core.v1.services.build.handover import handover_zip

        return handover_zip
    if name == "read_build_task_activity":
        from core.v1.services.build.activity import read_build_task_activity

        return read_build_task_activity
    if name == "project_build_decisions":
        from core.v1.services.build.decisions import project_build_decisions

        return project_build_decisions
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "FinalTestReader",
    "FinalTestReport",
    "BuildGenerationService",
    "BuildReader",
    "BuildBundle",
    "handover_zip",
    "project_build_decisions",
    "read_build_task_activity",
]
