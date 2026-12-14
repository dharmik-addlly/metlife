"""Ensure AI-designed project environments remain flexible, bounded and reproducible."""

import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zipfile import ZipFile

from pydantic import ValidationError

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.build import BuildReader
from core.v1.services.build.environment_plan import apply_environment_plan
from core.v1.services.build.runtime_seeds import project_runtime_seeds
from core.v1.services.build.runtime_selection import (
    initial_request,
    same_runtime,
    select_runtime,
)
from core.v1.services.build.schemas import BuildBundle, BuildCheck, ProjectFile
from model.api.v1.build_runtime import BuildRuntimeSelection, ProjectEnvironmentPlan
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import (
    environment_plan,
    native_profile,
    native_project,
    native_verification,
)


class ProjectEnvironmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_architecture_pinned_fixed_runtime_needs_no_model_selection(self):
        profile = native_profile("python").model_copy(
            update={"allow_project_commands": False}
        )
        settings = BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[profile])
        provider = SimpleNamespace(generate=AsyncMock())
        result = await select_runtime(
            provider,
            initial_request(build_evidence()),
            settings,
            None,
            planned_profile_id=profile.id,
        )

        self.assertEqual(result, profile)
        provider.generate.assert_not_awaited()

    def test_managed_manifest_keeps_only_approved_optional_dependencies(self):
        profile = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        ).AIAE_BUILD_PROFILES[0]
        manifest = ProjectFile(
            path="backend/requirements.txt",
            content=(
                "fastapi==1.0\nlanggraph==1.0\nlanggraph-checkpoint-sqlite==1.0\n"
                "openpyxl==1.0\ngoogle-genai==1.0\npytest==1.0\n"
            ),
        )
        lock = ProjectFile(path="frontend/package-lock.json", content="{}")
        seeds = [lock, manifest]

        def architecture(*items):
            return json.dumps({"technology_stack": items})

        ordinary = project_runtime_seeds(
            profile, seeds, architecture({"layer": "backend", "name": "FastAPI"})
        )
        self.assertEqual(
            ordinary,
            [
                lock,
                manifest.model_copy(update={"content": "fastapi==1.0\npytest==1.0\n"}),
            ],
        )
        graph = project_runtime_seeds(
            profile,
            seeds,
            architecture(
                {"layer": "backend", "name": "LangGraph"},
                {"layer": "backend", "name": "langgraph-checkpoint-sqlite"},
                {"layer": "deployment", "name": "openpyxl"},
            ),
        )
        self.assertEqual(
            graph[1].content,
            "fastapi==1.0\nlanggraph==1.0\nlanggraph-checkpoint-sqlite==1.0\npytest==1.0\n",
        )
        self.assertIn("openpyxl==1.0", manifest.content)
        self.assertEqual(
            project_runtime_seeds(
                profile.model_copy(update={"image": "custom:build"}), seeds, "{}"
            ),
            seeds,
        )

    async def test_runtime_selection_reuses_exact_inputs_and_rechecks_profile_updates(
        self,
    ):
        profile = native_profile("node")
        request = initial_request(build_evidence())
        selection = BuildRuntimeSelection(
            profile_id=profile.id,
            rationale="Compatible Node toolchain",
            blockers=[],
            environment_plan=environment_plan(profile),
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(selection, "runtime"))
        )
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(
                _env_file=None, AIAE_BUILD_ROOT=Path(tmp), AIAE_BUILD_PROFILES=[profile]
            )
            first = await select_runtime(provider, request, settings, None)
            resumed = await select_runtime(provider, request, settings, None)
            self.assertEqual(first, resumed)
            provider.generate.assert_awaited_once()

            # The approved provisioning catalogue is part of the cache identity.
            settings.AIAE_BUILD_PROFILES = [
                profile.model_copy(update={"image": "new-fixture:latest"})
            ]
            changed = await select_runtime(provider, request, settings, None)
            self.assertNotEqual(changed.image, first.image)
            self.assertEqual(provider.generate.await_count, 2)

    async def test_relative_native_report_destinations_are_rejected_before_execution(
        self,
    ):
        plan = environment_plan(native_profile("node"))
        for argument in ("developer.xml", "--test-reporter-destination=developer.xml"):
            value = plan.model_dump()
            command = next(c for c in value["commands"] if c["stage"] == "test")
            command["argv"] = ["node", "--test", argument]
            with (
                self.subTest(argument=argument),
                self.assertRaisesRegex(ValueError, "Bare report filenames"),
            ):
                ProjectEnvironmentPlan.model_validate(value)

    async def test_ai_can_adapt_layout_and_commands_without_changing_infrastructure(
        self,
    ):
        base = native_profile("node")
        plan = environment_plan(base)
        plan.required_files = ["client/package.json", "client/package-lock.json"]
        plan.developer_test_globs = ["client/tests/*.test.cjs"]
        for command in plan.commands:
            command.cwd = "client"
        resolved = apply_environment_plan(base, plan)
        self.assertEqual(resolved.commands[0].cwd, "client")
        self.assertEqual(resolved.image, base.image)
        self.assertEqual(resolved.dependency_network, base.dependency_network)
        self.assertIsNotNone(resolved.provisioning_sha256)
        with self.assertRaises(ValidationError):
            ProjectEnvironmentPlan.model_validate(
                plan.model_dump() | {"image": "invented:latest"}
            )
        forbidden = plan.model_copy(deep=True)
        forbidden.commands[0].argv = ["unprovisioned-tool"]
        with self.assertRaises(ValueError):
            apply_environment_plan(base, forbidden)

        check = BuildCheck(
            runtime_id=base.id,
            attempt=0,
            project_sha256="a" * 64,
            verification_sha256="b" * 64,
            image_id="sha256:fixture",
            exit_code=0,
            timed_out=False,
            tests_run=3,
            failures=0,
            errors=0,
            skipped=0,
            log="fixture",
            latency_ms=1,
        )
        previous = BuildBundle(
            prompt_version="fixture",
            inputs=[],
            status="checks_passed",
            project=native_project("node"),
            verification=native_verification("node"),
            checks=[check],
            model_calls=0,
            latency_ms=1,
            workspace_key="fixture",
            runtime=resolved,
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=AssertionError("Must reuse the frozen environment")
            )
        )
        selected = await select_runtime(
            provider,
            initial_request(build_evidence()),
            BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[base]),
            previous,
        )
        self.assertEqual(selected.commands[0].cwd, "client")
        provider.generate.assert_not_awaited()

        patched_image_profile = base.model_copy(update={"image": "fixture:patched"})
        selected = await select_runtime(
            provider,
            initial_request(build_evidence()),
            BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[patched_image_profile]),
            previous,
        )
        self.assertEqual(selected.image, patched_image_profile.image)
        self.assertEqual(selected.commands, resolved.commands)
        self.assertTrue(same_runtime(previous, selected))
        provider.generate.assert_not_awaited()

        previous.project.files.append(
            ProjectFile(path="run.sh", content="#!/bin/sh\n", executable=True)
        )
        with ZipFile(BytesIO(BuildReader.source_zip(previous))) as archive:
            self.assertEqual(
                (archive.getinfo("project/run.sh").external_attr >> 16) & 0o777, 0o755
            )
            self.assertNotIn("runtime-profile.json", archive.namelist())
        with ZipFile(BytesIO(BuildReader.qa_zip(previous))) as archive:
            evidence = json.loads(archive.read("build-evidence.json"))
            self.assertEqual(evidence["runtime"]["id"], resolved.id)

    async def test_operator_profiles_load_from_a_mounted_json_file(self):
        profile = native_profile("python")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            path.write_text(json.dumps([profile.model_dump(mode="json")]))
            settings = BuildConfig(_env_file=None, AIAE_BUILD_PROFILES_FILE=path)
        self.assertEqual(settings.AIAE_BUILD_PROFILES[0].id, profile.id)

    def test_previous_bundled_profile_path_still_loads_the_relocated_profile(self):
        backend = Path(__file__).resolve().parents[1]
        for prior_directory in ("docs/runtime-profiles", "config/runtime_profiles"):
            with self.subTest(prior_directory=prior_directory):
                previous_path = backend / prior_directory / "react-fastapi.json"
                settings = BuildConfig(
                    _env_file=None, AIAE_BUILD_PROFILES_FILE=previous_path
                )
                self.assertEqual(
                    settings.AIAE_BUILD_PROFILES_FILE,
                    RUNTIME_PROFILES_DIR / "react-fastapi.json",
                )
                self.assertEqual(
                    [profile.id for profile in settings.AIAE_BUILD_PROFILES],
                    ["react-fastapi"],
                )
