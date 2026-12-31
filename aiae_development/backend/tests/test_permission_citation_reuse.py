"""Check grant-citation-only revisions across consecutive full audits."""

import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.context import permission_evidence as access
from core.v1.services.context.context_package_service import ContextPackageService
from tests import test_permission_review_recovery as fixture


class GrantCitationReuseTests(IsolatedAsyncioTestCase):
    def setUp(self):
        examples = fixture.PermissionRecoveryTests()
        examples.setUp()
        self.examples = examples
        self.evidence = examples.evidence
        self.package = examples.package
        self.request = ContextPackageService._provider_request(
            self.evidence.sources, self.evidence.answers, self.evidence.records
        )
        self.provider = AsyncMock()
        self.retry = access.GrantRetry()

    async def check(self, package, reply, **changes):
        self.provider.generate.return_value = reply
        return await access.review_permissions(
            self.provider,
            changes.get("request", self.request),
            package,
            evidence=self.evidence,
            full_coverage=changes.get("full", True),
            retry=self.retry,
        )

    async def rejected(self):
        before = self.package.model_copy(deep=True)
        before.sections[0].statements[-2].source_references.append(
            str(self.evidence.sources.sources[1].artifact_id)
        )
        reply = self.examples.reply(range(1, 9))
        reply.output.decisions[-1].status = "unsupported"
        with self.assertRaises(QualityReviewError):
            await self.check(before, reply)

    async def test_unchanged_grants_require_complete_independent_challenge(self):
        rows = self.package.sections[0].statements[:-1]
        for row in rows:
            row.permission.rule_id = None
            row.text = row.permission.as_text()
        previous = await self.check(self.package, self.examples.reply(range(1, 9)))
        ids = [f"GRANT{i}" for i in range(1, 9)]

        async def challenge(request):
            self.assertIs(request.response_schema, access.PermissionRevisionReview)
            return fixture._agent_result(
                request.response_schema(checked_grants=ids, decisions=[]), "challenge"
            )

        self.provider.generate.side_effect = challenge
        result = await access.review_permissions(
            self.provider,
            self.request,
            self.package,
            evidence=self.evidence,
            full_coverage=True,
            prior_review=previous.output,
            unchanged_grants={f"/sections/0/statements/{i}/text" for i in range(8)},
        )
        self.assertEqual(result.output, previous.output)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_partial_challenge_reopens_all_grants(self):
        previous = await self.check(self.package, self.examples.reply(range(1, 9)))
        self.provider.generate.side_effect = [
            fixture._agent_result(
                access.PermissionRevisionReview(
                    checked_grants=["GRANT1"], decisions=[]
                ),
                "partial",
            ),
            self.examples.reply(range(1, 9), denied=(7,)),
        ]
        with self.assertRaises(QualityReviewError) as failed:
            await access.review_permissions(
                self.provider,
                self.request,
                self.package,
                evidence=self.evidence,
                full_coverage=True,
                prior_review=previous.output,
                retained_ids={f"R{i}" for i in range(1, 9)},
            )
        self.assertEqual(len(failed.exception.review.findings), 1)
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_one_rejected_citation_rechecks_only_its_grant(self):
        await self.rejected()
        result = await self.check(self.package, self.examples.reply([8]))
        current = self.provider.generate.await_args.args[0]
        self.assertEqual(self.provider.generate.await_count, 2)
        wire = json.loads(current.sources[-1].content)
        rows = wire["sections"][0]["statements"]
        self.assertEqual([r["grant_id"] for r in rows if "grant_id" in r], ["GRANT8"])
        self.assertEqual(len(result.output.coverage), 8)
        self.assertEqual(rows[0]["permission"]["role"], "Team member 1")
        self.assertIn("Suspended users", current.sources[1].content)

    async def test_repaired_grant_can_still_be_denied(self):
        await self.rejected()
        with self.assertRaises(QualityReviewError) as failed:
            await self.check(self.package, self.examples.reply([8], denied=(8,)))
        review = failed.exception.review
        self.assertEqual(len(review.coverage), 8)
        self.assertEqual(len(review.findings), 1)
        self.assertEqual(review.findings[0].location, "/sections/0/statements/7/text")

    async def test_other_changes_require_complete_review(self):
        for change in (
            "permission",
            "open_item",
            "request",
            "partial",
            "changed_source",
        ):
            with self.subTest(change=change):
                await self.rejected()
                draft = self.package.model_copy(deep=True)
                options = {}
                if change == "permission":
                    draft.sections[0].statements[-2].permission.scope = "all tasks"
                elif change == "open_item":
                    draft.sections[0].statements[-1].text = "A different uncertainty"
                elif change == "request":
                    options["request"] = replace(self.request, model="different")
                elif change == "changed_source":
                    draft.sections[0].statements[-2].source_references = [str(uuid4())]
                else:
                    options["full"] = False
                reply = self.examples.reply(range(1, 9))
                if change == "changed_source":
                    reply.output.decisions[-1].status = "unsupported"
                    with self.assertRaises(QualityReviewError):
                        await self.check(draft, reply, **options)
                else:
                    await self.check(draft, reply, **options)
                request = self.provider.generate.await_args.args[0]
                self.assertFalse(request.recovery)
