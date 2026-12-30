"""Reusable approved-baseline fixtures for the Prototype integration tests.

Fixture approvals exist only inside a rollback-isolated test transaction. Model outputs
are explicit test doubles; production generation continues to require real approvals.
"""

from datetime import UTC, datetime
from uuid import uuid4

from core.v1.api.agents.prototype_api import router as prototype_router
from core.v1.services.lifecycle.evidence_queries import required_roles
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
)
from core.v1.services.prototype.generation import PROTOTYPE_INPUTS
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypePlan,
    PrototypeScreen,
)
from model.database.v1 import AccessAssignment, Approval
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import (
    ArtifactClassification,
    AssignmentStatus,
    LifecycleStage,
    RoleKey,
)

STATES = {"normal", "empty", "loading", "invalid", "success", "error", "denied"}


def prototype_plan(title="Contact review") -> PrototypePlan:
    return PrototypePlan(
        title=title,
        summary="Review contact permission",
        design_guidance="Accessible blue forms, system typography "
        "and responsive spacing.",
        screens=[
            dict(
                screen_id="SCR-001",
                title=title,
                route="/contact",
                purpose="Review permission before contact",
                roles=["advisor"],
                requirement_ids=["REQ-001"],
                task_ids=["TASK-001"],
                fields=[
                    dict(
                        name="consent",
                        label="Consent",
                        data_reference="lead.consent",
                        validation="Confirmed consent required",
                    )
                ],
                interactions=[
                    dict(
                        label="Review",
                        behavior="Open confirmation",
                        target_screen_id="SCR-002",
                    )
                ],
                states=sorted(STATES),
                open_decisions=[],
            ),
            dict(
                screen_id="SCR-002",
                title="Confirmation",
                route="/confirmation",
                purpose="Confirm selected contact",
                roles=["advisor"],
                requirement_ids=["REQ-001"],
                task_ids=["TASK-001"],
                fields=[],
                interactions=[],
                states=sorted(STATES),
                open_decisions=[],
            ),
        ],
        journeys=[
            dict(
                actor="advisor",
                goal="Review contact permission",
                entry_condition="The advisor has a contact draft to review.",
                screen_ids=["SCR-001", "SCR-002"],
                success_signal="Confirmation shows the reviewed draft.",
                recovery="Return to edit while keeping the draft.",
            )
        ],
        coverage=[
            dict(
                requirement_id="REQ-001",
                disposition="screens",
                screen_ids=["SCR-001", "SCR-002"],
                rationale="Review and confirm the permitted action",
            )
        ],
        open_decisions=[],
        criterion_coverage=[
            dict(
                requirement_id="REQ-001",
                source_quote="Only contact leads with confirmed consent.",
                acceptance_criterion=outcome,
                task_ids=[task_id],
                disposition=disposition,
                screen_ids=screen_ids,
                rationale="Each outcome has explicit view or backend coverage.",
            )
            for outcome, task_id, disposition, screen_ids in [
                (
                    "Permission is inspectable before contact.",
                    "TASK-001",
                    "screens",
                    ["SCR-001", "SCR-002"],
                ),
                ("Unknown permission blocks the effect.", "TASK-002", "no_ui", []),
            ]
        ],
    )


def screen_output(screen_id="SCR-001", title="Contact review") -> PrototypeScreen:
    controls = "".join(
        f'<button data-preview-state="{state}">{state}</button>'
        for state in sorted(STATES)
    )
    return PrototypeScreen(
        screen_id=screen_id,
        html=f"""<!doctype html><html><head><title>{title}</title>
<style>body{{font:16px system-ui}}button{{padding:10px}}</style>
</head><body><h1>{title}</h1>
<p>Prototype preview</p>
<label>Consent <input name="consent" required></label>{controls}
<button data-screen-target="SCR-002">Review</button></body></html>""",
    )


def application_output(title="Contact review") -> PrototypeApplication:
    controls = "".join(
        f'<button type="button" data-preview-state="{state}">{state}</button>'
        for state in sorted(STATES)
    )
    return PrototypeApplication(
        html=f"""<!doctype html><html><head><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:14px system-ui}}[hidden]{{display:none}}</style></head><body>
<main><section data-screen-id="SCR-001"><h1>{title}</h1>
<label>Draft<input name="draft"></label>
<button data-screen-target="SCR-002">Review</button></section>
<section data-screen-id="SCR-002" hidden><h1>Confirmation</h1>
<output id="draft-summary"></output>
<button data-screen-target="SCR-001">Edit</button></section>
<p id="preview-status">Normal</p></main>
<small>Unapproved prototype</small><div data-preview-tools hidden>{controls}</div>
<script>(()=>{{let current='SCR-001';
function navigate(id){{if(!['SCR-001','SCR-002'].includes(id))return;current=id;
document.querySelectorAll('[data-screen-id]').forEach(e=>e.hidden=e.dataset.screenId!==id);
document.getElementById('draft-summary').textContent=document.querySelector('input').value;}}
function setState(state){{document.getElementById('preview-status').textContent=state;}}
document.querySelectorAll('[data-screen-target]').forEach(b=>b.onclick=()=>navigate(b.dataset.screenTarget));
document.querySelectorAll('[data-preview-state]').forEach(b=>b.onclick=()=>setState(b.dataset.previewState));
window.prototypePreview={{navigate,setState,currentScreen:()=>current}};}})();</script>
</body></html>"""
    )


class PrototypeLifecycleCase(RequirementsLifecycleCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        try:
            await self.setup_prototype()
        except BaseException:
            await super().asyncTearDown()
            raise

    async def setup_prototype(self):
        self.app.include_router(prototype_router, prefix="/systems")
        self.system.current_stage = LifecycleStage.INTERACTIVE_PROTOTYPE
        self.conversation.stage_key = LifecycleStage.INTERACTIVE_PROTOTYPE
        from sqlalchemy import select

        existing = set(
            await self.session.scalars(
                select(AccessAssignment.role_key).where(
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.system_id == self.system.id,
                )
            )
        )
        roles = (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD)
        self.grant_roles(*(role for role in roles if role not in existing))
        await self.session.flush()
        self.input_artifacts = []
        for kind in ("requirement_baseline", *PROTOTYPE_INPUTS):
            self.input_artifacts.append(await self.add_input(kind))
        await self.session.commit()
        self.set_outputs()

    def set_outputs(self, title="Contact review"):
        self.provider = LifecycleProvider(
            [
                _agent_result(prototype_plan(title), "a"),
                _agent_result(application_output(title), "b"),
            ]
        )

    async def add_input(self, kind, *, pending=False):
        from sqlalchemy import select

        content = "# REQ-001\nOnly contact leads with confirmed consent."
        if kind == "test_case_baseline":
            content += "\nTC-001: Unknown consent blocks contact."
        if kind == "implementation_plan":
            from core.v1.services.planning.schemas import PlanningBundle, PlanningInput
            from model.database.v1 import ArtifactObject
            from tests.planning_results import task_plan

            inputs = []
            for prior in self.input_artifacts:
                obj = await self.session.scalar(
                    select(ArtifactObject).where(ArtifactObject.artifact_id == prior.id)
                )
                inputs.append(
                    PlanningInput(
                        artifact_id=prior.id,
                        object_id=obj.id,
                        kind=prior.kind,
                        checksum_sha256=obj.checksum_sha256,
                    )
                )
            content = PlanningBundle(
                prompt_version="fixture", inputs=inputs, plan=task_plan()
            ).model_dump_json()
            staged = await GeneratedArtifactService.stage_json(self.storage, content)
        else:
            staged = await GeneratedArtifactService.stage_markdown(
                self.storage, content
            )
        artifact = await GeneratedArtifactService.add_models(
            self.session,
            staged,
            GeneratedArtifactMetadata(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                kind=kind,
                filename=kind + ".md",
                classification=ArtifactClassification.INTERNAL,
                media_type="application/json"
                if kind == "implementation_plan"
                else "text/markdown",
            ),
        )
        await self.session.flush()
        for role in required_roles(kind):
            assignment = await self.session.scalar(
                select(AccessAssignment).where(
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.role_key == role,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
            )
            self.session.add(
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=self.system.id,
                    system_version_id=self.system.working_version_id,
                    gate_key=kind,
                    subject_type=kind,
                    subject_id=artifact.id,
                    evidence_artifact_id=artifact.id,
                    required_role_key=role,
                    requested_by_id=self.principal.user_id,
                    status="pending" if pending else "approved",
                    approver_id=None if pending else self.principal.user_id,
                    authority_assignment_id=None if pending else assignment.id,
                    requested_at=datetime.now(UTC),
                    decided_at=None if pending else datetime.now(UTC),
                    subject_hash=staged.stored_object.checksum_sha256,
                    input_fingerprint="test-fixture",
                )
            )
        await self.session.flush()
        return artifact

    async def start_prototype(self):
        response = await self._stream({"action": "start_prototype"})
        self.assertEqual(response.status_code, 200, response.text)
        result = self._event_data(response, "prototype_completed")
        return response, result["prototype_artifact_id"]
