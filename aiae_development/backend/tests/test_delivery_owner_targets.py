"""Verify narrow owner edits before the complete stage runs its usual checks."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.delivery_stages.fixture_repair import (
    InvalidFixtureRevisionError,
    SyntheticDatasetRevision,
    apply_fixture_revision,
    fixture_revision_request,
    selected_fixture,
    validate_owner_fixture,
)
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.services.planning.revisions import (
    apply_task_revision,
    task_revision_request,
)
from core.v1.services.planning.schemas import TaskPlan, TaskPlanRevision
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.revision_scope import validate_appearance
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.delivery_stage_results import dataset
from tests.planning_results import task_plan
from tests.prototype_fixture import application_output, prototype_plan
from tests.test_prototype_drafting import html_patch
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class OwnerTargetTests(unittest.IsolatedAsyncioTestCase):
    def test_fixture_projects_one_address_and_rejects_misdirected_edits(self):
        before = dataset()
        target = "ENT-002/1/name"
        request = AIRequest(
            "Edit",
            (),
            (),
            SyntheticDataset,
            "model",
            "1",
            "low",
            owner_patch_target=target,
        )
        writer = fixture_revision_request(request, before, ["Change product name."])
        prompt = writer.messages[-1].text
        self.assertIn("Product 1", prompt)
        self.assertNotIn("Product 2", prompt)
        edit = SyntheticDatasetRevision(
            cell_edits=[dict(entity_id="ENT-002", row=1, column="name", value="A")]
        )
        after = apply_fixture_revision(before, edit, request=writer)
        validate_owner_fixture(before, after, target)
        self.assertEqual(after.tables[1].rows[0][2], "A")
        for wrong in (
            edit.model_copy(update={"title": "New title"}),
            SyntheticDatasetRevision(
                cell_edits=[dict(entity_id="ENT-002", row=1, column="id", value=9)]
            ),
            SyntheticDatasetRevision(tables=before.tables),
        ):
            with self.assertRaises(InvalidFixtureRevisionError):
                apply_fixture_revision(before, wrong, request=writer)
        after.tables[1].rows[1][2] = "Unrelated change"
        with self.assertRaises(InvalidFixtureRevisionError):
            validate_owner_fixture(before, after, target)
        self.assertIsNone(selected_fixture(before, "ENT-002/0"))
        self.assertIsNone(selected_fixture(before, "ENT-002/1/missing"))
        row_request = fixture_revision_request(
            replace(request, owner_patch_target="ENT-002/1"), before, ["Update row."]
        )
        row_edit = SyntheticDatasetRevision(
            row_edits=[dict(entity_id="ENT-002", row=1, values=[1, 2, "Updated"])]
        )
        validate_owner_fixture(
            before,
            apply_fixture_revision(before, row_edit, request=row_request),
            "ENT-002/1",
        )

    def test_task_writer_receives_one_full_task_and_checked_dependencies(self):
        before = task_plan()
        writer = task_revision_request(
            AIRequest(
                "Edit",
                (),
                (),
                TaskPlan,
                "model",
                "1",
                "low",
                owner_patch_target="TASK-001",
            ),
            before,
            ["Clarify behavior."],
        )
        snapshot = json.loads(writer.messages[-2].text)
        self.assertEqual(snapshot["selected_task"]["task_id"], "TASK-001")
        self.assertEqual(snapshot["dependencies"][0]["task_id"], "TASK-002")
        self.assertNotIn("description", snapshot["dependencies"][0])
        selected = before.tasks[0].model_copy(update={"description": "Clarified."})
        edit = TaskPlanRevision(tasks=[selected], remove_task_ids=[])
        after = apply_task_revision(before, edit, target="TASK-001")
        self.assertEqual(after.tasks[1], before.tasks[1])
        with self.assertRaises(ProviderUnavailableError):
            apply_task_revision(before, edit, target="TASK-002")

    def test_visual_check_rejects_behavior_and_edits_outside_the_selected_screen(self):
        html = application_output().html
        painted = html.replace(
            "<h1>Contact review",
            '<h1 style="color: navy; padding: 10px">Contact review',
        )
        validate_appearance(html, painted, "SCR-001")
        themed = painted.replace(
            "color: navy", "--tone-warning-ink:#541; --tone-warning-bg:#fff8d0"
        )
        validate_appearance(html, themed, "SCR-001")
        for wrong in (
            themed.replace("#541", "url(https://example.invalid)"),
            themed.replace("--tone-warning-ink", "--hidden-control"),
            painted.replace("10px", "10px;display:none"),
            painted.replace("<h1>Confirmation", '<h1 style="color: red">Confirmation'),
            painted.replace("Contact review</h1>", "Redacted</h1>"),
            painted.replace("navigate(id)", "navigate()"),
            painted.replace("Review</button>", "Reject</button>"),
        ):
            with self.assertRaises(ProviderUnavailableError):
                validate_appearance(html, wrong, "SCR-001")

    async def test_appearance_mode_reuses_exact_review_and_runs_browser_again(self):
        key = uuid4()
        evidence = ApprovedEvidence(
            uuid4(),
            key,
            key,
            "hash",
            ArtifactClassification.INTERNAL,
            "original",
            AISource(
                key,
                "req.md",
                "requirement_baseline",
                "text/markdown",
                "# REQ-001\nReview permission before contacting a lead.",
            ),
            (),
            None,
        )
        app = application_output()
        provider = LifecycleProvider(
            [_agent_result(prototype_plan(), "plan"), _agent_result(app, "app")]
        )
        storage = MemoryArtifactStorage()
        first = await draft_prototype(provider, evidence, storage=storage)
        prior_key = uuid4()
        prior = PriorEvidence(
            prior_key,
            prior_key,
            first.response_hash,
            evidence.classification,
            AISource(
                prior_key,
                "prior.json",
                "prior_html_prototype",
                "application/json",
                first.output.model_dump_json(),
            ),
        )
        comment = AIMessage(
            "user",
            "Make the heading navy.",
            revision_target="SCR-001",
            revision_mode="appearance_only",
        )
        revised = replace(
            evidence, prior=prior, review_messages=(comment,), fingerprint="revision"
        )
        provider.results.append(
            html_patch(
                app, "<h1>Contact review", '<h1 style="color:navy">Contact review'
            )
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                return_value=(),
            ) as browser,
            patch.object(provider, "generate", wraps=provider.generate) as calls,
        ):
            result = await draft_prototype(provider, revised, storage=storage)
        self.assertEqual(result.output.plan, first.output.plan)
        self.assertIn('style="color:navy"', result.output.application.html)
        browser.assert_awaited_once()
        self.assertEqual(
            sum(
                c.args[0].response_schema is ArtifactQualityReview
                for c in calls.await_args_list
            ),
            1,
        )
