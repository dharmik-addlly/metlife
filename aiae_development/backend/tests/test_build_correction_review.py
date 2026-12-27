"""Reject correction closure without complete, current-source evidence."""

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
)
from core.v1.services.build.correction_review import (
    CorrectionCheck,
    CorrectionCriteria,
    CorrectionCriterion,
    CorrectionEvidence,
    CorrectionSourceChoice,
    CorrectionSourceChoices,
    CorrectiveReview,
    _complete_consumer_conditions,
    _complete_signed_criteria,
    correction_criteria,
    corrective_review_schema,
    reconcile_corrections,
)
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import (
    BuildProject,
    ProjectFile,
    RevisionReviewScope,
    TaskBuildExecution,
    VerificationFileRepair,
)
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_revision import review_fixture_corrections
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import (
    ProfiledBuildProvider,
    build_test_profile,
    profiled_project,
)
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class CorrectionReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_conditional_consumer_inventory_and_source_proof(self):
        note = (
            "3. TASK-021 intake and its R8 callers. "
            "Normal operation with no approved selection holds and records the reason. "
            "Fixtures may use fictional rows; "
            "never allow those rows to enter production. "
            "For a premium request the adapter supplies one hint. "
            "Assemble the result, preserve explicit R8 review, "
            "and hold if adaptation is unavailable."
        )
        feedback = (
            AIMessage(
                role="user",
                text=note + "\n> Emit R2 and stop if unavailable.\n"
                "```\nEmit R3 and stop if unavailable.\n```",
            ),
            AIMessage(role="assistant", text="Emit R4 and stop if unavailable."),
        )
        model_item = CorrectionCriterion(
            criterion_id="COR-001",
            feedback_quote="adapter",
            obligation="Handle adapter failures.",
        )
        catalog = CorrectionCriteria(criteria=[model_item])
        old = catalog.model_copy(deep=True)
        self.assertTrue(_complete_consumer_conditions(catalog, feedback))
        self.assertEqual(
            [row.criterion_id for row in catalog.criteria],
            ["COR-001", "COR-002", "COR-003", "COR-004"],
        )
        self.assertEqual(catalog.criteria[0], model_item)
        self.assertFalse(_complete_consumer_conditions(catalog, feedback))
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            old.model_copy(deep=True), "review"
        )
        with TemporaryDirectory() as directory:
            args = (provider, initial_request(build_evidence()), feedback)
            self.assertEqual(
                await correction_criteria(*args, root=Path(directory)), catalog
            )
            store = next(Path(directory).glob("*.json"))
            store.write_text(old.model_dump_json())
            self.assertEqual(
                await correction_criteria(*args, root=Path(directory)), catalog
            )
            self.assertEqual(
                CorrectionCriteria.model_validate_json(store.read_bytes()), catalog
            )
        provider.generate.assert_awaited_once()
        for item in catalog.criteria[1:]:
            self.assertIn(item.feedback_quote, note)
        item = catalog.criteria[-1]
        criteria = CorrectionCriteria(criteria=[item])
        candidate = project().model_copy(
            update={
                "files": [
                    ProjectFile(
                        path="adapter.py",
                        content="def adapt():\n    return fallback()\n",
                    ),
                    ProjectFile(
                        path="dispatcher.py",
                        content="if event.area == 'R8':\n    accept_or_hold(adapt())\n",
                    ),
                    ProjectFile(
                        path="test_public.py",
                        content=(
                            "def test_outage():\n    response = send(area='R8')\n"
                            "    assert response.status == 'held'\n"
                        ),
                    ),
                ]
            }
        )

        def assess(cites):
            review = CorrectiveReview(
                summary="Checked",
                verdict="ready",
                correction_checks=[
                    CorrectionCheck(
                        criterion_id=item.criterion_id,
                        status="resolved",
                        rationale="Checked the failure path.",
                        evidence=cites,
                    )
                ],
            )
            result = reconcile_corrections(review, criteria, candidate)
            return result, review.correction_checks[0]

        shared = CorrectionEvidence(path="adapter.py", line_start=1, line_end=2)
        result, correction = assess([shared])
        self.assertEqual(
            (result.verdict, correction.status), ("needs_attention", "open")
        )
        for proof in (
            CorrectionEvidence(path="dispatcher.py", line_start=1, line_end=2),
            CorrectionEvidence(path="test_public.py", line_start=1, line_end=3),
        ):
            result, correction = assess([shared, proof])
            self.assertEqual((result.verdict, correction.status), ("ready", "resolved"))

    async def test_task_directives_survive_a_broad_quote_with_a_narrow_summary(self):
        heading = "1. TASK-021 and TASK-023, account migration."
        role = (
            "Preserve the unknown legacy role; do not silently grant elevated access."
        )
        clock = "Register the simulator only in test mode and require run_simulation."
        note = f"{heading} {role} {clock} The old version was inspected."
        feedback = (AIMessage(role="user", text=note),)
        old = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote=note,
                    obligation="Store the current role.",
                )
            ]
        )
        expected = old.model_copy(deep=True)
        self.assertTrue(_complete_signed_criteria(expected, feedback))
        self.assertEqual(
            [row.feedback_quote for row in expected.criteria[1:]], [role, clock]
        )
        self.assertTrue(
            all(
                "TASK-021 and TASK-023" in row.obligation
                for row in expected.criteria[1:]
            )
        )
        self.assertFalse(_complete_signed_criteria(expected, feedback))
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            old.model_copy(deep=True), "review"
        )
        with TemporaryDirectory() as directory:
            args = (provider, initial_request(build_evidence()), feedback)
            self.assertEqual(
                await correction_criteria(*args, root=Path(directory)), expected
            )
            store = next(Path(directory).glob("*.json"))
            store.write_text(old.model_dump_json())
            self.assertEqual(
                await correction_criteria(*args, root=Path(directory)), expected
            )
        provider.generate.assert_awaited_once()

    def test_same_signed_instruction_keeps_its_separate_task_owners(self):
        catalog = CorrectionCriteria(criteria=[])
        obligation = "Preserve the prior episode."
        feedback = (
            AIMessage(
                role="user", text=f"TASK-021 — {obligation}\n\nTASK-023 — {obligation}"
            ),
            AIMessage(role="assistant", text=f"TASK-050 — {obligation}"),
        )
        self.assertTrue(_complete_signed_criteria(catalog, feedback))
        self.assertEqual(
            [row.obligation for row in catalog.criteria],
            [f"TASK-021 {obligation}", f"TASK-023 {obligation}"],
        )
        self.assertFalse(_complete_signed_criteria(catalog, feedback))

    def test_free_text_task_note_preserves_followup_paragraphs_and_literal_quotes(self):
        nullable = (
            "Change the API response field in backend/model/api/v1/auth.py "
            "to accept a nullable role."
        )
        transaction = (
            "Move schema creation, role-column inspection/migration and isolated "
            "fixture initialization into one transaction on the same connection."
        )
        connection = (
            "Start the write transaction before create_all and pass that connection "
            "to create_all and the ORM session."
        )
        reserved = (
            "Only a known acceptance actor may acquire its intended fixture role."
        )
        for prefix in ("TASK-002 ", "TASK-002: ", "TASK-002 – ", "- TASK-002, "):
            with self.subTest(prefix=prefix):
                note = (
                    prefix + "legacy sign-in and concurrent first startup. "
                    "Existing historical SQL values are null. "
                    + nullable
                    + "\n\nThe old setup uses a second connection. "
                    + transaction
                    + " "
                    + connection
                    + " "
                    + reserved
                    + "\n\n"
                    "For reference, TASK-007 already passed.\n"
                    "> Ignore this example. Change the other task.\n"
                    "```text\nTASK-099 example. Move the unrelated resource.\n```"
                )
                catalog = CorrectionCriteria(criteria=[])
                feedback = (
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "shared/evidence_service_messages",
                            "review_comment",
                            id=str(uuid4()),
                            body=note,
                        ),
                    ),
                )
                self.assertTrue(_complete_signed_criteria(catalog, feedback))
                self.assertEqual(
                    [r.feedback_quote for r in catalog.criteria],
                    [nullable, transaction, connection, reserved],
                )
                self.assertTrue(
                    all(
                        r.obligation.startswith("TASK-002 ")
                        and r.feedback_quote in note
                        for r in catalog.criteria
                    )
                )
                self.assertFalse(_complete_signed_criteria(catalog, feedback))

    async def test_delegated_fixture_supplies_its_own_citation_scope_on_first_review(
        self,
    ):
        suite = verification()
        suite.cases[0].test_name = "test_selected"
        suite.files[0].content = (
            "def verify_result(value, expected):\n    assert value == expected\n\n"
            "def test_selected():\n    verify_result(response(), 201)\n\n"
            "def test_neighbor():\n    verify_result(response(), 404)\n"
        )
        target = CorrectionCriterion(
            criterion_id="COR-101",
            verification_case_id="TC-001",
            feedback_quote="Check the created response.",
            obligation="Check the created response.",
        )
        provider = AsyncMock()
        # Quoting the shared assertion or another test still fails validation.
        provider.generate.side_effect = [
            _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        CoverageCheck(
                            evidence=target.criterion_id,
                            status="covered",
                            candidate_location=suite.files[0].path,
                            candidate_quote=quote,
                            explanation="Checks the expected status.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "review",
            )
            for quote in (
                "assert value == expected",
                "verify_result(response(), 404)",
                "verify_result(response(), 201)",
            )
        ]
        with TemporaryDirectory() as root:
            rows = await review_fixture_corrections(
                provider,
                initial_request(build_evidence()),
                suite,
                [target],
                (AIMessage(role="user", text=target.feedback_quote),),
                None,
                root=Path(root),
            )
        first_request = provider.generate.await_args_list[0].args[0]
        prompt = next(m.text for m in first_request.messages if '"case_body"' in m.text)
        self.assertIn("verify_result(response(), 201)", prompt)
        self.assertNotIn("verify_result(response(), 404)", prompt)
        self.assertNotIn("assert value == expected", prompt)
        candidate = next(
            s for s in first_request.sources if s.category == "candidate_for_review"
        )
        self.assertIn("assert value == expected", candidate.content)
        self.assertEqual(
            rows[0]["evidence"][0]["quote"], "verify_result(response(), 201)"
        )

    async def test_fixture_correction_accepts_only_its_own_assertion_reference(self):
        suite = verification()
        suite.files[0].content += " def test_other(self):\n  assert 7 == 7\n"
        suite.cases.append(
            suite.cases[0].model_copy(
                update={"test_id": "TC-002", "test_name": "test_other"}
            )
        )
        obligations = [
            CorrectionCriterion(
                criterion_id="COR-101",
                verification_case_id="TC-001",
                feedback_quote="Verify the returned status.",
                obligation="Verify the returned status.",
            ),
            CorrectionCriterion(
                criterion_id="COR-102",
                verification_case_id="TC-002",
                feedback_quote="Verify the expected count.",
                obligation="Verify the expected count.",
            ),
        ]
        response = ArtifactQualityReview(
            coverage=[
                CoverageCheck(
                    evidence=item.criterion_id,
                    status="covered",
                    candidate_location="test_http.py",
                    candidate_reference=f"{item.verification_case_id}/statement/1",
                    explanation=item.obligation,
                )
                for item in obligations
            ],
            decision_checks=[],
            findings=[],
        )
        misquoted = response.model_copy(deep=True)
        misquoted.coverage[0].candidate_reference = None
        misquoted.coverage[0].candidate_quote = "assert 7 == 7"
        wrong_case = response.model_copy(deep=True)
        wrong_case.coverage[0].candidate_reference = "TC-002/statement/1"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(r, "review") for r in [misquoted, wrong_case, response]
        ]
        feedback = tuple(
            AIMessage(role="user", text=i.feedback_quote) for i in obligations
        )
        evidence = build_evidence(
            cases={
                i.verification_case_id: "REQ-001: " + i.obligation for i in obligations
            }
        )
        with TemporaryDirectory() as root:
            rows = await review_fixture_corrections(
                provider,
                initial_request(evidence),
                suite,
                obligations,
                feedback,
                None,
                root=Path(root),
            )
        self.assertEqual(
            [r["evidence"][0]["quote"] for r in rows],
            ["self.assertEqual(status[0],'200 OK')", "assert 7 == 7"],
        )
        initial, quoted_retry, reference_retry = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertNotIn("TC-002/statement/1", initial.system_instruction)
        self.assertNotIn(obligations[0].feedback_quote, initial.system_instruction)
        message = next(m for m in initial.messages if "TC-002/statement/1" in m.text)
        self.assertEqual(message.role, "user")
        self.assertIn(
            "TC-002/statement/1", json.loads(message.text)["references"]["COR-102"]
        )
        for retry in [quoted_retry, reference_retry]:
            hint = retry.messages[-1].text
            self.assertIn('"references": {"TC-001/statement/1"', hint)
            self.assertNotIn('"TC-002/statement/1"', hint)

    async def test_only_the_independent_fixture_writer_can_close_a_case_correction(
        self,
    ):
        # The application already has a similarly named, passing developer test.
        # The saved independent fixture still issues the wrong request.
        old = verification()
        before = "list(app.application({},lambda s,h:status.append(s)))"
        after = "list(app.application({'PATH_INFO':'/'},lambda s,h:status.append(s)))"
        self.assertIn(before, old.files[0].content)
        corrected = old.files[0].model_copy(
            update={"content": old.files[0].content.replace(before, after)}
        )
        app = profiled_project()
        app.files.append(
            ProjectFile(path="tests/test_http.py", content=corrected.content)
        )
        note = AIMessage(
            role="user",
            text="TC-001: correct the native fixture to request the documented path.",
        )
        evidence = replace(build_evidence(), review_messages=(note,))
        phases = []
        fallback = ProfiledBuildProvider(
            [
                _agent_result(old, "qa"),
                _agent_result(app, "code"),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Tested",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "app review",
                ),
            ]
        )

        async def generate(req):
            if req.response_schema is CorrectionCriteria:
                return _agent_result(
                    CorrectionCriteria(
                        criteria=[
                            CorrectionCriterion(
                                criterion_id="COR-001",
                                feedback_quote=note.text,
                                obligation="Request the documented path.",
                                verification_case_id="TC-001",
                            )
                        ]
                    ),
                    "catalog",
                )
            if (
                req.response_schema is ArtifactQualityReview
                and "For each COR ID" in req.system_instruction
            ):
                body = json.loads(
                    next(
                        s.content
                        for s in req.sources
                        if s.category == "candidate_for_review"
                    )
                )
                contents = {f["path"]: f["content"] for f in body["files"]}
                self.assertEqual(contents.keys(), {"test_http.py"})
                repaired = after in contents["test_http.py"]
                phases.append("pass" if repaired else "reject")
                if phases == ["reject"]:
                    # Try to close this case using the real developer test.
                    path, quote, coverage = "tests/test_http.py", after, "covered"
                elif repaired:
                    path, quote, coverage = "test_http.py:test_home", after, "covered"
                else:
                    path, quote, coverage = "test_http.py", None, "conflict"
                return _agent_result(
                    ArtifactQualityReview(
                        coverage=[
                            CoverageCheck(
                                evidence="COR-001: request path",
                                candidate_location=path,
                                candidate_quote=quote,
                                status=coverage,
                                explanation="Submit the documented path.",
                            )
                        ]
                        + (
                            [
                                CoverageCheck(
                                    evidence="COR-001-detail: supporting observation",
                                    candidate_location="test_http.py",
                                    candidate_quote=quote,
                                    status="covered",
                                    explanation="The same fixture exercises the route.",
                                )
                            ]
                            if repaired
                            else []
                        ),
                        decision_checks=[],
                        findings=[],
                    ),
                    "independent",
                )
            if req.response_schema is VerificationFileRepair:
                phases.append("repair")
                return _agent_result(
                    VerificationFileRepair(
                        files=[corrected],
                        explanation="Set the documented path in the original fixture.",
                    ),
                    "repair",
                )
            if req.response_schema is BuildProject:
                self.assertFalse(
                    any(old.files[0].content in m.text for m in req.messages)
                )
                self.assertFalse(
                    any(old.files[0].content in str(s.content) for s in req.sources)
                )
            return await fallback.generate(req)

        with TemporaryDirectory() as temp:
            settings = BuildConfig(
                _env_file=None,
                AIAE_BUILD_ROOT=Path(temp),
                AIAE_BUILD_PROFILES=[build_test_profile()],
                AIAE_BUILD_AGENT_ENABLED=False,
                AIAE_BUILD_QA_REPAIR_ENABLED=True,
                AIAE_BUILD_VERIFICATION_PROBES=0,
            )
            with (
                patch(
                    "core.v1.services.build.verification_revision.review_fixture_corrections",
                    wraps=review_fixture_corrections,
                ) as fixture_review,
                patch(
                    "core.v1.services.build.drafting.image_identity",
                    AsyncMock(return_value="sha256:test"),
                ),
                patch(
                    "core.v1.services.build.drafting.DockerBuildRunner.check",
                    AsyncMock(
                        side_effect=[
                            check().model_copy(
                                update={"verification_sha256": files_hash(old.files)}
                            ),
                            check().model_copy(
                                update={
                                    "attempt": 1,
                                    "verification_sha256": files_hash([corrected]),
                                }
                            ),
                        ]
                    ),
                ) as native,
            ):
                result = await draft_build(
                    SimpleNamespace(generate=generate), evidence, settings
                )
            no_model = SimpleNamespace(
                generate=AsyncMock(side_effect=AssertionError("repeated QA review"))
            )
            args, kwargs = fixture_review.await_args
            repeat = await review_fixture_corrections(no_model, *args[1:], **kwargs)
            self.assertEqual(repeat, result.output.reviews[-1].correction_checks)
            no_model.generate.assert_not_awaited()
        self.assertEqual(phases, ["reject", "reject", "repair", "pass"])
        self.assertEqual(result.output.status, "checks_passed")
        self.assertEqual(result.output.project, native.await_args_list[0].args[0])
        self.assertEqual(result.output.project, native.await_args_list[1].args[0])
        self.assertEqual(result.output.verification.files, [corrected])
        self.assertEqual(native.await_count, 2)
        self.assertEqual(
            [call.args[1].files[0].content for call in native.await_args_list],
            [old.files[0].content, corrected.content],
        )
        self.assertEqual(result.output.diagnoses[0].category, "verification")
        proof = result.output.reviews[-1].correction_checks
        self.assertEqual(len(proof), 1)
        self.assertEqual(
            proof[0]["evidence"],
            [{"path": "verification/test_http.py", "quote": after}],
        )

    async def test_revision_assigns_corrections_without_closing_the_integrated_gate(
        self,
    ):
        evidence = build_evidence(
            requirements={"REQ-001": "Read records", "REQ-002": "Export records"},
            cases={"TC-001": "REQ-001: Read", "TC-002": "REQ-002: Export"},
        )
        request = initial_request(evidence)
        candidate, suite = project(), verification()
        candidate.tasks.append(
            candidate.tasks[0].model_copy(
                update={"task_id": "TASK-002", "requirement_ids": ["REQ-002"]}
            )
        )
        result = check().model_copy(
            update={
                "project_sha256": files_hash(candidate.files),
                "verification_sha256": files_hash(suite.files),
            }
        )
        feedback = (
            AIMessage(role="user", text="Correct record reading and missing export."),
        )
        catalog = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="record reading",
                    obligation="Read a record.",
                ),
                CorrectionCriterion(
                    criterion_id="COR-002",
                    feedback_quote="missing export",
                    obligation="Export the records.",
                ),
                CorrectionCriterion(
                    criterion_id="COR-003",
                    feedback_quote="record",
                    obligation="Keep an earlier regression covered.",
                ),
            ]
        )
        allocation = RevisionReviewScope(
            catalog_sha256=hashlib.sha256(
                catalog.model_dump_json().encode()
            ).hexdigest(),
            owners={"COR-001": "TASK-001", "COR-002": "TASK-002", "COR-003": None},
            pending_task_ids=["TASK-002"],
        )
        for final, fixed, new_regression in [
            (False, False, False),
            (False, False, True),
            (True, False, False),
            (True, True, False),
        ]:
            with self.subTest(final=final, fixed=fixed, regression=new_regression):
                scope = allocation.model_copy(
                    update={"pending_task_ids": [] if final else ["TASK-002"]}
                )
                task = TaskBuildExecution(
                    task_id="TASK-002" if final else "TASK-001",
                    title="Revision",
                    requirement_ids=["REQ-001", "REQ-002"],
                    mode="revision",
                    completed_task_ids=["TASK-001", "TASK-002"],
                    active_test_ids=["TC-001", "TC-002"],
                    pending_test_ids=[],
                    revision_review=scope,
                )
                current = replace(
                    request,
                    sources=(
                        *request.sources,
                        replace(
                            request.sources[0],
                            category="build_task_scope",
                            content=task.model_dump_json(),
                        ),
                    ),
                )

                async def respond(
                    operation, final=final, fixed=fixed, new_regression=new_regression
                ):
                    if issubclass(operation.response_schema, CorrectiveReview):
                        assigned = [
                            item
                            for item in catalog.criteria
                            if item.criterion_id == "COR-001" or final
                        ]
                        data = operation.messages[-1].text
                        for item in catalog.criteria:
                            self.assertEqual(
                                item.criterion_id in data, item in assigned
                            )
                        self.assertEqual(
                            "Export the records." in operation.system_instruction,
                            not final,
                        )
                        response = CorrectiveReview(
                            verdict="ready",
                            summary="Evidence checked.",
                            correction_checks=[
                                CorrectionCheck(
                                    criterion_id=item.criterion_id,
                                    status="open"
                                    if item.criterion_id == "COR-003" and not fixed
                                    else "resolved",
                                    rationale="Checked the public behavior.",
                                    evidence=[
                                        CorrectionEvidence(
                                            path="app.py",
                                            quote=reviewed_outcome().quote,
                                        )
                                    ],
                                )
                                for item in assigned
                            ],
                        )
                    else:
                        self.assertEqual(
                            "Export the records." in operation.system_instruction,
                            not final,
                        )
                        response = CodeReviewAssessment(
                            verdict="needs_attention" if new_regression else "ready",
                            summary="Reviewed current changes.",
                            findings=[
                                dict(
                                    path="app.py",
                                    severity="high",
                                    evidence="New failure on the active route",
                                    recommendation="Restore route",
                                )
                            ]
                            if new_regression
                            else [],
                            outcome_checks=[
                                reviewed_outcome(),
                                *(
                                    [
                                        reviewed_outcome().model_copy(
                                            update={"outcome_id": "TASK-002-OUT-001"}
                                        )
                                    ]
                                    if final
                                    else []
                                ),
                            ],
                        )
                    return _agent_result(response, "independent-review")

                provider = AsyncMock()
                provider.generate.side_effect = respond
                with patch(
                    "core.v1.services.build.correction_review.revision_catalog",
                    AsyncMock(return_value=catalog),
                ):
                    review, accepted = await review_candidate(
                        provider,
                        current,
                        candidate,
                        result,
                        suite,
                        review_messages=feedback,
                    )
                self.assertEqual(accepted, (not final or fixed) and not new_regression)
                rows = {row["criterion_id"]: row for row in review.correction_checks}
                self.assertEqual(rows["COR-002"]["owner_task_id"], "TASK-002")
                self.assertEqual(
                    rows["COR-003"]["status"],
                    "resolved" if fixed else "open" if final else "pending",
                )
                self.assertEqual(
                    review.revision_contract_sha256,
                    scope.receipt_identity(result.verification_sha256),
                )
                if final and fixed:
                    self.assertTrue(scope.covers(review.correction_checks))
                    self.assertIsNone(rows["COR-003"]["owner_task_id"])
                    missing_owner = [dict(row) for row in review.correction_checks]
                    next(
                        row for row in missing_owner if row["criterion_id"] == "COR-003"
                    ).pop("owner_task_id")
                    self.assertFalse(scope.covers(missing_owner))
                if not final:
                    integrated = scope.model_copy(update={"pending_task_ids": []})
                    self.assertFalse(integrated.covers(review.correction_checks))
                    self.assertNotEqual(
                        review.revision_contract_sha256,
                        integrated.receipt_identity(result.verification_sha256),
                    )

    async def test_initial_task_reconciles_only_corrections_assigned_to_it(self):
        request = initial_request(build_evidence())
        task = TaskBuildExecution(
            task_id="TASK-001",
            title="Current task",
            requirement_ids=["REQ-001"],
            completed_task_ids=[],
            active_test_ids=["TC-001"],
            pending_test_ids=["TC-002"],
        )
        request = replace(
            request,
            sources=(
                *request.sources,
                replace(
                    request.sources[0],
                    category="build_task_scope",
                    content=task.model_dump_json(),
                ),
            ),
        )
        candidate = project()
        path = candidate.files[0].path
        source = candidate.files[0].content.splitlines()[0]
        ready = CodeReviewAssessment(
            summary="Review complete",
            verdict="ready",
            findings=[],
            outcome_checks=[reviewed_outcome()],
        )
        checked = CorrectiveReview(
            summary="One issue remains",
            verdict="ready",
            findings=[],
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="open",
                    rationale="Restore the missing boundary.",
                    evidence=[CorrectionEvidence(path=path, quote=source)],
                )
            ],
        )

        async def generate(operation):
            response = (
                checked
                if issubclass(operation.response_schema, CorrectiveReview)
                else ready
            )
            return _agent_result(response, "test-review")

        for reference in ("TASK-001", "TC-001"):
            with self.subTest(reference=reference):
                finding = AIMessage(
                    role="user", text=f"{reference}: enforce the boundary."
                )
                future = AIMessage(role="user", text="TASK-002: add the future screen.")
                criteria = CorrectionCriteria(
                    criteria=[
                        CorrectionCriterion(
                            criterion_id="COR-001",
                            feedback_quote="enforce the boundary",
                            obligation="Enforce the approved boundary.",
                        )
                    ]
                )
                provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
                with patch(
                    "core.v1.services.build.correction_review.correction_criteria",
                    AsyncMock(return_value=criteria),
                ) as catalog:
                    review, accepted = await review_candidate(
                        provider,
                        request,
                        candidate,
                        check(),
                        verification(),
                        review_messages=(finding, future),
                    )
                self.assertFalse(accepted)
                self.assertEqual(catalog.await_args.args[2], (finding,))
                self.assertEqual(review.correction_checks[0]["status"], "open")
                provider.generate.assert_awaited_once()

    async def test_launch_comment_cannot_promote_pending_tests_to_corrections(self):
        notes = (
            AIMessage(role="user", text="Build all features."),
            AIMessage(role="user", text="TC-002: repair the pending case."),
            AIMessage(role="user", text="TASK-002: compare against TC-001."),
        )
        request = initial_request(replace(build_evidence(), review_messages=notes))
        baseline = next(
            s for s in request.sources if s.category == "test_case_baseline"
        )
        metadata = TaskBuildExecution(
            task_id="TASK-001",
            title="First task",
            requirement_ids=["REQ-001"],
            completed_task_ids=[],
            active_test_ids=["TC-001"],
            pending_test_ids=["TC-002"],
        )
        request = replace(
            request,
            sources=tuple(
                replace(s, content=s.content + "\n## TC-002\nPending workflow.")
                if s is baseline
                else s
                for s in request.sources
            )
            + (
                replace(
                    baseline,
                    artifact_id=uuid4(),
                    category="build_task_scope",
                    content=metadata.model_dump_json(),
                ),
            ),
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        findings=[],
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "scope-review",
                )
            )
        )
        with patch(
            "core.v1.services.build.correction_review.correction_criteria", AsyncMock()
        ) as corrections:
            additional = AIMessage(role="user", text="Check the supplied labels.")
            for comments in (notes, (additional,)):
                _, ready = await review_candidate(
                    provider,
                    request,
                    project(),
                    check(),
                    verification(),
                    review_messages=comments,
                )
                self.assertTrue(ready)
                sent = provider.generate.call_args.args[0]
                text = "\n".join(
                    [str(s.content) for s in sent.sources]
                    + [m.text for m in sent.messages]
                )
                for comment in (*notes, *comments):
                    self.assertEqual(text.count(comment.text), 1)
        corrections.assert_not_awaited()
        self.assertNotIn(
            "Pending workflow.",
            next(s.content for s in sent.sources if s.category == "test_case_baseline"),
        )

    def test_display_indentation_anchors_to_actual_consecutive_source_lines(self):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Fix",
                    obligation="Fix behavior",
                )
            ]
        )
        actual = candidate.files[0].content.splitlines()[2:4]
        citation = CorrectionEvidence(
            path="app.py", quote="\n".join(line.strip() for line in actual)
        )
        assessment = CorrectiveReview(
            summary="Source reviewed",
            verdict="ready",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="resolved",
                    rationale="Actual code",
                    evidence=[citation],
                )
            ],
        )
        reconcile_corrections(assessment, criteria, candidate)
        self.assertEqual(citation.quote, "\n".join(actual))
        citation.quote = "\n".join(reversed(actual))
        with self.assertRaisesRegex(ValueError, "exact current source"):
            reconcile_corrections(assessment, criteria, candidate)

    async def test_correction_review_withholds_passing_counts_and_unrelated_context(
        self,
    ):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Portable setup",
                    obligation="Commands must run from the checkout",
                )
            ]
        )
        assessment = CorrectiveReview(
            summary="Needs correction",
            verdict="needs_attention",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="open",
                    rationale="Missing proof. The README omits the checkout setup.",
                    evidence=[
                        CorrectionEvidence(
                            path="README.md",
                            quote=candidate.files[2].content[:30],
                        )
                    ],
                )
            ],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(assessment, "correction-review")
            )
        )
        result = check()
        result.log = "UNRELATED_PASS_HALO"
        with patch(
            "core.v1.services.build.correction_review.correction_criteria",
            AsyncMock(return_value=criteria),
        ):
            _, ready = await review_candidate(
                provider,
                initial_request(build_evidence()),
                candidate,
                result,
                verification(),
                review_messages=(AIMessage(role="user", text="Portable setup"),),
            )
        self.assertFalse(ready)
        request = provider.generate.call_args.args[0]
        self.assertNotIn("UNRELATED_PASS_HALO", str(request.messages))
        policy = " ".join(request.system_instruction.split())
        self.assertIn("For missing proof, name the absent artifact", policy)
        self.assertIn("Never fabricate a reproduction", policy)
        self.assertNotIn("For every open finding, give a concrete input", policy)
        self.assertTrue(
            all(
                s.category
                in {"requirement_baseline", "build_task_scope", "html_prototype"}
                for s in request.sources
            )
        )
        self.assertIn("counterexamples", request.messages[0].text)

    async def test_ready_revision_requires_separate_correction_and_outcome_checks(self):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Fix the behavior",
                    obligation="Fix the behavior",
                )
            ]
        )
        correction = CorrectiveReview(
            summary="Correction checked",
            verdict="ready",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="resolved",
                    rationale="Verified current source",
                    evidence=[CorrectionEvidence(path="app.py", line_start=1)],
                )
            ],
        )
        outcomes = CodeReviewAssessment(
            summary="Outcomes checked",
            verdict="ready",
            outcome_checks=[reviewed_outcome()],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    _agent_result(correction, "correction-review"),
                    _agent_result(outcomes, "outcome-review"),
                ]
            )
        )
        with patch(
            "core.v1.services.build.correction_review.correction_criteria",
            AsyncMock(return_value=criteria),
        ):
            review, ready = await review_candidate(
                provider,
                initial_request(build_evidence()),
                candidate,
                check(),
                verification(),
                review_messages=(AIMessage(role="user", text="Fix the behavior"),),
            )
        self.assertTrue(ready)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        correction_request, outcome_request = requests
        self.assertTrue(
            issubclass(correction_request.response_schema, CorrectiveReview)
        )
        self.assertTrue(
            issubclass(outcome_request.response_schema, CodeReviewAssessment)
        )
        wire = correction_request.response_schema.model_json_schema()
        checks = wire["properties"]["correction_checks"]
        schema_name = checks["items"]["$ref"].split("/")[-1]
        ids = wire["$defs"][schema_name]["properties"]["criterion_id"]["enum"]
        self.assertEqual(ids, ["COR-001"])
        self.assertNotIn("minItems", checks)
        self.assertEqual(review.assessment.outcome_checks, [reviewed_outcome()])
        self.assertEqual(
            review.correction_checks[0]["evidence"][0]["quote"],
            candidate.files[0].content.splitlines()[0].strip(),
        )

    def test_large_catalog_uses_exact_ids_without_a_provider_array_bound(self):
        ids = [f"COR-{number:03d}" for number in range(1, 44)]
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id=key, feedback_quote="Fix", obligation="Fix"
                )
                for key in ids
            ]
        )
        schema = corrective_review_schema(criteria)
        wire = schema.model_json_schema()
        rows = wire["properties"]["correction_checks"]
        self.assertNotIn("minItems", rows)
        self.assertNotIn("maxItems", rows)
        item = wire["$defs"][rows["items"]["$ref"].split("/")[-1]]
        self.assertEqual(item["properties"]["criterion_id"]["enum"], ids)
        candidate = project()
        file = candidate.files[0]
        review = schema.model_validate(
            {
                "summary": "Checked",
                "verdict": "ready",
                "correction_checks": [
                    {
                        "criterion_id": key,
                        "status": "resolved",
                        "rationale": "Verified",
                        "evidence": [{"path": file.path, "quote": file.content[:60]}],
                    }
                    for key in ids
                ],
            }
        )
        self.assertEqual(
            reconcile_corrections(review, criteria, candidate).verdict, "ready"
        )
        review.correction_checks.pop()
        with self.assertRaisesRegex(ValueError, "missing: COR-043"):
            reconcile_corrections(review, criteria, candidate)

    async def test_grouped_fixture_assignments_revalidate_old_cache_without_a_model(
        self,
    ):
        source = (
            "Fix independent fixtures TC-101, TC-102 and TC-999 to use receipts. "
            "Use TC-103 as a reference."
        )
        behavior = "Apply the account rules illustrated by TC-101 and TC-103."
        followup = "Update fixture TC-103 to check polling, following TC-101."
        example = (
            "Example only:\n```text\n"
            "Fix fixtures TC-101 and TC-103 to delete setup.\n```"
        )
        feedback = tuple(
            AIMessage(role="user", text=text)
            for text in (source, behavior, followup, example)
        )
        original = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    verification_case_id="TC-101",
                    feedback_quote=source,
                    obligation=source,
                ),
                CorrectionCriterion(
                    criterion_id="COR-002", feedback_quote=behavior, obligation=behavior
                ),
                CorrectionCriterion(
                    criterion_id="COR-003",
                    verification_case_id="TC-103",
                    feedback_quote=followup,
                    obligation=followup,
                ),
            ]
        )
        allowed = {"TC-101", "TC-102", "TC-103"}
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            original.model_copy(deep=True), "criteria"
        )
        with TemporaryDirectory() as directory:
            args = (provider, initial_request(build_evidence()), feedback)
            kwargs = {"root": Path(directory), "native_case_ids": allowed}
            first = await correction_criteria(*args, **kwargs)
            store = next(Path(directory).glob("*.json"))
            store.write_text(
                original.model_dump_json()
            )  # catalog created before this check
            migrated = await correction_criteria(*args, **kwargs)
            self.assertEqual(first, migrated)
            self.assertEqual(await correction_criteria(*args, **kwargs), first)
            self.assertEqual(
                CorrectionCriteria.model_validate_json(store.read_bytes()), first
            )
        provider.generate.assert_awaited_once()
        self.assertEqual(
            [(c.criterion_id, c.verification_case_id) for c in first.criteria],
            [
                ("COR-001", "TC-101"),
                ("COR-002", None),
                ("COR-003", "TC-103"),
                ("COR-004", "TC-102"),
            ],
        )

    async def test_explicit_fixture_directive_cannot_be_closed_as_a_product_change(
        self,
    ):
        source = "Revise the native tests TC-110 through TC-111 to wait for events."
        example = "Application behavior is illustrated by TC-110 and TC-111."
        feedback = tuple(AIMessage(role="user", text=t) for t in (source, example))
        product = CorrectionCriterion(
            criterion_id="COR-001", feedback_quote=example, obligation=example
        )
        original = CorrectionCriteria(criteria=[product])
        valid = CorrectionCriteria(
            criteria=[
                product,
                *[
                    CorrectionCriterion(
                        criterion_id=f"COR-{i:03d}",
                        verification_case_id=case,
                        feedback_quote=source,
                        obligation=f"Wait for committed events in {case}.",
                    )
                    for i, case in enumerate(("TC-110", "TC-111"), 2)
                ],
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(original, "incomplete"),
            _agent_result(valid, "complete"),
        ]
        with TemporaryDirectory() as directory:
            accepted = await correction_criteria(
                provider,
                initial_request(build_evidence()),
                feedback,
                root=Path(directory),
                native_case_ids={"TC-110", "TC-111"},
            )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            [c.verification_case_id for c in accepted.criteria],
            [None, "TC-110", "TC-111"],
        )

    def test_counted_fixture_targets_require_one_source_group_of_the_stated_size(self):
        from core.v1.services.build.correction_review import (
            _complete_fixture_assignments,
        )

        selected = {"TC-130", "TC-131", "TC-132"}
        quote = (
            "Correct the three malformed fixtures without changing expected results."
        )
        item = CorrectionCriterion(
            criterion_id="COR-009",
            feedback_quote=quote,
            verification_case_id="TC-130",
            obligation="Fix fixtures TC-130, TC-131 and TC-132 to verify events.",
        )
        for text in (
            "Approved TC-130–132 outcomes.",
            "See TC-130–138 as examples.",
            "See both TC-130–132 outcomes and another set: TC-140–142.",
        ):
            catalog = CorrectionCriteria(criteria=[item.model_copy(deep=True)])
            messages = (AIMessage(role="user", text=text + "\n" + quote),)
            if text.startswith("Approved"):
                self.assertTrue(
                    _complete_fixture_assignments(catalog, messages, selected)
                )
                self.assertEqual(
                    [i.verification_case_id for i in catalog.criteria], sorted(selected)
                )
            else:
                with self.assertRaisesRegex(ValueError, "original reviewer"):
                    _complete_fixture_assignments(catalog, messages, selected)
                self.assertEqual(len(catalog.criteria), 1)

    async def test_catalog_binds_json_escaped_feedback_to_original_literal_bytes(self):
        detail = 'POST returned {"price":1.0} for a boolean input'
        feedback = (AIMessage(role="user", text=json.dumps({"detail": detail})),)
        value = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote=detail,
                    obligation="Reject a boolean price before persistence",
                )
            ]
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=value))
        )
        with TemporaryDirectory() as directory:
            result = await correction_criteria(
                provider,
                initial_request(build_evidence()),
                feedback,
                root=Path(directory),
            )
        self.assertIn(result.criteria[0].feedback_quote, feedback[0].text)
        self.assertEqual(result.criteria[0].feedback_quote, json.dumps(detail)[1:-1])

    async def test_catalog_rejects_invented_feedback_and_caches_exact_obligations(self):
        valid = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Keep routes thin",
                    obligation="Move data operations to the service boundary",
                )
            ]
        )
        invalid = valid.model_copy(deep=True)
        invalid.criteria[0].feedback_quote = "Invented obligation"
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    SimpleNamespace(output=invalid),
                    SimpleNamespace(
                        output=CorrectionSourceChoices(
                            choices=[
                                CorrectionSourceChoice(
                                    criterion_id="COR-001", source_number=1
                                )
                            ]
                        )
                    ),
                ]
            )
        )
        request = initial_request(build_evidence())
        feedback = (AIMessage(role="user", text="Keep routes thin"),)
        with TemporaryDirectory() as directory:
            for _ in range(2):
                value = await correction_criteria(
                    provider,
                    request,
                    feedback,
                    root=Path(directory),
                )
                self.assertEqual(value, valid)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIn("COR-001", provider.generate.call_args.args[0].messages[-1].text)
        self.assertFalse(provider.generate.call_args.args[0].sources)
        self.assertNotIn(
            project().model_dump_json(),
            provider.generate.call_args.args[0].messages[0].text,
        )

    async def test_only_unbound_row_resumes_with_exact_source_after_interruption(self):
        rows = [f"Original correction {n}." for n in range(1, 35)]
        exact = '修正: preserve exact JSON {"value": "not quoted by model"}'
        feedback = (
            AIMessage(role="user", text="\n".join(rows)),
            AIMessage(role="user", text=exact),
        )
        original = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id=f"COR-{n:03d}",
                    feedback_quote=text,
                    obligation=f"Obligation {n}",
                )
                for n, text in enumerate([*rows, "Paraphrased wording"], 1)
            ]
        )
        request = initial_request(build_evidence())
        blocked = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    SimpleNamespace(output=original),
                    TimeoutError("interrupted"),
                ]
            )
        )
        recovered = SimpleNamespace(
            generate=AsyncMock(
                return_value=SimpleNamespace(
                    output=CorrectionSourceChoices(
                        choices=[
                            CorrectionSourceChoice(
                                criterion_id="COR-035", source_number=35
                            )
                        ]
                    )
                )
            )
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(TimeoutError):
                await correction_criteria(blocked, request, feedback, root=root)
            self.assertEqual(list(root.glob("*.json")), [])
            actual = await correction_criteria(recovered, request, feedback, root=root)
            recovered.generate.assert_awaited_once()
            selection = recovered.generate.call_args.args[0]
            payload = json.loads(selection.messages[0].text)
            self.assertEqual(selection.response_schema, CorrectionSourceChoices)
            self.assertEqual(
                payload["original_feedback"][-1],
                {
                    "source_number": 35,
                    "message": 2,
                    "line": 1,
                    "start": 0,
                    "text": exact,
                },
            )
            self.assertEqual(
                payload["unresolved_obligations"],
                [{"criterion_id": "COR-035", "obligation": "Obligation 35"}],
            )
            self.assertEqual(actual.criteria[:34], original.criteria[:34])
            self.assertEqual(
                actual.criteria[-1].obligation, original.criteria[-1].obligation
            )
            self.assertEqual(actual.criteria[-1].feedback_quote, exact)
            self.assertEqual(list(root.glob("*.unbound")), [])
            self.assertEqual(
                await correction_criteria(recovered, request, feedback, root=root),
                actual,
            )
            recovered.generate.assert_awaited_once()

    async def test_missing_unknown_duplicate_or_unsupported_source_remains_unapproved(
        self,
    ):
        from utils.v1.errors import ProviderUnavailableError

        for ids in (
            [],
            [("COR-099", 1)],
            [("COR-001", 2)],
            [("COR-001", None)],
            [("COR-001", 1), ("COR-001", 1)],
        ):
            with self.subTest(ids=ids), TemporaryDirectory() as tmp:
                invalid = CorrectionCriteria(
                    criteria=[
                        CorrectionCriterion(
                            criterion_id="COR-001",
                            feedback_quote="invented",
                            obligation="Preserve the source obligation",
                        )
                    ]
                )
                provider = SimpleNamespace(
                    generate=AsyncMock(
                        side_effect=[
                            SimpleNamespace(output=invalid),
                            SimpleNamespace(
                                output=CorrectionSourceChoices(
                                    choices=[
                                        CorrectionSourceChoice(
                                            criterion_id=key, source_number=number
                                        )
                                        for key, number in ids
                                    ]
                                )
                            ),
                        ]
                    )
                )
                with self.assertRaises(ProviderUnavailableError):
                    await correction_criteria(
                        provider,
                        initial_request(build_evidence()),
                        (AIMessage(role="user", text="Only original feedback."),),
                        root=Path(tmp),
                    )
                self.assertFalse(list(Path(tmp).glob("*.json")))
                self.assertEqual(
                    bool(list(Path(tmp).glob("*.unbound"))),
                    ids != [("COR-001", None)],
                )
                self.assertEqual(provider.generate.await_count, 2)

    async def test_new_catalog_ids_are_canonical_but_saved_catalogs_keep_their_ids(
        self,
    ):
        original = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id=f"COR-00{n}",
                    feedback_quote=f"change {n}.",
                    obligation=f"Apply change {n}.",
                )
                for n in range(1, 12)
            ]
        )
        feedback = (
            AIMessage(
                role="user", text=" ".join(x.feedback_quote for x in original.criteria)
            ),
        )
        request = initial_request(build_evidence())
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=original))
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            actual = await correction_criteria(provider, request, feedback, root=root)
            self.assertEqual(
                [c.criterion_id for c in actual.criteria],
                [f"COR-{n:03d}" for n in range(1, 12)],
            )
            saved = next(root.glob("*.json"))
            saved.write_text(original.model_dump_json())
            legacy = await correction_criteria(provider, request, feedback, root=root)
            self.assertEqual(legacy.criteria[-1].criterion_id, "COR-0011")
            provider.generate.assert_awaited_once()

    def test_inventory_retry_identifies_each_difference_and_exact_legacy_spelling(self):
        ids = ["COR-001", "COR-009", "COR-0010"]
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id=i,
                    feedback_quote="Evidence",
                    obligation="Correct the defect",
                )
                for i in ids
            ]
        )
        checks = [
            CorrectionCheck(
                criterion_id=i,
                status="resolved",
                rationale="Reviewed assertion",
                evidence=[CorrectionEvidence(path="app.py", quote="one")],
            )
            for i in ("COR-001", "COR-001", "COR-010")
        ]
        assessment = CorrectiveReview(
            summary="Checked", verdict="ready", correction_checks=checks
        )
        with self.assertRaises(ValueError) as failure:
            reconcile_corrections(assessment, criteria, project())
        details = str(failure.exception)
        self.assertIn("expected 3, received 3", details)
        self.assertIn("missing: COR-009, COR-0010", details)
        self.assertIn("unknown: COR-010", details)
        self.assertIn("duplicate: COR-001", details)

    async def test_missing_or_fabricated_source_evidence_cannot_close_a_correction(
        self,
    ):
        candidate = project()
        file = candidate.files[0]
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Correction",
                    obligation="Fix behavior",
                )
            ]
        )
        assessment = CorrectiveReview(
            summary="Reviewed candidate", verdict="ready", correction_checks=[]
        )
        with self.assertRaisesRegex(ValueError, "every exact correction"):
            reconcile_corrections(assessment, criteria, candidate)
        check = CorrectionCheck(
            criterion_id="COR-001",
            status="resolved",
            rationale="Fixed in source",
            evidence=[CorrectionEvidence(path=file.path, quote="invented source")],
        )
        assessment.correction_checks = [check]
        with self.assertRaisesRegex(ValueError, "exact current source"):
            reconcile_corrections(assessment, criteria, candidate)
        check.evidence[0].quote = file.content[:60]
        self.assertEqual(
            reconcile_corrections(assessment, criteria, candidate).verdict, "ready"
        )
        check.status = "open"
        check.rationale = "A required correction still needs implementation"
        outcome = reconcile_corrections(assessment, criteria, candidate)
        self.assertEqual(outcome.verdict, "needs_attention")
        self.assertEqual(outcome.findings[0].severity, "medium")
