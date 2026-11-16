"""Reuse approved design fixtures to exercise governed implementation planning."""

from sqlalchemy import select

from core.v1.api.agents.planning_api import router as planning_router
from core.v1.api.agents.prototype_api import router as prototype_router
from core.v1.services.planning.generation import PLANNING_INPUTS
from model.database.v1 import AccessAssignment, WorkItem
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.planning_results import task_plan
from tests.prototype_fixture import PrototypeLifecycleCase
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import LifecycleStage, RoleKey


class PlanningLifecycleCase(RequirementsLifecycleCase):
    add_input = PrototypeLifecycleCase.add_input

    async def asyncSetUp(self):
        await super().asyncSetUp()
        try:
            self.app.include_router(planning_router, prefix="/systems")
            self.app.include_router(prototype_router, prefix="/systems")
            self.system.current_stage = LifecycleStage.PLANNING
            self.conversation.stage_key = LifecycleStage.PLANNING
            existing = set(
                await self.session.scalars(
                    select(AccessAssignment.role_key).where(
                        AccessAssignment.user_id == self.principal.user_id,
                        AccessAssignment.system_id == self.system.id,
                    )
                )
            )
            self.grant_roles(
                *(
                    r
                    for r in (
                        RoleKey.BUSINESS_OWNER,
                        RoleKey.TECHNICAL_OWNER,
                        RoleKey.QA_LEAD,
                    )
                    if r not in existing
                )
            )
            await self.session.flush()
            self.input_artifacts = []
            for kind in ("requirement_baseline", *PLANNING_INPUTS):
                self.input_artifacts.append(await self.add_input(kind))
            self.session.add(
                WorkItem(
                    system_version_id=self.system.working_version_id,
                    item_revision=1,
                    item_type="requirement",
                    item_key="REQ-001",
                    title="Permission",
                    description="Check consent",
                    acceptance_criteria="Unknown consent blocks contact",
                    status="approved",
                )
            )
            self.set_planning_outputs()
            await self.session.commit()
        except BaseException:
            await super().asyncTearDown()
            raise

    def set_planning_outputs(self, title="Permission implementation"):
        self.provider = LifecycleProvider([_agent_result(task_plan(title), "p")])

    async def start_planning(self):
        response = await self._stream({"action": "start_planning"})
        self.assertEqual(response.status_code, 200, response.text)
        return response, self._event_data(response, "planning_completed")[
            "implementation_plan_artifact_id"
        ]
