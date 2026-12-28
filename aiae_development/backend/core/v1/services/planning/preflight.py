"""Stop unresolved acceptance gaps at the plan approval boundary.

Human and policy decisions check the same verified test evidence that Build
uses. A comment or a sign-off cannot substitute for an executable assignment.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    latest_artifact_object,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle, TestPrerequisites
from core.v1.services.planning.test_dependencies import (
    validate_prerequisites,
    validate_test_placement,
)
from core.v1.services.requirements.case_baseline import case_sections, deferred_tests
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ConflictError, ProviderUnavailableError


class UnmappedTests(ConflictError):
    """Only exact approved inputs can be considered for test setup repair."""

    def __init__(self, ids: set[str]) -> None:
        """Keep affected identifiers available for targeted planning repair."""
        self.ids = ids
        super().__init__(
            "Reconcile unmapped approved acceptance tests before Build: "
            + ", ".join(sorted(ids))
        )


def require_named_fixtures(baseline: str, raw: str) -> None:
    """Fail closed for missing stored prerequisites before planning or Build."""
    from pydantic import ValidationError

    from core.v1.services.delivery_stages.schemas import SyntheticDataset
    from core.v1.services.delivery_stages.validation import (
        named_preconditions,
        validate_fixture_coverage,
    )

    cases = case_sections(baseline)
    active = cases.keys() - deferred_tests(baseline).keys()
    named = {key for key in active if named_preconditions(cases[key])}
    if not named:
        return
    try:
        dataset = SyntheticDataset.model_validate_json(raw)
    except ValidationError as error:
        raise ConflictError("Verify the approved fixture before planning.") from error
    if dataset.origin == "uploaded":
        stored = {
            value
            for table in dataset.tables
            for row in table.rows
            for value in row
            if isinstance(value, str)
        }
        absent = sorted(
            key for key in named if named_preconditions(cases[key]) - stored
        )
        if absent:
            raise ConflictError(
                "Missing named records in the approved upload for " + ", ".join(absent)
            )
        return
    dataset = dataset.model_copy(
        update={
            "scenario_coverage": [
                case
                for case in dataset.scenario_coverage
                if getattr(case, "test_id", None) in named
            ],
        }
    )
    try:
        validate_fixture_coverage(dataset, {key: cases[key] for key in named})
    except ProviderUnavailableError as error:
        raise ConflictError(
            "Correct the synthetic dataset before marking these tests ready. "
            + error.detail
        ) from error


def require_test_owners(plan: PlanningBundle, baseline: str) -> None:
    """Do not waive an executable test because it is optional."""
    missing = {c.test_id for c in plan.test_dependencies if c.status == "unmapped"}
    if not plan.test_dependencies:
        # Legacy plans have assignments on the tasks but no separate audit ledger.
        assigned = {key for task in plan.plan.tasks for key in task.test_ids}
        missing = case_sections(baseline).keys() - assigned
    if missing and (active := missing - deferred_tests(baseline).keys()):
        raise UnmappedTests(active)


async def require_plan_ready(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    artifact_id: UUID,
    subject_hash: str,
) -> None:
    """Check the specific version under review before recording approval."""
    row = await latest_artifact_object(
        session, system_id, version_id, "implementation_plan"
    )
    if (
        row is None
        or row[0].id != artifact_id
        or row[1].checksum_sha256 != subject_hash
    ):
        raise ConflictError("The plan changed before approval.")
    test_artifact, tests = await approved_input(
        session, system_id, version_id, "test_case_baseline"
    )
    raw, baseline = await ArtifactEvidenceService.read_texts(storage, [row[1], tests])
    plan = PlanningBundle.model_validate_json(raw)
    if not any(
        i.kind == "test_case_baseline"
        and i.artifact_id == test_artifact.id
        and i.object_id == tests.id
        and i.checksum_sha256 == tests.checksum_sha256
        for i in plan.inputs
    ):
        raise ConflictError("Test cases changed before plan approval.")
    fixture = next((i for i in plan.inputs if i.kind == "synthetic_dataset"), None)
    data = ""
    if fixture:
        artifact, obj = await approved_input(
            session, system_id, version_id, fixture.kind
        )
        if (fixture.artifact_id, fixture.object_id, fixture.checksum_sha256) != (
            artifact.id,
            obj.id,
            obj.checksum_sha256,
        ):
            raise ConflictError("Synthetic data changed before plan approval.")
        (data,) = await ArtifactEvidenceService.read_texts(storage, [obj])
    # Older plans may lack a fixture reference. The same named prerequisites
    # must hold for policy approval and for a human decision.
    require_named_fixtures(baseline, data)
    require_test_owners(plan, baseline)
    if plan.test_dependencies:
        try:
            validate_prerequisites(
                TestPrerequisites(cases=plan.test_dependencies), plan.plan, baseline
            )
            validate_test_placement(
                plan.plan, plan.test_dependencies, allow_unmapped=True
            )
        except ProviderUnavailableError as error:
            raise ConflictError(error.detail) from error
