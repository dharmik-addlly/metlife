"""Verify new runtime selection and optional real offline TypeScript compilation."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from config.v1.build_config import (
    FULLSTACK_BUILD_IMAGE,
    RUNTIME_PROFILES_DIR,
    BuildConfig,
)
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.native_contract import executed_acceptance_names
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_selection import initial_request, select_runtime
from core.v1.services.build.schemas import (
    BuildDiagnosis,
    BuildProject,
    VerificationSuite,
)
from model.api.v1.build_runtime import BuildRuntimeSelection
from model.api.v1.code_change import BuildOutcomeCheck, CodeReviewAssessment
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import project_repair
from tests.native_build_fixture import environment_plan
from tests.web_runtime_fixture import (
    smoke_profile,
    smoke_project,
    smoke_suite,
)


class WebRuntimeSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_react_fastapi_uses_an_explicit_provisioned_profile(self):
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        )
        profile = settings.AIAE_BUILD_PROFILES[0]
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=profile.id,
                        rationale="Use the provisioned React and FastAPI contract.",
                        blockers=[],
                    ),
                    "runtime",
                )
            ]
        )
        selected = await select_runtime(
            provider, initial_request(build_evidence()), settings, None
        )
        self.assertEqual(selected.id, "react-fastapi")
        self.assertEqual(selected.image, FULLSTACK_BUILD_IMAGE)
        self.assertTrue(
            any(command.stage == "typecheck" for command in selected.commands)
        )
        self.assertEqual(selected.dependency_network, "none")


@unittest.skipUnless(
    os.environ.get("AIAE_BROWSER_TEST_IMAGE")
    or (
        os.environ.get("AIAE_WEB_SMOKE_IMAGE")
        and os.environ.get("AIAE_WEB_SMOKE_FIXTURE")
    ),
    "Enable container tests and provision the Python browser image",
)
class IsolatedHttpContainerTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_acceptance_has_a_separate_filesystem_and_runs_real_assertions(
        self,
    ):
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "python-browser.json",
            AIAE_BUILD_TIMEOUT_SECONDS=90,
            AIAE_BUILD_AUTO_BUILD_IMAGES=False,
        )
        profile = settings.AIAE_BUILD_PROFILES[0]
        profile.image = os.environ.get("AIAE_BROWSER_TEST_IMAGE", profile.image)
        profile.environment["JWT_SECRET"] = "provision-jwt-fixture"
        profile.environment.update(
            RESET_TOKEN_TTL_SECONDS="20",
            VERIFICATION_TOKEN_TTL_SECONDS="21",
            SESSION_TTL_SECONDS="22",
        )
        files = {
            "app.py": (
                "import os\n"
                "from wsgiref.simple_server import make_server\n"
                "from pathlib import Path\n\n"
                "def application(environ, start_response):\n"
                "    if os.environ.get('AIAE_ISOLATED_ACCEPTANCE') != '1':\n"
                "        start_response('503 Service Unavailable', [])\n"
                "        return [b'fixture unavailable']\n"
                "    if environ['PATH_INFO'] == '/setup':\n"
                "        start_response('201 Created',"
                " [('Content-Type', 'application/json')])\n"
                '        return [b\'{"id": "fixture-1", "status": "active"}\']\n'
                "    start_response('200 OK', [('Content-Type', 'text/html')])\n"
                "    data = Path(os.environ['AIAE_DATA_DIR'])\n"
                "    visible = (Path('/verification').exists() or "
                "(data / 'developer-state.txt').exists())\n"
                "    keys = ['RESET_TOKEN_TTL_SECONDS', "
                "'VERIFICATION_TOKEN_TTL_SECONDS', 'SESSION_TTL_SECONDS']\n"
                "    lifetimes = ','.join(os.environ[key] for key in keys)\n"
                "    body = f'<h1>ready {lifetimes}</h1>'.encode()\n"
                "    return [b'shared' if visible else body]\n\n"
                "if __name__ == '__main__':\n"
                "    with make_server('127.0.0.1', 8000, application) as server:\n"
                "        server.serve_forever()\n"
            ),
            "requirements.txt": "# Standard library application.\n",
            "README.md": "Run the local HTTP fixture with python app.py.\n",
            "prototype.html": "<!doctype html><html><body><h1>ready</h1></body></html>",
            "tests/test_developer.py": (
                "import os\n"
                "from pathlib import Path\n\n"
                "def test_developer():\n"
                "    assert 'AIAE_ISOLATED_ACCEPTANCE' not in os.environ\n"
                "    data = Path(os.environ['AIAE_DATA_DIR'])\n"
                "    (data / 'developer-state.txt').write_text('developer fixture')\n"
            ),
        }
        project = BuildProject(
            title="Isolated HTTP fixture",
            runtime_id=profile.id,
            files=[dict(path=path, content=content) for path, content in files.items()],
            tasks=[
                dict(
                    task_id="TASK-001",
                    requirement_ids=["REQ-001"],
                    paths=list(files),
                    explanation="Expose one HTTP endpoint.",
                )
            ],
            limitations=[],
        )
        tests = (
            "import json\nimport os\nfrom pathlib import Path\n"
            "from urllib.request import Request, urlopen\n"
            "from playwright.sync_api import sync_playwright\n\n"
            "def test_http(assert_http_setup):\n"
            "    assert not Path('/project').exists()\n"
            "    assert not Path('/work/project').exists()\n"
            "    assert not Path('/work/data').exists()\n"
            "    reports = Path(os.environ['AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR'])\n"
            "    cases = json.loads((reports / 'results.json').read_text())\n"
            "    assert cases == [{'report': 'developer.xml', "
            "'name': 'test_developer', 'classname': 'tests.test_developer', "
            "'passed': True}]\n"
            "    assert len(os.environ['AIAE_ACCEPTANCE_JWT_SECRET']) >= 40\n"
            "    assert 'JWT_SECRET' not in os.environ\n"
            "    assert 'AIAE_ISOLATED_ACCEPTANCE' not in os.environ\n"
            "    keys = ['RESET_TOKEN_TTL_SECONDS', "
            "'VERIFICATION_TOKEN_TTL_SECONDS', 'SESSION_TTL_SECONDS']\n"
            "    lifetimes = ','.join(os.environ['AIAE_ACCEPTANCE_' + key]"
            " for key in keys)\n"
            "    assert lifetimes == '20,21,22'\n"
            "    url = os.environ['AIAE_ACCEPTANCE_URL']\n"
            "    record = assert_http_setup(\n"
            "        Request(url + '/setup', data=b'{}'), 201,\n"
            "        step='Create fixture', expected_fields={'status': 'active'})\n"
            "    assert record['id'] == 'fixture-1'\n"
            "    with urlopen(url, timeout=5) as response:\n"
            "        expected = f'<h1>ready {lifetimes}</h1>'.encode()\n"
            "        assert response.read() == expected\n\n"
            "def test_browser():\n"
            "    with sync_playwright() as playwright:\n"
            "        browser = playwright.chromium.launch(args=['--no-sandbox'])\n"
            "        page = browser.new_page()\n"
            "        page.goto(os.environ['AIAE_ACCEPTANCE_URL'])\n"
            "        assert page.locator('body').inner_text() == 'ready 20,21,22'\n"
            "        browser.close()\n"
        )
        suite = VerificationSuite(
            contract="Verify independent HTTP behavior with no candidate mounts.",
            files=[dict(path="test_http.py", content=tests)],
            cases=[
                dict(
                    test_id="TC-001", requirement_ids=["REQ-001"], test_name="test_http"
                ),
                dict(
                    test_id="TC-002",
                    requirement_ids=["REQ-001"],
                    test_name="test_browser",
                ),
            ],
        )
        runner = DockerBuildRunner(
            settings,
            await image_identity(settings, profile.image),
            profile,
            visual_review=True,
        )
        with TemporaryDirectory() as directory:
            workspace = Path(directory)
            invalid = suite.model_copy(deep=True)
            invalid.files[0].content = (
                "import aiae_unprovisioned_fixture\n" + invalid.files[0].content
            )
            rejected = await runner.check(project, invalid, workspace, 0)
            self.assertFalse(rejected.passed)
            self.assertEqual(rejected.tests_run, 0)
            self.assertIn(
                '"test_http.py": ["aiae_unprovisioned_fixture"]', rejected.log
            )
            self.assertNotIn("Phase: setup", rejected.log)
            first = await runner.check(project, suite, workspace, 1)
            self.assertTrue(first.passed, first.log)
            self.assertIn("Phase: verification preflight", first.log)
            self.assertEqual(first.acceptance_boundary, "isolated_http")
            self.assertEqual(first.executed_test_ids, ["TC-001", "TC-002"])
            self.assertTrue(
                (workspace / "attempt-1" / "visual-review.json").is_file(),
                first.log,
            )
            selected = await runner.check(
                project, suite, workspace, 2, case_ids={"TC-001"}, capture_visuals=False
            )
            self.assertTrue(selected.passed, selected.log)
            self.assertEqual(
                executed_acceptance_names(selected.test_reports), {"test_http"}
            )
            app = project.files[0]
            app.content = app.content.replace("<h1>ready ", "<h1>broken ")
            failed = await runner.check(project, suite, workspace, 3)
            probe = await runner.check(
                project, suite, workspace, 4, negative_control=True
            )
            bad_setup = project.model_copy(deep=True)
            app = bad_setup.files[0]
            app.content = app.content.replace('"status": "active"', '"status": "held"')
            blocked = await runner.check(
                bad_setup,
                suite,
                workspace,
                5,
                case_ids={"TC-001"},
                capture_visuals=False,
            )
        self.assertFalse(failed.passed)
        self.assertNotIn("Phase: verification preflight", failed.log)
        self.assertEqual(failed.failed_test_names, ["test_http"], failed.log)
        self.assertEqual(first.verification_sha256, failed.verification_sha256)
        self.assertEqual(failed.executed_test_ids, ["TC-001"], failed.log)
        self.assertEqual(probe.purpose, "negative_control")
        self.assertFalse(probe.timed_out, probe.log)
        self.assertEqual(probe.errors, 0, probe.log)
        self.assertEqual(probe.skipped, 0, probe.log)
        self.assertEqual(probe.executed_test_ids, ["TC-001", "TC-002"], probe.log)
        self.assertCountEqual(probe.failed_test_names, ["test_http", "test_browser"])
        self.assertFalse(blocked.passed)
        self.assertEqual(blocked.failed_test_names, ["test_http"])
        self.assertIn(
            "Acceptance setup [Create fixture]: "
            "response did not establish required fields: status.",
            blocked.test_reports["acceptance/acceptance.xml"],
        )


@unittest.skipUnless(
    os.environ.get("AIAE_WEB_SMOKE_IMAGE") and os.environ.get("AIAE_WEB_SMOKE_FIXTURE"),
    "Provide an offline compiler image and real npm fixture lockfile",
)
class WebRuntimeContainerTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, kind, **changes):
        profile = smoke_profile()
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_TIMEOUT_SECONDS=120,
            AIAE_BUILD_AUTO_BUILD_IMAGES=False,
        )
        with TemporaryDirectory() as directory:
            return await DockerBuildRunner(
                settings, await image_identity(settings, profile.image), profile
            ).check(
                smoke_project(kind, **changes), smoke_suite(kind), Path(directory), 0
            )

    async def test_real_typescript_compilation_and_behavior(self):
        result = await self.check("typescript")
        self.assertTrue(result.passed, result.log)
        self.assertEqual(result.tests_run, 3)

    async def test_real_react_tsx_compilation_rendering_and_escaping(self):
        result = await self.check("react")
        self.assertTrue(result.passed, result.log)
        self.assertEqual(result.tests_run, 3)

    async def test_type_errors_are_not_treated_as_successful_transpilation(self):
        result = await self.check("typescript", type_error=True)
        self.assertFalse(result.passed)
        self.assertIn("TS2322", result.log)

    async def test_typescript_failure_repair_preserves_frozen_tests(self):
        profile, suite = smoke_profile(), smoke_suite("typescript")
        bad, good = (
            smoke_project("typescript", broken=True),
            smoke_project("typescript"),
        )
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=profile.id,
                        rationale="Explicit TypeScript fixture",
                        environment_plan=environment_plan(profile),
                        blockers=[],
                    ),
                    "runtime",
                ),
                _agent_result(suite, "verification"),
                _agent_result(bad, "candidate"),
                _agent_result(
                    BuildDiagnosis(
                        category="application",
                        explanation="sum subtracts its arguments",
                        evidence="The actual developer assertion failed.",
                        affected_paths=["src/math.ts"],
                    ),
                    "diagnosis",
                ),
                _agent_result(project_repair(bad, good), "repair"),
                _agent_result(
                    CodeReviewAssessment(
                        summary="The repaired function adds its arguments.",
                        verdict="ready",
                        outcome_checks=[
                            BuildOutcomeCheck(
                                outcome_id="TASK-001-OUT-001",
                                status="supported",
                                path="src/math.ts",
                                quote="return a + b;",
                                rationale="The sum includes both inputs.",
                            )
                        ],
                    ),
                    "review",
                ),
            ]
        )
        with TemporaryDirectory() as directory:
            result = await draft_build(
                provider,
                build_evidence(
                    {"REQ-001": "TypeScript sum(a,b) returns their numeric sum."},
                    {"TC-001": "REQ-001: sum(2,3)=5", "TC-002": "REQ-001: sum(-2,2)=0"},
                ),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_TIMEOUT_SECONDS=120,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_REPAIRS=1,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        bundle = result.output
        self.assertFalse(bundle.checks[0].passed)
        self.assertTrue(bundle.checks[1].passed)
        self.assertEqual(
            bundle.checks[0].verification_sha256, bundle.checks[1].verification_sha256
        )
        self.assertEqual(
            bundle.checks[0].runtime_sha256, bundle.checks[1].runtime_sha256
        )
