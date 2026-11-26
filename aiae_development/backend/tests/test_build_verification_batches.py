"""Verify exact baseline coverage survives bounded native test generation."""

import asyncio
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import VerificationSuite
from core.v1.services.build.verification_generation import (
    VerificationContract,
    draft_verification,
    verification_context,
)
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile

CONTRACT_DETAILS = dict(
    interfaces="Fixed public operations and outputs",
    configuration="No external configuration",
    storage="No persistent storage",
    test_lifecycle="Run isolated native tests and clean up",
)


class VerificationBatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_combined_review_repairs_only_the_identified_partition(self):
        generated = []

        async def generate(request):
            if issubclass(request.response_schema, VerificationContract):
                return SimpleNamespace(
                    output=VerificationContract(
                        contract="Public API", **CONTRACT_DETAILS
                    )
                )
            selected = re.search(r"TC-\d{3}", request.messages[1].text)[0]
            generated.append(selected)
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
                            test_id=selected,
                            requirement_ids=["REQ-001"],
                            test_name="test_api",
                        )
                    ],
                )
            )

        combined = 0

        async def review(*args):
            nonlocal combined
            if len(args[2].cases) == 2:
                combined += 1
                if combined == 1:
                    raise QualityReviewError(
                        ArtifactQualityReview(
                            coverage=[
                                dict(
                                    evidence="TC-002",
                                    candidate_location="part-001/test_api.py",
                                    status="covered",
                                    explanation="Reviewed exact case",
                                )
                            ],
                            decision_checks=[],
                            findings=[
                                dict(
                                    item_key="TC-002",
                                    location="part-001/test_api.py",
                                    issue="Wrong public path",
                                    evidence="Frozen public contract",
                                    correction="Use the frozen path",
                                    severity="material",
                                    confidence="high",
                                )
                            ],
                        )
                    )

        profile = native_profile("python")
        profile.verification_batch_size = 1
        request = initial_request(
            build_evidence(
                cases={"TC-001": "REQ-001: First", "TC-002": "REQ-001: Second"}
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
            await draft_verification(
                provider,
                request,
                {"TC-001", "TC-002"},
                {"REQ-001"},
                profile,
                cache_root=Path(directory),
            )
        self.assertEqual(generated.count("TC-001"), 1)
        self.assertEqual(generated.count("TC-002"), 2)
        self.assertEqual(combined, 2)
        self.assertIn(
            "Use the frozen path",
            provider.generate.call_args.args[0].system_instruction,
        )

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

        async def reviewed(*args):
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
            )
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
            second = await draft_verification(
                provider,
                request,
                {"TC-001"},
                {"REQ-001"},
                profile,
                cache_root=Path(tmp),
                image_id="sha256:fixed",
            )
        self.assertEqual(first.model_dump(), second.model_dump())
        self.assertEqual(drafting.await_count, 1)
        provider.generate.assert_not_awaited()
