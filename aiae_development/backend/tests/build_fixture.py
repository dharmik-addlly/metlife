"""Synthetic reviewed-input fixtures; these do not create real user approvals."""

import hashlib
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.planning.schemas import PlanningBundle, PlanningInput, TaskPlan
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBundle,
    PrototypePlan,
)
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from utils.v1.enum import ArtifactClassification


def build_evidence(
    requirements=None, cases=None, html=None, identities=None, *, ui=True
):
    """Create exact source manifests for isolated engine and live model evaluations."""
    requirements = requirements or {"REQ-001": "Serve a working application."}
    cases = cases or {"TC-001": "REQ-001: GET / succeeds with status 200."}
    rows = []

    def add(kind, content):
        saved = next((item for item in identities or [] if item.kind == kind), None)
        identity = saved.artifact_id if saved else uuid4()
        row = PriorEvidence(
            artifact_id=identity,
            object_id=saved.object_id if saved else uuid4(),
            checksum_sha256=hashlib.sha256(content.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                artifact_id=identity,
                display_name=kind,
                category=kind,
                media_type="text/plain",
                content=content,
            ),
        )
        if saved and row.checksum_sha256 != saved.checksum_sha256:
            raise ValueError("Restored fixture differs from saved input: " + kind)
        rows.append(row)
        return row

    def inputs():
        return [
            dict(
                artifact_id=r.artifact_id,
                object_id=r.object_id,
                kind=r.source.category,
                checksum_sha256=r.checksum_sha256,
            )
            for r in rows
        ]

    add(
        "requirement_baseline",
        "\n".join(f"# {k}\n{v}" for k, v in requirements.items()),
    )
    add(
        "context_package",
        "Synthetic evaluation project. Implement only the approved requirements.",
    )
    for kind in (
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
    ):
        add(
            kind,
            (
                "Use the data fields and relationships explicitly "
                "defined in the requirements."
            ),
        )
    add(
        "architecture_design",
        "Use the approved application technologies; AI is not required.",
    )
    add("test_case_baseline", "\n".join(f"{k}: {v}" for k, v in cases.items()))
    tasks = [
        dict(
            task_id=f"TASK-{i:03d}",
            title=text[:200],
            requirement_ids=[key],
            description=text,
            acceptance_criteria=[text],
            depends_on=[],
            test_ids=list(cases),
            data_references=[],
            ui_impact="screens" if ui else "no_ui",
            ui_intent="Implement the approved interface" if ui else "No UI required",
            open_decisions=[],
            readiness="ready",
            source_criteria=[],
        )
        for i, (key, text) in enumerate(requirements.items(), 1)
    ]
    plan = PlanningBundle(
        prompt_version="evaluation-fixture",
        inputs=inputs(),
        plan=TaskPlan(
            title="Evaluation application",
            summary="Approved test scope",
            tasks=tasks,
            coverage=[
                dict(requirement_id=k, task_ids=[tasks[i]["task_id"]], rationale=v)
                for i, (k, v) in enumerate(requirements.items())
            ],
            open_decisions=[],
        ),
    )
    prototype = PrototypeBundle(
        prompt_version="evaluation-fixture",
        inputs=inputs(),
        plan=PrototypePlan(
            title="Evaluation application",
            summary="Minimal working interface",
            design_guidance=(
                "White background, clear labels, generous spacing; "
                "required controls only."
            ),
            screens=[
                dict(
                    screen_id="SCR-001",
                    title="Workspace",
                    route="/",
                    purpose="Complete the task",
                    roles=["user"],
                    requirement_ids=list(requirements),
                    task_ids=[t["task_id"] for t in tasks],
                    fields=[],
                    interactions=[],
                    states=["normal", "empty", "invalid", "success"],
                    open_decisions=[],
                )
            ]
            if ui
            else [],
            journeys=[
                dict(
                    actor="user",
                    goal="Complete the approved task",
                    entry_condition="A user opens the task workspace.",
                    screen_ids=["SCR-001"],
                    success_signal="The workspace shows the completed result.",
                )
            ]
            if ui
            else [],
            coverage=[
                dict(
                    requirement_id=k,
                    disposition="screens" if ui else "no_ui",
                    screen_ids=["SCR-001"] if ui else [],
                    rationale=v,
                )
                for k, v in requirements.items()
            ],
            open_decisions=[],
        ),
        application=PrototypeApplication(
            html=html
            or (
                "<!doctype html><html><head><title>Workspace</title></he"
                "ad><body><main><h1>Workspace</h1><p>Complete the "
                "agreed task.</p></main></body></html>"
            )
        ),
    )
    add("html_prototype", prototype.model_dump_json())
    add("synthetic_dataset", "Use the approved evaluation inputs for each case.")
    plan = plan.model_copy(
        update={"inputs": [PlanningInput(**item) for item in inputs()]}
    )
    add("implementation_plan", plan.model_dump_json())
    first = rows[0]
    return ApprovedEvidence(
        system_version_id=uuid4(),
        artifact_id=first.artifact_id,
        object_id=first.object_id,
        checksum_sha256=first.checksum_sha256,
        classification=ArtifactClassification.INTERNAL,
        fingerprint="evaluation-fixture",
        source=first.source,
        review_messages=(),
        prior=None,
        additional=tuple(rows[1:]),
    )
