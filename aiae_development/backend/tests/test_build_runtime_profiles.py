"""Check stack-neutral selection, manifests, native coverage and report integrity."""

import base64
import json
import unittest

from pydantic import ValidationError

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.build.native_contract import native_evidence
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    select_runtime,
)
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.validation import (
    reuse_approved_preview,
    source_contract,
    validate_project,
    validate_suite,
)
from model.api.v1.build_runtime import BuildRuntimeSelection, RuntimeCommand
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import (
    environment_plan,
    native_profile,
    native_project,
    native_verification,
)
from utils.v1.errors import ConflictError


class RuntimeContractTests(unittest.TestCase):
    def test_verification_cannot_supply_the_subject_application(self):
        suite, profile = native_verification("python"), native_profile("python")
        profile.verification_file_globs = ["test_*.py", "conftest.py"]
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        for path in ("app.py", "README.md", "part-007/app.py"):
            with self.subTest(path=path):
                contaminated = suite.model_copy(
                    update={
                        "files": [*suite.files, ProjectFile(path=path, content="x=1")]
                    }
                )
                with self.assertRaisesRegex(ValueError, "not application source"):
                    validate_suite(
                        contaminated, {"TC-001", "TC-002"}, {"REQ-001"}, profile
                    )
        profile.verification_file_globs.append("**/test_*.py")
        suite.files[0].path = "backend/tests/test_acceptance.py"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        suite.files.append(ProjectFile(path="backend/core/app.py", content="x=1"))
        with self.assertRaisesRegex(ValueError, "not application source"):
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)

    def test_native_verification_paths_match_the_actual_command_target(self):
        suite, profile = native_verification("node"), native_profile("node")
        suite.files[0].path = "tests/test_acceptance.cjs"
        with self.assertRaisesRegex(ValueError, "acceptance command target"):
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        suite.cases[0].test_name = "not_in_the_actual_source"
        with self.assertRaises(ValueError) as rejected:
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        self.assertIn("Missing exact executable names", str(rejected.exception))
        self.assertIn("acceptance command target", str(rejected.exception))
        suite.cases[0].test_name = "test_sum"
        profile.commands[-1].argv[-1] = "${VERIFICATION}/tests/*.cjs"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        profile.commands[-1].argv[-1] = "${VERIFICATION}/tests"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)

    def test_non_ui_project_does_not_receive_an_unrelated_html_prototype(self):
        candidate = native_project("node")
        candidate.files.append(ProjectFile(path="prototype.html", content="unneeded"))
        result = reuse_approved_preview(candidate, build_evidence(ui=False))
        self.assertNotIn("prototype.html", {file.path for file in result.files})

    def test_native_sources_and_standards_are_not_forced_into_python(self):
        for path in (
            "src/main.go",
            "src/App.tsx",
            "pom.xml",
            "build.gradle",
            "App.csproj",
            "Cargo.lock",
            "Dockerfile",
            ".env.example",
            ".mvn/wrapper/maven-wrapper.properties",
            ".cargo/config.toml",
        ):
            ProjectFile(path=path, content="example")
        profile = native_profile("node")
        with self.assertRaises(ValidationError):
            native_project("node").model_validate(
                native_project("node").model_dump(exclude={"runtime_id"})
            )
        plan, _ = source_contract(build_evidence())
        validate_project(native_project("node"), plan, profile)
        validate_suite(
            native_verification("node"), {"TC-001", "TC-002"}, {"REQ-001"}, profile
        )
        with self.assertRaises(ValueError):
            validate_project(native_project("node"), plan)
        with self.assertRaises(ValidationError):
            RuntimeCommand(
                stage="build", argv=["npm", "run", "build"], cwd="../outside"
            )

    def test_real_reports_require_each_frozen_case_and_reject_skips_and_empty_suites(
        self,
    ):
        suite, profile = native_verification("node"), native_profile("node")

        def log(acceptance):
            return "\n".join(
                "AIAE_NATIVE_REPORT="
                + json.dumps(
                    dict(
                        kind=kind,
                        path=path,
                        content=base64.b64encode(xml.encode()).decode(),
                    )
                )
                for kind, path, xml in (
                    (
                        "developer",
                        "developer.xml",
                        '<testsuite><testcase name="developer"/></testsuite>',
                    ),
                    ("acceptance", "acceptance.xml", acceptance),
                )
            )

        valid = (
            '<testsuite><testcase name="test_sum"/>'
            '<testcase name="test_precision"/></testsuite>'
        )
        summary, reports = native_evidence(log(valid), suite, profile)
        self.assertEqual(summary["tests_run"], 3)
        self.assertEqual(len(reports), 2)
        skipped = valid.replace(
            'name="test_sum"/>', 'name="test_sum"><skipped/></testcase>'
        )
        self.assertEqual(native_evidence(log(skipped), suite, profile)[0]["skipped"], 1)
        for invalid in (
            "<testsuite/>",
            '<testsuite><testcase name="other"/></testsuite>',
            "<notxml>",
            '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><testsuite>&x;</testsuite>',
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                native_evidence(log(invalid), suite, profile)
        with self.assertRaises(ValueError):
            native_evidence("", suite, profile)


class RuntimeSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_catalogue_stops_before_model_generation(self):
        provider = LifecycleProvider([])
        with self.assertRaisesRegex(ConflictError, "No Build runtime profiles"):
            await select_runtime(
                provider,
                initial_request(build_evidence()),
                BuildConfig(
                    _env_file=None,
                ),
                None,
            )
        self.assertEqual(provider.requests, [])

    async def test_fixed_adapter_is_offered_only_after_explicit_configuration(self):
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id="python-stdlib",
                        rationale="Explicitly configured fixture environment",
                        blockers=[],
                    ),
                    "runtime",
                )
            ]
        )
        selected = await select_runtime(
            provider,
            initial_request(build_evidence()),
            BuildConfig(_env_file=None, AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=True),
            None,
        )
        self.assertIsNone(selected)
        self.assertIn("python-stdlib", provider.requests[0].messages[0].text)

    async def test_shared_prompts_and_node_contract_do_not_load_fixed_python_rules(
        self,
    ):
        for role in (
            AgentPromptName.BUILD,
            AgentPromptName.BUILD_REPAIR,
            AgentPromptName.BUILD_VERIFICATION,
            AgentPromptName.BUILD_REVIEW,
            AgentPromptName.BUILD_VERIFICATION_REVIEW,
        ):
            prompt = load_agent_prompt(role)
            for fixed_rule in ("python-stdlib", "app.py", "wsgiref", "unittest.mock"):
                self.assertNotIn(fixed_rule, prompt)
        node_contract = runtime_instruction(native_profile("node"))
        self.assertIn("node-npm", node_contract)
        self.assertNotIn("standard-library WSGI", node_contract)
        self.assertNotIn("python-stdlib", node_contract)

    async def test_select_stack_and_block_missing_tools(
        self,
    ):
        evidence = build_evidence()
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id="node-npm",
                        rationale="Approved Node stack",
                        environment_plan=environment_plan(native_profile("node")),
                        blockers=[],
                    ),
                    "runtime",
                )
            ]
        )
        profile = await select_runtime(
            provider,
            initial_request(evidence),
            BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[native_profile("node")]),
            None,
        )
        self.assertEqual(profile.id, "node-npm")
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=None,
                        rationale="Requires an unavailable Java toolchain",
                        blockers=["Provision the approved JDK and Maven image"],
                    ),
                    "blocked",
                )
            ]
        )
        with self.assertRaisesRegex(ConflictError, "JDK"):
            await select_runtime(
                provider,
                initial_request(evidence),
                BuildConfig(
                    _env_file=None, AIAE_BUILD_PROFILES=[native_profile("node")]
                ),
                None,
            )
