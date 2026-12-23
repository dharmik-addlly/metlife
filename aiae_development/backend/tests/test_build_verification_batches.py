"""Verify exact baseline coverage survives bounded native test generation."""

import asyncio
import json
import re
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildProject, VerificationSuite
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.verification_generation import (
    VerificationContract,
    VerificationTimingControl,
    draft_verification,
    verification_context,
)
from core.v1.services.planning.schemas import PlanningBundle, TestPrerequisite
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import (
    ProfiledBuildProvider,
    build_test_profile,
    profiled_project,
)
from tests.native_build_fixture import native_profile
from tests.test_build import reviewed_outcome, verification
from tests.test_build_resilience import check
from utils.v1.errors import ProviderUnavailableError

CONTRACT_DETAILS = dict(
    interfaces="Fixed public operations and outputs",
    configuration="No external configuration",
    storage="No persistent storage",
    test_lifecycle="Run isolated native tests and clean up",
)


class VerificationBatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        reviewer = patch(
            "core.v1.services.build.verification_generation.review_artifact",
            new_callable=AsyncMock,
        )
        self.contract_review = reviewer.start()
        self.addCleanup(reviewer.stop)

    async def test_clock_case_requires_setup_and_declared_interface(self):
        cases = {
            "TC-001": "REQ-001: Advance system time past the configured boundary.",
            "TC-002": "REQ-001: Confirm the normal service stays available.",
        }
        arguments = dict(contract="Public API", **CONTRACT_DETAILS)
        clock = VerificationTimingControl(
            test_id="TC-001",
            setup="Set the preference with PUT /api/v1/preferences.",
            clock_and_observations="Reach the boundary and observe one reminder.",
        )
        missing = VerificationContract(**arguments)
        undeclared = missing.model_copy(update={"timing_controls": [clock]})
        valid = undeclared.model_copy(update={"interfaces": "PUT /api/v1/preferences"})
        drafts = iter((missing, undeclared, valid))

        async def generate(request):
            if issubclass(request.response_schema, VerificationContract):
                return _agent_result(next(drafts), "contract")
            self.assertIn("Timing control", request.messages[-1].text)
            key = re.search(r"TC-\d{3}", request.messages[-1].text)[0]
            return _agent_result(
                VerificationSuite(
                    contract="Public API",
                    files=[
                        dict(
                            path="test_api.py",
                            content="def test_api():\n    assert status == 200\n",
                        )
                    ],
                    cases=[
                        dict(
                            test_id=key,
                            requirement_ids=["REQ-001"],
                            test_name="test_api",
                        )
                    ],
                ),
                key,
            )

        profile = native_profile("python")
        profile.verification_batch_size = 1
        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with patch(
            "core.v1.services.build.verification_generation.check_verification",
            new_callable=AsyncMock,
        ) as review:
            suite = await draft_verification(
                provider,
                initial_request(build_evidence(cases=cases)),
                set(cases),
                {"REQ-001"},
                profile,
            )
        self.contract_review.assert_awaited_once()
        initial, _, retry = [
            call.args[0] for call in provider.generate.await_args_list[:3]
        ]
        self.assertIn("timing_controls include TC-001.", initial.messages[-1].text)
        self.assertIn("TC-001: /api/v1/preferences", retry.messages[-1].text)
        self.assertIn("PUT /api/v1/preferences", suite.contract)
        self.assertEqual(provider.generate.await_count, 5)
        for call in review.await_args_list:
            _, review_request, candidate, *_ = call.args
            self.assertIn("PUT /api/v1/preferences", candidate.contract)
            self.assertFalse(
                any("Timing control" in msg.text for msg in review_request.messages)
            )

    async def test_task_starts_coding_before_remaining_suite_is_ready(self):
        cases = {
            "TC-002": "REQ-001: Home succeeds",
            "TC-001": "REQ-002: Status succeeds",
        }
        evidence = build_evidence(
            requirements={"REQ-001": "Serve home.", "REQ-002": "Serve status."},
            cases=cases,
        )
        plan_source = evidence.additional[-1]
        plan = PlanningBundle.model_validate_json(plan_source.source.content)
        first, later = plan.plan.tasks
        first.test_ids, later.test_ids = ["TC-002"], ["TC-001"]
        later.depends_on = [first.task_id]
        plan.test_dependencies = [
            TestPrerequisite(
                test_id=task.test_ids[0],
                test_quote=cases[task.test_ids[0]],
                required_task_ids=[task.task_id],
                reason="The matching feature must exist.",
            )
            for task in (first, later)
        ]
        evidence = replace(
            evidence,
            additional=(
                *evidence.additional[:-1],
                replace(
                    plan_source,
                    source=replace(plan_source.source, content=plan.model_dump_json()),
                ),
            ),
        )
        events = []
        release_later_test = asyncio.Event()

        class Provider(ProfiledBuildProvider):
            async def generate(provider, request):
                if issubclass(request.response_schema, VerificationContract):
                    return _agent_result(
                        VerificationContract(contract="Public API", **CONTRACT_DETAILS),
                        "contract",
                    )
                if request.response_schema is VerificationSuite:
                    key = re.search(r"TC-\d{3}", request.messages[-1].text)[0]
                    if key == "TC-001":
                        await release_later_test.wait()
                    name = "test_home" if key == "TC-002" else "test_status"
                    return _agent_result(
                        VerificationSuite(
                            contract="Public API",
                            files=[
                                dict(
                                    path=f"{name}.py",
                                    content=(
                                        "from app import application\n"
                                        f"def {name}():\n"
                                        "    response = []\n"
                                        "    application({}, "
                                        "lambda s, h: response.append(s))\n"
                                        "    assert response[0] == '200 OK'\n"
                                    ),
                                )
                            ],
                            cases=[
                                dict(
                                    test_id=key,
                                    requirement_ids=[
                                        "REQ-001" if key == "TC-002" else "REQ-002"
                                    ],
                                    test_name=name,
                                )
                            ],
                        ),
                        key,
                    )
                if request.response_schema is BuildProject:
                    self.assertIn("test_home", request.messages[0].text)
                    self.assertNotIn("test_status", request.messages[0].text)
                    self.assertFalse(release_later_test.is_set())
                    events.append("coding")
                    return _agent_result(profiled_project(), "code")
                return await super().generate(request)

        async def review(*args, partitions_reviewed=False, review_checkpoint=None):
            events.append(
                "complete review" if partitions_reviewed else args[2].cases[0].test_id
            )

        async def run_checks(_source, suite, *_args, case_ids):
            self.assertEqual({case.test_id for case in suite.cases}, cases.keys())
            self.assertEqual(case_ids, {"TC-002"})
            events.append("checks")
            return check()

        def progress(event):
            if event["message"] == "Finishing the remaining acceptance tests":
                release_later_test.set()

        profile = build_test_profile()
        profile.verification_batch_size = 1
        provider = Provider(
            [
                _agent_result(
                    CodeReviewAssessment(
                        summary="Ready",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "q",
                )
            ]
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.image_identity",
                AsyncMock(return_value="sha256:test"),
            ),
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                AsyncMock(side_effect=review),
            ),
            patch(
                "core.v1.services.build.drafting.DockerBuildRunner.check",
                AsyncMock(side_effect=run_checks),
            ),
        ):
            result = await asyncio.wait_for(
                draft_build(
                    provider,
                    evidence,
                    BuildConfig(
                        _env_file=None,
                        AIAE_BUILD_PROFILES=[profile],
                        AIAE_BUILD_ROOT=Path(directory),
                        AIAE_BUILD_AGENT_ENABLED=False,
                        AIAE_BUILD_VERIFICATION_PROBES=0,
                    ),
                    progress,
                    task_scope=TaskBuildScope(first, ()),
                ),
                timeout=5,
            )
        self.assertEqual(result.output.status, "checks_passed")
        self.assertEqual(
            events, ["TC-002", "coding", "TC-001", "complete review", "checks"]
        )

    async def test_contract_repair_precedes_native_batch_generation(self):
        await self._check_contract_fixtures(repair=True)

    async def test_unresolved_contract_blocks_every_native_batch(self):
        await self._check_contract_fixtures(repair=False, resume=True)

    async def _check_contract_fixtures(self, *, repair, resume=False):
        self.contract_review.reset_mock()
        generated = []
        contracts = 0

        async def generate(request):
            nonlocal contracts
            if issubclass(request.response_schema, VerificationContract):
                contracts += 1
                if contracts > 1:
                    self.assertIn("seed password", request.system_instruction)
                if resume and contracts >= 3:
                    self.assertIn("Build a fresh response", request.system_instruction)
                    self.assertFalse(
                        any(m.role == "assistant" for m in request.messages)
                    )
                return SimpleNamespace(
                    output=VerificationContract(
                        contract="Public API",
                        **{
                            **CONTRACT_DETAILS,
                            "test_lifecycle": (
                                "seed password test-only; clock starts at 21:00:00Z"
                                if repair and contracts > 1
                                else "seed Admin username"
                            ),
                        },
                    )
                )
            # No test batch can guess fixtures while the review is failing.
            self.assertTrue(repair)
            expected_reviews = 4 if resume else 2
            self.assertEqual(contracts, expected_reviews)
            self.assertEqual(self.contract_review.await_count, expected_reviews)
            key = re.search(r"TC-\d{3}", request.messages[-1].text)[0]
            generated.append(key)
            return SimpleNamespace(
                output=VerificationSuite(
                    contract="Public API",
                    files=[
                        dict(
                            path="test_api.py",
                            content="def test_api():\n    assert status == 200\n",
                        )
                    ],
                    cases=[
                        dict(
                            test_id=key,
                            requirement_ids=["REQ-001"],
                            test_name="test_api",
                        )
                    ],
                )
            )

        async def review(*args, **kwargs):
            value = args[2]
            if "seed password test-only" not in value.test_lifecycle:
                raise QualityReviewError(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="Privileged login",
                                candidate_location="test_lifecycle",
                                status="missing",
                                explanation="No usable seed credentials",
                            )
                        ],
                        decision_checks=[],
                        findings=[
                            dict(
                                item_key="fixtures",
                                location="test_lifecycle",
                                issue="Missing seed password and exact clock fixture",
                                evidence="Privileged login and exact boundary tests",
                                correction="Define seed password and clock",
                                severity="material",
                                confidence="high",
                            )
                        ],
                    )
                )

        self.contract_review.side_effect = review
        profile = native_profile("python")
        profile.verification_batch_size = 1
        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                new_callable=AsyncMock,
            ),
        ):
            args = (
                provider,
                initial_request(
                    build_evidence(
                        cases={
                            "TC-001": "REQ-001: First",
                            "TC-002": "REQ-001: Second",
                        }
                    )
                ),
                {"TC-001", "TC-002"},
                {"REQ-001"},
                profile,
            )
            if not repair:
                with self.assertRaises(ProviderUnavailableError):
                    await draft_verification(*args, cache_root=Path(directory))
                self.assertEqual(generated, [])
                self.assertEqual(contracts, 3)
                repair = True
            await draft_verification(*args, cache_root=Path(directory))
            self.assertEqual(set(generated), {"TC-001", "TC-002"})

    async def test_unpartitioned_suite_keeps_repair_feedback_after_interruption(self):
        suite = verification()
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(suite, "suite"))
        )
        request = initial_request(build_evidence())
        profile = native_profile("python").model_copy(
            update={"verification_batch_size": 0}
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                AsyncMock(
                    side_effect=[
                        ValueError("Cover the status assertion."),
                        ProviderUnavailableError("provider_timeout"),
                        None,
                    ]
                ),
            ),
        ):
            args = provider, request, {"TC-001"}, {"REQ-001"}, profile
            with self.assertRaises(ProviderUnavailableError):
                await draft_verification(*args, cache_root=Path(directory))
            recovered = await draft_verification(*args, cache_root=Path(directory))

        self.assertEqual(recovered, suite)
        self.assertIn(
            "Cover the status assertion.",
            provider.generate.call_args.args[0].system_instruction,
        )

    async def test_combined_review_repairs_only_the_identified_partition(self):
        await self.check_partition_repairs(late_finding=False)

    async def test_new_partition_finding_on_third_review_repairs_in_same_run(self):
        await self.check_partition_repairs(late_finding=True)

    async def check_partition_repairs(self, *, late_finding):
        generated = []
        corrections = {
            "TC-001": "Use the frozen JSON field",
            "TC-002": "Use the frozen path",
        }
        case_ids = {"TC-001", "TC-002", "TC-003"}

        async def generate(request):
            if issubclass(request.response_schema, VerificationContract):
                return SimpleNamespace(
                    output=VerificationContract(
                        contract="Public API", **CONTRACT_DETAILS
                    )
                )
            selected = re.search(r"TC-\d{3}", request.messages[1].text)[0]
            generated.append(selected)
            content = "def test_api():\n    assert status == 200\n"
            if late_finding and generated.count(selected) > 1:
                content += '    assert result["status"] == 200\n'
            if late_finding and generated.count(selected) > 2:
                content += '    assert result["path"] == "/api"\n'
            if not late_finding and generated.count(selected) == 3:
                self.assertIn("Build a fresh response", request.system_instruction)
                self.assertFalse(any(m.role == "assistant" for m in request.messages))
                content += '    assert result["status"] == 200\n'
            return SimpleNamespace(
                output=VerificationSuite(
                    contract="Public API",
                    files=[
                        dict(
                            path="test_api.py",
                            content=content,
                        )
                    ],
                    cases=[
                        dict(
                            test_id=selected,
                            requirement_ids=["REQ-001"],
                            test_name="test_api",
                        )
                    ],
                )
            )

        combined = 0

        async def review(*args, partitions_reviewed=False, review_checkpoint=None):
            nonlocal combined
            if not partitions_reviewed:
                test_id = args[2].cases[0].test_id
                if generated.count(test_id) > 1:
                    for key, correction in corrections.items():
                        if key == test_id:
                            self.assertIn(correction, args[1].system_instruction)
                        else:
                            self.assertNotIn(correction, args[1].system_instruction)
                return
            self.assertEqual({case.test_id for case in args[2].cases}, case_ids)
            combined += 1
            if combined <= (3 if late_finding else 2):
                raise QualityReviewError(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="Shared setup",
                                candidate_location="/contract",
                                status="covered",
                                explanation="Other setup is usable",
                            )
                        ],
                        decision_checks=[],
                        findings=[
                            dict(
                                item_key=key,
                                location=f"part-{index:03d}/test_api.py",
                                issue="Wrong public interface",
                                evidence="Frozen public contract",
                                correction=correction,
                                severity="material",
                                confidence="high",
                            )
                            for index, (key, correction) in enumerate(
                                corrections.items()
                            )
                            if not late_finding or index == int(combined == 3)
                        ],
                    )
                )

        profile = native_profile("python")
        profile.verification_batch_size = 1
        request = initial_request(
            build_evidence(
                cases={key: f"REQ-001: Exercise {key}" for key in sorted(case_ids)}
            )
        )
        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                AsyncMock(side_effect=review),
            ),
        ):
            args = (provider, request, case_ids, {"REQ-001"}, profile)
            progress = []
            await draft_verification(
                *args,
                cache_root=None if late_finding else Path(directory),
                on_repair=lambda: progress.append("repair"),
            )
            self.assertEqual(len(progress), 3 if late_finding else 2)
        self.assertEqual(generated.count("TC-001"), 3)
        self.assertEqual(generated.count("TC-002"), 2 if late_finding else 3)
        self.assertEqual(generated.count("TC-003"), 1)
        self.assertEqual(combined, 4 if late_finding else 3)

    async def test_platform_cases_remain_in_full_baseline_without_native_placeholders(
        self,
    ):

        cases = {"TC-001", "TC-002", "TC-003"}
        profile = native_profile("python")
        profile.verification_batch_size = 1
        profile.platform_verification_capabilities = ["git.development_only"]

        async def generate(request):
            if issubclass(request.response_schema, VerificationContract):
                return SimpleNamespace(
                    output=request.response_schema(
                        contract="Public API",
                        **CONTRACT_DETAILS,
                        platform_cases=[
                            dict(
                                test_id="TC-003",
                                requirement_ids=["REQ-001"],
                                capability="git.development_only",
                                rationale="Delivery follows QA",
                            )
                        ],
                    )
                )
            key = re.search(r"TC-\d{3}", request.messages[-1].text)[0]
            return SimpleNamespace(
                output=VerificationSuite(
                    contract="Public API",
                    files=[
                        dict(
                            path="test_api.py",
                            content="def test_api():\n    assert status == 200\n",
                        )
                    ],
                    cases=[
                        dict(
                            test_id=key,
                            requirement_ids=["REQ-001"],
                            test_name="test_api",
                        )
                    ],
                )
            )

        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with (
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                new_callable=AsyncMock,
            ),
            patch(
                "core.v1.services.build.verification_generation.review_artifact",
                new_callable=AsyncMock,
            ) as review,
        ):
            suite = await draft_verification(
                provider,
                initial_request(
                    build_evidence(cases={key: "REQ-001: Case" for key in cases})
                ),
                cases,
                {"REQ-001"},
                profile,
            )
        self.assertEqual({row.test_id for row in suite.cases}, {"TC-001", "TC-002"})
        self.assertEqual([row.test_id for row in suite.platform_cases], ["TC-003"])
        review.assert_awaited_once()

    def test_partition_preserves_exact_cases_without_implementation_duplication(self):
        evidence = build_evidence(
            cases={"TC-001": "REQ-001: First", "TC-002": "REQ-001: Second"}
        )
        request = initial_request(evidence)
        scoped = verification_context(request, {"TC-002"})
        baseline = next(
            s.content for s in scoped.sources if s.category == "test_case_baseline"
        )
        self.assertIn("TC-002", baseline)
        self.assertNotIn("TC-001", baseline)
        self.assertTrue(
            any(s.category == "implementation_plan" for s in request.sources)
        )
        self.assertFalse(
            any(s.category == "implementation_plan" for s in scoped.sources)
        )
        preview = next(s for s in request.sources if s.category == "html_prototype")
        document = json.loads(preview.content)
        trimmed = json.loads(
            next(s.content for s in scoped.sources if s.category == "html_prototype")
        )
        self.assertEqual(trimmed["plan"]["screens"], document["plan"]["screens"])

    def test_partition_resolves_only_stored_fixture_cells(self):
        request = initial_request(build_evidence())
        dataset = {
            "tables": [
                {
                    "entity_id": "E",
                    "columns": ["id", "state"],
                    "rows": [[1, "new"], [2, "active"]],
                }
            ],
            "scenario_coverage": [
                {
                    "test_id": "TC-001",
                    "rows": [{"entity_id": "E", "row": 2}],
                    "execution_input": "evaluate",
                },
                {"test_id": "TC-002", "rows": []},
            ],
        }
        source = next(s for s in request.sources if s.category == "synthetic_dataset")
        request = replace(
            request, sources=(replace(source, content=json.dumps(dataset)),)
        )
        scoped = verification_context(request, {"TC-001"})
        projected = json.loads(scoped.sources[0].content)
        self.assertEqual(projected["tables"], dataset["tables"])
        self.assertEqual(
            projected["scenario_coverage"],
            [
                {
                    "test_id": "TC-001",
                    "rows": [
                        {
                            "entity_id": "E",
                            "row": 2,
                        }
                    ],
                    "execution_input": "evaluate",
                }
            ],
        )
        self.assertEqual(json.loads(request.sources[0].content), dataset)
        for number in (0, 3):
            dataset["scenario_coverage"][0]["rows"][0]["row"] = number
            bad = replace(source, content=json.dumps(dataset))
            with self.assertRaisesRegex(ValueError, "outside its table"):
                verification_context(replace(request, sources=(bad,)), {"TC-001"})

    def test_scoped_cases_keep_transitive_prerequisites_and_shared_policies(self):
        request = initial_request(build_evidence(cases={"TC-001": "REQ-001: First"}))

        def story(i, dep, kind="functional"):
            return (
                f"## REQ-{i:03d} · Story {i}\n\n- **Type:** {kind}\n"
                f"- **Description:** Behavior {i}\n- **Dependencies:**\n- {dep}\n"
                "### Acceptance scenarios\n\n"
                f"### REQ-{i:03d}-SC-01 · Positive · Action\n"
                f"- **Then:** Evidence {i}\n\n"
            )

        text = (
            "# Requirement Story Baseline\n\n"
            + story(1, "REQ-002")
            + story(2, "REQ-003")
            + story(3, "None recorded")
            + story(4, "None recorded")
            + story(5, "None recorded", "control")
            + story(6, "None recorded").replace("Positive", "Permission")
            + story(7, "None recorded").replace("Positive", "Recovery")
            + story(8, "None recorded").replace("Positive", "Consent")
            + story(9, "None recorded").replace("Action", "decision_required")
            + "## Open questions\n\n- Owner decision"
        )
        source = next(
            s for s in request.sources if s.category == "requirement_baseline"
        )
        request = replace(
            request,
            sources=tuple(
                replace(s, content=text) if s is source else s for s in request.sources
            ),
        )
        scoped = verification_context(request, {"TC-001"})
        content = next(
            s.content for s in scoped.sources if s.category == "requirement_baseline"
        )
        self.assertNotIn("Evidence 4", content)
        self.assertIn("Behavior 4", content)
        for i in (1, 2, 3, 5, 6, 7, 8, 9):
            self.assertIn(f"Evidence {i}", content)
        self.assertIn("Owner decision", content)
        for invalid in (
            text.replace("REQ-002", "REQ-999", 1),
            text + "\n\n" + story(1, "REQ-004"),
        ):
            ambiguous = replace(
                request,
                sources=tuple(
                    replace(s, content=invalid)
                    if s.artifact_id == source.artifact_id
                    else s
                    for s in request.sources
                ),
            )
            checked = verification_context(ambiguous, {"TC-001"})
            self.assertEqual(
                next(
                    s.content
                    for s in checked.sources
                    if s.category == "requirement_baseline"
                ),
                invalid,
            )
        self.assertIn(
            "Evidence 4",
            next(
                s.content
                for s in request.sources
                if s.category == "requirement_baseline"
            ),
        )

    async def test_completed_partition_survives_another_partition_failure(self):
        request = initial_request(
            build_evidence(
                cases={"TC-001": "REQ-001: First", "TC-002": "REQ-001: Second"}
            )
        )
        profile = native_profile("python")
        profile.verification_batch_size = 1
        completed = asyncio.Event()
        generated = []
        fail = True

        async def generate(current):
            if issubclass(current.response_schema, VerificationContract):
                return SimpleNamespace(
                    output=VerificationContract(
                        contract="Public API", **CONTRACT_DETAILS
                    )
                )
            selected = re.search(r"TC-\d{3}", current.messages[-1].text)[0]
            generated.append(selected)
            if selected == "TC-002" and fail:
                await completed.wait()
                await asyncio.sleep(0)
                raise RuntimeError("Temporary provider outage")
            return SimpleNamespace(
                output=VerificationSuite(
                    contract="Public API",
                    files=[
                        dict(
                            path="test_api.py",
                            content=f"def test_{selected.replace('-', '_')}():\n"
                            "    assert status == 200\n",
                        )
                    ],
                    cases=[
                        dict(
                            test_id=selected,
                            requirement_ids=["REQ-001"],
                            test_name="test_" + selected.replace("-", "_"),
                        )
                    ],
                )
            )

        async def reviewed(*args, **kwargs):
            if args[2].cases[0].test_id == "TC-001":
                completed.set()

        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.verification_generation.check_verification",
                AsyncMock(side_effect=reviewed),
            ),
        ):
            with self.assertRaises(ExceptionGroup):
                await draft_verification(
                    provider,
                    request,
                    {"TC-001", "TC-002"},
                    {"REQ-001"},
                    profile,
                    cache_root=Path(tmp),
                    image_id="sha256:test",
                )
            fail = False
            suite = await draft_verification(
                provider,
                request,
                {"TC-001", "TC-002"},
                {"REQ-001"},
                profile,
                cache_root=Path(tmp),
                image_id="sha256:test",
                priority_cases=frozenset({"TC-002"}),
            )
        self.assertEqual([c.test_id for c in suite.cases], ["TC-002", "TC-001"])
        self.assertEqual(
            [f.path for f in suite.files],
            ["part-000/test_api.py", "part-001/test_api.py"],
        )
        self.assertIn("test_TC_001", suite.files[1].content)
        self.assertEqual(generated.count("TC-001"), 1)
        self.assertEqual(generated.count("TC-002"), 2)
        self.assertEqual(len(suite.cases), 2)

    async def test_each_original_case_is_generated_once_and_combined_suite_is_reviewed(
        self,
    ):
        cases = {f"TC-{i:03d}" for i in range(1, 5)}
        generated = []

        async def generate(request):
            if issubclass(request.response_schema, VerificationContract):
                return SimpleNamespace(
                    output=VerificationContract(
                        contract="Fixed public API", **CONTRACT_DETAILS
                    )
                )
            selected = set(re.findall(r"TC-\d{3}", request.messages[-1].text))
            generated.append(selected)
            suite = VerificationSuite(
                contract="Incomplete batch summary without public routes",
                files=[
                    dict(
                        path="test_api.py",
                        content="def test_api():\n    assert status == 200\n",
                    )
                ],
                cases=[
                    dict(
                        test_id=key,
                        requirement_ids=["REQ-001"],
                        test_name=f"test_{key}",
                    )
                    for key in selected
                ],
            )
            return SimpleNamespace(output=suite)

        profile = native_profile("python")
        profile.verification_batch_size = 2
        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        with patch(
            "core.v1.services.build.verification_generation.check_verification",
            new_callable=AsyncMock,
        ) as review:
            suite = await draft_verification(
                provider,
                initial_request(
                    build_evidence(cases={key: "REQ-001: Case" for key in cases})
                ),
                cases,
                {"REQ-001"},
                profile,
            )
        self.assertEqual(set().union(*generated), cases)
        self.assertEqual(sum(map(len, generated)), len(cases))
        self.assertEqual(len({file.path for file in suite.files}), 2)
        self.assertTrue(all(file.path.startswith("part-") for file in suite.files))
        self.assertEqual(review.await_count, 3)
        self.assertEqual(
            [
                call.kwargs.get("partitions_reviewed", False)
                for call in review.await_args_list
            ],
            [False, False, True],
        )
        self.assertTrue(suite.contract.startswith("Fixed public API"))
        for section in CONTRACT_DETAILS.values():
            self.assertIn(section, suite.contract)
        self.assertTrue(
            all(
                call.args[2].contract == suite.contract
                for call in review.await_args_list
            )
        )

    async def test_reviewed_checkpoint_avoids_regenerating_the_frozen_suite(self):
        suite = VerificationSuite(
            contract="Frozen public API",
            files=[
                dict(
                    path="test_api.py",
                    content="def test_ok():\n    assert status == 200\n",
                )
            ],
            cases=[
                dict(test_id="TC-001", requirement_ids=["REQ-001"], test_name="test_ok")
            ],
        )
        request = initial_request(build_evidence())
        profile = native_profile("python")
        provider = SimpleNamespace(
            generate=AsyncMock(side_effect=AssertionError("Must reuse checkpoint"))
        )
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.verification_generation._draft_verification",
                new_callable=AsyncMock,
                return_value=suite,
            ) as drafting,
        ):
            first = await draft_verification(
                provider,
                request,
                {"TC-001"},
                {"REQ-001"},
                profile,
                cache_root=Path(tmp),
                image_id="sha256:fixed",
            )
            # An implementation-only plan edit cannot invalidate identical QA.
            edited = replace(
                request,
                sources=tuple(
                    replace(s, content=s.content + " ")
                    if s.category == "implementation_plan"
                    else s
                    for s in request.sources
                ),
            )
            self.assertNotEqual(edited, request)
            second = await draft_verification(
                provider,
                edited,
                {"TC-001"},
                {"REQ-001"},
                profile,
                cache_root=Path(tmp),
                image_id="sha256:fixed",
            )
        self.assertEqual(first.model_dump(), second.model_dump())
        self.assertEqual(drafting.await_count, 1)
        provider.generate.assert_not_awaited()
