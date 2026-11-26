"""Repair keeps earlier failures and human review feedback alongside current source."""

from types import SimpleNamespace

from tests.code_context_fixture import CodeContextFixture


class RepairEvidenceTests(CodeContextFixture):
    async def test_fourth_check_does_not_hide_first_failure_or_review_comments(self):
        await self.create_plan()
        await self.edit()
        self.run.state = "repair_ready"
        self.session.checks = [
            SimpleNamespace(
                details={
                    "argv": ["project-check", str(index)],
                    "stderr": "first failure" if index == 0 else "",
                },
                command_text="project-check",
                status="failed" if index == 0 else "passed",
                exit_code=1 if index == 0 else 0,
            )
            for index in range(4)
        ]
        self.session.events.extend(
            [
                SimpleNamespace(
                    event_type="BuildAssessed",
                    sequence=3,
                    payload={"assessment": {"likely_cause": "Observed boundary error"}},
                ),
                SimpleNamespace(
                    event_type="CodeReviewAssessed",
                    sequence=4,
                    payload={
                        "assessment": {
                            "findings": ["Keep the existing response contract"]
                        }
                    },
                ),
                SimpleNamespace(
                    event_type="ReviewDecisionRecorded",
                    sequence=5,
                    payload={
                        "decision": "request_changes",
                        "comment": "Preserve compatibility",
                    },
                ),
            ]
        )
        self.session.feedback = "Preserve compatibility"
        await self.edit(before="2", after="3")
        evidence = self.edit_calls[0]["repair_evidence"]
        self.assertEqual(len(evidence["checks"]), 4)
        self.assertEqual(evidence["checks"][0]["status"], "failed")
        self.assertIn("first failure", evidence["checks"][0]["stderr"])
        self.assertEqual(evidence["human_feedback"], "Preserve compatibility")
        self.assertIn("CodeReviewAssessed", evidence["assessments"])
