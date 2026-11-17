"""Verify exact baseline coverage survives bounded native test generation."""

import asyncio
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import VerificationSuite
from core.v1.services.build.verification_generation import (
    VerificationContract,
    draft_verification,
)
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile


class VerificationBatchTests(unittest.IsolatedAsyncioTestCase):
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
            if current.response_schema is VerificationContract:
                return SimpleNamespace(
                    output=VerificationContract(contract="Public API")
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
            if request.response_schema is VerificationContract:
                return SimpleNamespace(
                    output=VerificationContract(contract="Fixed public API")
                )
            selected = set(re.findall(r"TC-\d{3}", request.messages[-1].text))
            generated.append(selected)
            suite = VerificationSuite(
                contract="Fixed public API",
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
                provider, initial_request(build_evidence()), cases, {"REQ-001"}, profile
            )
        self.assertEqual(set().union(*generated), cases)
        self.assertEqual(sum(map(len, generated)), len(cases))
        self.assertEqual(len({file.path for file in suite.files}), 2)
        self.assertTrue(all(file.path.startswith("part-") for file in suite.files))
        self.assertEqual(review.await_count, 3)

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
