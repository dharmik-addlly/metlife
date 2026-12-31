"""Keep the architecture application stack tied to Build provisioning."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.api.agents.delivery_stage_api import architecture as read_architecture
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.build.runtime_selection import initial_request, select_runtime
from core.v1.services.delivery_stages.architecture_display import (
    include_runtime_profile,
)
from core.v1.services.delivery_stages.architecture_profile import (
    acceptance_environment,
    architecture_environment,
    architecture_profile_id,
    planned_profile,
    profile_instructions,
    record_architecture_profile,
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.project_dependencies import project_dependencies
from core.v1.services.delivery_stages.schemas import (
    ArchitectureEdge,
    ArchitectureReview,
    ArchitectureStackItem,
)
from core.v1.services.delivery_stages.validation import validate_architecture
from tests.build_fixture import build_evidence
from tests.delivery_stage_results import architecture, azure_architecture
from utils.v1.errors import ConflictError


class ArchitectureProfileTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.react = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        ).AIAE_BUILD_PROFILES[0]
        self.python = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "python-browser.json",
        ).AIAE_BUILD_PROFILES[0]

    def test_deployment_defaults_apply_only_after_approved_overrides(self):
        policy = " ".join(workspace_architecture_policy().split())
        self.assertIn("Apply the override within its scope", policy)
        self.assertIn("Azure-specific checks only to applicable Azure services", policy)
        self.assertIn("Azure Kubernetes Service (AKS)", policy)
        self.assertIn("Azure Container Registry (ACR)", policy)
        self.assertIn("Propose only Azure for production hosting", policy)
        self.assertIn("explicitly requires a different deployment target", policy)
        self.assertIn(
            "A pilot, local test, offline simulation or Build profile", policy
        )
        author = load_agent_prompt(AgentPromptName.ARCHITECTURE).split(
            "## Workspace deployment and AI preferences"
        )[0]
        reviewer = load_agent_prompt(AgentPromptName.ARCHITECTURE_REVIEWER)
        for instructions in (author, reviewer):
            self.assertNotIn("workloads to AKS", instructions)
            self.assertNotIn("Azure Monitor", instructions)

    def test_simulated_runtime_keeps_controls_without_adding_live_services(self):
        policy = " ".join(workspace_architecture_policy().split())
        self.assertIn("local simulation only", policy)
        self.assertIn("Preserve the adapter, human checks and business audit", policy)
        self.assertIn("remove live endpoints and trace export from that scope", policy)
        self.assertIn("Keep a separately required production path distinct", policy)
        self.assertIn("application or agent → METIQ adapter → model endpoint", policy)
        self.assertIn("Propose LangChain as the embedded chat-model adapter", policy)
        self.assertIn("A deterministic workflow may need orchestration", policy)
        self.assertIn("only for the delivered application's runtime model use", policy)

    def test_architecture_uses_only_selected_runtime(self):
        base = load_agent_prompt(AgentPromptName.ARCHITECTURE)
        python = (
            base
            + profile_instructions(self.python)
            + architecture_environment(self.python)
        )
        for rule in ("FastAPI", "React", "LangGraph", "SQLite"):
            self.assertNotIn(rule, python)
        self.assertIn("Python standard library", python)
        self.assertIn("SQLite", architecture_environment(self.react))
        self.assertIn(
            "do not establish a hosting override", architecture_environment(self.react)
        )
        self.assertIn("propose LangGraph", profile_instructions(self.react))
        self.assertIn("checkpoint owner", profile_instructions(self.react))
        self.assertEqual(architecture_environment(None), "")
        self.assertNotIn("FastAPI", base + profile_instructions(None))

    def test_browser_inventory_is_scoped_to_provisioned_profile(self):

        self.assertIn("Chromium", profile_instructions(self.react))
        for profile in (self.react, self.python):
            guidance = profile_instructions(profile)
            self.assertIn("proposed unless project evidence", guidance)
            self.assertIn("recorded result", guidance)
        self.assertIn("Chromium", acceptance_environment([self.react]))
        custom = self.react.model_copy(update={"image": "custom:latest"})
        self.assertNotIn("Chromium", profile_instructions(custom))
        self.assertNotIn(
            "Chromium",
            profile_instructions(self.react.model_copy(update={"environment": {}})),
        )

    def test_acceptance_environment_uses_the_pinned_profiles_capabilities(self):
        profiles = [self.python, self.react]
        isolated = acceptance_environment(profiles, pinned_id=self.react.id)
        self.assertIn("SQLite", isolated)
        self.assertIn("provides no PostgreSQL service or driver", isolated)
        self.assertNotIn(
            "SQLite", acceptance_environment(profiles, pinned_id=self.python.id)
        )
        custom = self.react.model_copy(
            update={
                "image": "custom-build:latest",
                "description": "PostgreSQL available",
            }
        )
        self.assertNotIn("provides no PostgreSQL", acceptance_environment([custom]))
        self.assertIn(
            "no pinned or sole fixed profile", acceptance_environment(profiles)
        )
        self.assertIn(
            "no longer available",
            acceptance_environment([self.python], pinned_id=self.react.id),
        )

    def test_profile_does_not_override_the_reviewed_deployment(self):
        draft = architecture()
        draft.build_profile_id = "invented"
        draft.views[0].nodes[0].technology = "Node / Express"
        draft.technology_stack = [
            ArchitectureStackItem(
                layer="backend", name="Prisma", purpose="ORM", component_ids=["api"]
            ),
            ArchitectureStackItem(
                layer="azure",
                name="Azure Container Apps",
                purpose="Hosting",
                component_ids=["api"],
            ),
            ArchitectureStackItem(
                layer="azure",
                name="Application Insights",
                purpose="Monitors application request latency",
                component_ids=["api"],
            ),
        ]
        saved = record_architecture_profile(draft, planned_profile([self.react]))
        validate_architecture(saved, {"REQ-001"})
        self.assertEqual(
            architecture_profile_id(saved.model_dump_json()), "react-fastapi"
        )
        self.assertEqual(saved.views[0].nodes[0].label, "FastAPI backend")
        self.assertEqual(saved.views[0].nodes[0].technology, "Python and FastAPI")
        names = {row.name: row for row in saved.technology_stack}
        self.assertEqual(
            set(names),
            {
                "Python and FastAPI",
                "Azure Container Apps",
                "Application Insights",
            },
        )
        self.assertEqual(names["Application Insights"].component_ids, ["api"])
        self.assertEqual(draft.views[0].nodes[0].technology, "Node / Express")

    def test_profile_does_not_invent_a_cloud_and_preserves_generic_deployment(self):
        draft = architecture()
        saved = record_architecture_profile(draft, self.react)
        self.assertTrue(all(row.layer == "backend" for row in saved.technology_stack))
        deployment = ArchitectureStackItem(
            layer="deployment",
            name="Existing private platform",
            purpose="Hosts the API on the approved internal platform",
            component_ids=["api"],
        )
        draft.technology_stack = [deployment]
        saved = record_architecture_profile(draft, self.react)
        self.assertEqual(saved.technology_stack[-1], deployment)

    def test_configured_application_stack_excludes_hosting_services(self):
        review = ArchitectureReview.model_validate(azure_architecture().model_dump())
        review.technology_stack.append(
            ArchitectureStackItem(
                layer="deployment",
                name="Existing private platform",
                purpose="Existing host for the approved integration.",
                component_ids=["api"],
            )
        )
        original = list(review.technology_stack)
        display = include_runtime_profile(review, [self.react])
        self.assertEqual(display.technology_stack, original)
        self.assertEqual(
            [item.name for item in display.configured_application_stack],
            ["Python and FastAPI"],
        )

    def test_profile_keeps_clients_and_workers_distinct_from_the_application(self):
        draft = architecture()
        nodes = draft.views[0].nodes
        for label, technology in (
            ("Staff user browser", "Modern web browser"),
            ("Direct intake and test clients", "HTTPS JSON API"),
            ("Background worker", "Python worker sharing FastAPI domain code"),
            ("React frontend", "React UI"),
        ):
            nodes.append(
                nodes[0].model_copy(
                    update={
                        "node_id": label,
                        "label": label,
                        "technology": technology,
                    }
                )
            )
        saved = record_architecture_profile(draft, self.react)
        self.assertEqual(saved.views[0].nodes[2:5], nodes[2:5])
        stack = {item.name: item.component_ids for item in saved.technology_stack}
        self.assertEqual(stack["React"], ["React frontend"])
        self.assertEqual(stack["Python and FastAPI"], ["api"])

    def test_profile_preserves_azure_nodes_that_describe_their_workloads(self):
        draft = azure_architecture()
        aks = next(node for node in draft.views[0].nodes if node.node_id == "aks")
        aks.technology = "AKS hosting the React frontend and FastAPI backend"

        saved = record_architecture_profile(draft, self.react)

        self.assertEqual(
            next(node for node in saved.views[0].nodes if node.node_id == "aks"), aks
        )
        validate_architecture(saved, {"REQ-001"}, require_deployment=True)

    def test_proposed_ai_components_survive_without_inventing_build_packages(self):
        draft = azure_architecture()
        view = draft.views[1]
        view.title = "AI workflow"
        view.nodes[0].node_id = "draft"
        view.nodes[0].label = "Draft response"
        view.nodes[0].responsibility = "Prepare a response for human approval."
        view.nodes[0].technology = "LangGraph with proposed LangChain adapter"
        view.nodes[0].status = "proposed"
        view.nodes.append(
            view.nodes[0].model_copy(
                update={
                    "node_id": "gateway",
                    "label": "METIQ",
                    "technology": "AI gateway",
                    "responsibility": "Forward model requests.",
                }
            )
        )
        view.edges.append(
            ArchitectureEdge(
                source="draft",
                target="gateway",
                label="Submit draft request",
                protocol="HTTPS",
                status="proposed",
                evidence=["REQ-001"],
            )
        )
        draft.technology_stack.extend(
            ArchitectureStackItem(
                name=name,
                layer="backend",
                purpose="Draft a response for review.",
                component_ids=[view.nodes[0].node_id],
            )
            for name in ("LangGraph", "LangChain")
        )
        saved = record_architecture_profile(draft, self.react)
        self.assertEqual(saved.views[1], view)
        validate_architecture(saved, {"REQ-001"}, require_deployment=True)
        self.assertEqual(
            [row for row in saved.technology_stack if row.layer == "azure"],
            [row for row in draft.technology_stack if row.layer == "azure"],
        )
        names = {row.name for row in saved.technology_stack}
        self.assertIn("LangGraph", names)
        self.assertNotIn("LangChain", names)
        self.assertNotIn("METIQ", names)

    def test_workflow_libraries_require_selection_and_verified_provisioning(self):
        draft = architecture()
        selected = ArchitectureStackItem(
            layer="backend",
            name="LangGraph",
            purpose="Resume a pending business review.",
            component_ids=["api"],
        )
        draft.technology_stack = [selected]

        def names(profile):
            return {
                row.name.lower()
                for row in record_architecture_profile(draft, profile).technology_stack
            }

        self.assertIn("langgraph", names(self.react))
        self.assertNotIn(
            "langgraph", names(self.react.model_copy(update={"image": "other:tag"}))
        )
        custom = self.react.model_copy(
            update={
                "image": "other:tag",
                "backend_feature_versions": {"langgraph": "1.2.15"},
            }
        )
        self.assertIn("langgraph", names(custom))
        draft.technology_stack = []
        self.assertNotIn("langgraph", names(self.react))

    def test_ambiguous_and_historical_profiles_do_not_invent_a_build_stack(self):
        self.assertIsNone(planned_profile([self.python, self.react]))
        self.assertIsNone(
            planned_profile(
                [self.react.model_copy(update={"allow_project_commands": True})]
            )
        )
        self.assertIsNone(architecture_profile_id("{}"))
        self.assertIsNone(architecture_profile_id("[1]"))
        self.assertIsNone(architecture_profile_id("legacy content"))

    def test_runtime_model_requires_a_matching_approved_source(self):
        draft = architecture()
        ai = draft.views[1]
        ai.runtime_model = "example-model-2"
        self.assertIsNone(
            record_architecture_profile(draft, None).views[1].runtime_model
        )
        unconfirmed = record_architecture_profile(
            draft,
            None,
            approved_model_sources=["METIQ lists example-model-2-preview only."],
        )
        self.assertIsNone(unconfirmed.views[1].runtime_model)
        confirmed = record_architecture_profile(
            draft, None, approved_model_sources=["Use example-model-2 for summaries."]
        )
        self.assertEqual(confirmed.views[1].runtime_model, "example-model-2")

    def test_dependency_inventory_is_complete_for_the_profile(self):
        rows = project_dependencies(self.react)
        deps = {row.name: row for row in rows}
        self.assertEqual(len(rows), len(deps))
        inputs = RUNTIME_PROFILES_DIR.parents[4] / "dockerfiles/fullstack"
        frontend = json.loads((inputs / "package.json").read_text())
        backend = dict(
            line.split("==", 1)
            for manifest in ("requirements.txt", "requirements-features.txt")
            for line in (inputs / manifest).read_text().splitlines()
            if "==" in line
        )
        self.assertEqual(
            {row.name: row.version for row in rows},
            frontend["dependencies"] | frontend["devDependencies"] | backend,
        )
        self.assertEqual(deps["react"].group, "frontend")
        self.assertEqual(deps["fastapi"].group, "backend")
        self.assertEqual(deps["pwdlib[argon2]"].group, "feature")
        self.assertEqual(deps["langgraph-checkpoint-sqlite"].group, "feature")
        self.assertEqual(deps["vitest"].group, "frontend_tool")
        self.assertEqual(deps["playwright"].group, "backend_tool")
        self.assertEqual(deps["react"].version, "19.3.1")
        self.assertEqual(
            {row.name for row in project_dependencies(self.python)},
            {"pytest", "playwright", "ruff"},
        )

    async def test_current_profile_is_displayed_without_rewriting_old_artifacts(self):
        bundle = architecture()
        artifact_id = uuid4()
        api = "core.v1.api.agents.delivery_stage_api"
        with (
            patch(f"{api}.ArchitectureReader.bundle", return_value=bundle),
            patch(
                f"{api}.ArchitectureReader.versions",
                return_value=[{"artifact_id": str(artifact_id)}],
            ),
            patch(
                f"{api}.BuildConfig",
                return_value=BuildConfig(
                    _env_file=None, AIAE_BUILD_PROFILES=[self.react]
                ),
            ),
        ):
            latest = await read_architecture(
                uuid4(), artifact_id, None, None, None, include_configured_stack=True
            )
            older = await read_architecture(
                uuid4(), uuid4(), None, None, None, include_configured_stack=True
            )
        self.assertEqual(latest.configured_build_profile_id, self.react.id)
        self.assertTrue(latest.project_dependencies)
        self.assertIn(
            "Python and FastAPI",
            [row.name for row in latest.configured_application_stack],
        )
        self.assertIsNone(latest.build_profile_id)
        self.assertIsNone(older.configured_build_profile_id)
        self.assertFalse(older.project_dependencies)
        self.assertEqual(bundle.technology_stack, [])

    async def test_build_keeps_the_plan_even_with_another_provisioned_runtime(self):
        provider = AsyncMock()
        request = initial_request(build_evidence())
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(
                _env_file=None,
                AIAE_BUILD_ROOT=Path(tmp),
                AIAE_BUILD_PROFILES=[self.python, self.react],
            )
            result = await select_runtime(
                provider,
                request,
                settings,
                None,
                planned_profile_id=self.react.id,
            )
            self.assertEqual(result.id, self.react.id)
            with self.assertRaisesRegex(ConflictError, "recorded in Architecture"):
                await select_runtime(
                    provider, request, settings, None, planned_profile_id="missing"
                )
            provider.generate.assert_not_awaited()
