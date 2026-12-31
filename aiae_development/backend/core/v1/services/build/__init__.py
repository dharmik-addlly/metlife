"""Public application Build interface using folders and isolated checks instead of Git.

Generation consumes approved lifecycle artifacts; readers expose immutable candidates,
check evidence and source ZIPs. GitHub remains an independent optional integration.
"""

from typing import TYPE_CHECKING

from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle

if TYPE_CHECKING:
    from core.v1.services.build.activity import read_build_task_activity
    from core.v1.services.build.business_uat import BusinessUATPreparationRequired
    from core.v1.services.build.decisions import project_build_decisions
    from core.v1.services.build.generation import BuildGenerationService
    from core.v1.services.build.handover import (
        AZURE_SETUP_GUIDE,
        handover_entry,
        handover_manifest,
        handover_package,
        handover_zip,
        prepare_handover_uat,
    )
    from core.v1.services.build.handover_preview import spreadsheet_preview


def __getattr__(name: str) -> object:
    """Load orchestration only when requested, keeping readers independent of
    GitHub.
    """
    if name == "prepare_build_contract":
        from core.v1.services.build.contract_preparation import prepare_build_contract

        return prepare_build_contract
    if name == "BuildGenerationService":
        from core.v1.services.build.generation import BuildGenerationService

        return BuildGenerationService
    if name == "FinalTestReader":
        from core.v1.services.build.final_evidence import FinalTestReader

        return FinalTestReader
    if name == "FinalTestReport":
        from core.v1.services.build.final_testing import FinalTestReport

        return FinalTestReport
    if name in {
        "AZURE_SETUP_GUIDE",
        "handover_entry",
        "handover_manifest",
        "handover_package",
        "handover_zip",
        "prepare_handover_uat",
    }:
        from core.v1.services.build import handover

        return getattr(handover, name)
    if name == "spreadsheet_preview":
        from core.v1.services.build.handover_preview import spreadsheet_preview

        return spreadsheet_preview
    if name == "BusinessUATPreparationRequired":
        from core.v1.services.build.business_uat import BusinessUATPreparationRequired

        return BusinessUATPreparationRequired
    if name == "read_build_task_activity":
        from core.v1.services.build.activity import read_build_task_activity

        return read_build_task_activity
    if name == "project_build_decisions":
        from core.v1.services.build.decisions import project_build_decisions

        return project_build_decisions
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AZURE_SETUP_GUIDE",
    "FinalTestReader",
    "FinalTestReport",
    "BuildGenerationService",
    "BuildReader",
    "BuildBundle",
    "BusinessUATPreparationRequired",
    "handover_entry",
    "handover_manifest",
    "handover_package",
    "handover_zip",
    "prepare_handover_uat",
    "prepare_build_contract",
    "project_build_decisions",
    "read_build_task_activity",
    "spreadsheet_preview",
]
