"""Recover only an explicitly matched source checkpoint after executor upgrades.

Old successful phases never authorize completion; current execution policy must
run again, while edited source and historical diagnostics remain available.
"""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    build_source_references,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
    source_reference_path,
)
from core.v1.services.build.drafting import _recover_build_attempt
from core.v1.services.build.parallel_tasks import merge_project
from core.v1.services.build.runtime_selection import initial_request, profile_hash
from core.v1.services.build.schemas import (
    BuildReview,
    ProjectFile,
    ReadinessAssessment,
    ReadinessDecision,
    VerificationRevision,
)
from core.v1.services.build.validation import (
    executor_identity,
    files_hash,
    validate_files,
)
from core.v1.services.build.verification_generation import (
    verification_checkpoint,
    verification_policy,
)
from model.api.v1.code_change import CodeReviewAssessment
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class BuildCheckpointRecoveryTests(unittest.TestCase):
    def test_restored_assessment_rechecks_a_changed_project_or_verifier(self):
        original, suite = project(), verification()
        receipt = check().model_copy(
            update={
                "project_sha256": files_hash(original.files),
                "verification_sha256": files_hash(suite.files),
            }
        )
        base = BuildCheckpoint(
            workspace_key="c" * 32,
            phase="assessment",
            project=original,
            verification=suite,
            checks=[receipt],
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "current.json"
            save_snapshot(path, base)
            self.assertEqual(recover_checkpoint(path, None), base)
            for name in ("project", "verification"):
                with self.subTest(changed=name):
                    altered = base.model_copy(deep=True)
                    getattr(altered, name).files[0].content += "\n# Edited after check"
                    save_snapshot(path, altered)
                    resumed = recover_checkpoint(path, None)
                    self.assertEqual(resumed.phase, "checks")
                    self.assertTrue(resumed.requires_fresh_check)
                    self.assertEqual(resumed.checks, [])
                    self.assertEqual(resumed.project, altered.project)
                    self.assertEqual(resumed.verification, altered.verification)

    def test_only_changed_correction_reviewer_resumes_pending_native_receipt(self):
        request = initial_request(build_evidence())
        source, suite, runtime = project(), verification(), build_test_profile()
        case_ids = {case.test_id for case in suite.cases}
        receipt = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "executor_sha256": executor_identity(),
                "image_id": "sha256:test",
                "runtime_sha256": profile_hash(runtime),
                "executed_test_ids": sorted(case_ids),
            }
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            settings = BuildConfig(_env_file=None, AIAE_BUILD_ROOT=root)
            ref = source_reference_path(root, {"scope": "fixed"})

            def recover(req=request, qa=suite, active=case_ids):
                return _recover_build_attempt(
                    req, runtime, settings, "sha256:test", None, ref, (qa, []), active
                )

            old_path, missing, authority = recover()
            self.assertIsNone(missing)
            old = BuildCheckpoint(
                workspace_key="a" * 32,
                phase="assessment",
                project=source,
                verification=suite,
                checks=[receipt],
                pending_review_sha256=authority,
                verification_policy_sha256=verification_policy(request, suite, runtime),
            )
            save_snapshot(old_path, old)
            save_source_reference(ref, old_path)
            read = Path.read_bytes

            def changed_reviewer(path):
                value = read(path)
                return (
                    value + b"\n# Changed correction schema"
                    if path.name == "correction_review.py"
                    else value
                )

            from core.v1.services.build import validation

            with patch.object(Path, "read_bytes", changed_reviewer):
                self.assertEqual(recover()[0], old_path)
                refreshed = {k: validation._generation_policy(k) for k in (False, True)}
            with patch.object(validation, "_GENERATION_POLICIES", refreshed):
                new_path, resumed, current_authority = recover()
                self.assertNotEqual(new_path, old_path)
                self.assertEqual(current_authority, authority)
                self.assertEqual(resumed, old)
                self.assertEqual(resumed.reviews, [])
                self.assertFalse(old_path.exists())
                self.assertTrue(new_path.is_file())
                self.assertEqual(recover()[1], old)
                # Restore the original interrupted state for independent negatives.
                save_snapshot(old_path, old)
                save_source_reference(ref, old_path)
                new_path.unlink()
                changed_message = AIMessage(
                    role="user", text="New approved instruction"
                )
                self.assertEqual(
                    recover(
                        req=replace(
                            request, messages=(*request.messages, changed_message)
                        )
                    )[1].phase,
                    "coding",
                )
                self.assertEqual(recover(active=set())[1].checks, [])
                changed_suite = suite.model_copy(deep=True)
                changed_suite.files[0].content += "\n# Changed frozen assertion"
                self.assertEqual(recover(qa=changed_suite)[1].checks, [])
                assessed = BuildReview(
                    project_sha256=receipt.project_sha256,
                    attempt=receipt.attempt,
                    assessment=CodeReviewAssessment(
                        verdict="ready",
                        summary="Previously assessed",
                        outcome_checks=[reviewed_outcome()],
                    ),
                )
                bad_receipts = [
                    {"checks": [receipt.model_copy(update={field: value})]}
                    for field, value in (
                        ("exit_code", 1),
                        ("project_sha256", "unmatched"),
                        ("executor_sha256", None),
                        ("verification_sha256", "unmatched"),
                        ("image_id", "changed"),
                        ("runtime_sha256", "changed"),
                    )
                ]
                for update in (
                    {"pending_review_sha256": None},
                    {"requires_fresh_check": True},
                    {"verification_policy_sha256": "other"},
                    {"reviews": [assessed]},
                    *bad_receipts,
                ):
                    with self.subTest(change=tuple(update)):
                        save_snapshot(old_path, old.model_copy(update=update))
                        fresh = recover()[1]
                        self.assertEqual(fresh.phase, "coding")
                        self.assertEqual(fresh.checks, [])
                        self.assertNotEqual(fresh.workspace_key, old.workspace_key)

    def test_preexisting_merged_checkpoint_recovers_all_81_source_files(self):
        base = project()
        base.files.extend(
            ProjectFile(path=f"docs/{n}.md", content=str(n))
            for n in range(79 - len(base.files))
        )
        current, branch = base.model_copy(deep=True), base.model_copy(deep=True)
        current.files.append(ProjectFile(path="docs/current.md", content="current"))
        branch.files.append(
            ProjectFile(path="bin/branch", content="run", executable=True)
        )
        merged = merge_project(base, current, branch, base.tasks[0].task_id)
        validate_files(merged.files)
        self.assertEqual(len(merged.files), 81)
        with TemporaryDirectory() as directory:
            saved = Path(directory) / "checkpoint.json"
            save_snapshot(
                saved, BuildCheckpoint(workspace_key="a" * 32, project=merged)
            )
            # Before the fix the merge wrote this snapshot but resuming failed.
            self.assertEqual(recover_checkpoint(saved, None).project, merged)

    def test_cancellation_recovers_source_after_readiness_explanation_changes(self):
        scope = {"task": "TASK-008", "previous_source": "same-receipted-source"}
        decision = ReadinessDecision(
            decision_id="DEC-1",
            disposition="stakeholder_answer",
            implementation_choice="Apply the recorded rule",
            rationale="First assessment",
            owner_reply_id="reply-one",
            source_artifact_id="approved-design",
            source_quote="Apply the rule",
        )
        before = ReadinessAssessment(decisions=[decision])
        after = ReadinessAssessment(
            decisions=[
                decision.model_copy(
                    update={
                        "rationale": "Same authorized decision, different explanation"
                    }
                )
            ]
        )
        with TemporaryDirectory() as folder:
            root = Path(folder)
            resume = root / "resume" / ("a" * 64 + ".json")
            current = resume.with_name("b" * 64 + ".json")
            old = BuildCheckpoint(
                workspace_key="a" * 32,
                project=project(),
                attempt=4,
                phase="assessment",
                verification=verification(),
            )
            save_snapshot(resume, old)
            legacy = source_reference_path(
                root, {**scope, "readiness": before.model_dump(mode="json")}
            )
            save_source_reference(legacy, resume)
            publish, recover = build_source_references(root, scope, before)
            self.assertEqual(recover, legacy)
            self.assertEqual(
                recover_checkpoint(current, None, recover).project, old.project
            )
            save_source_reference(publish, resume)
            publish_again, recover = build_source_references(root, scope, after)
            self.assertEqual(publish_again, publish)
            restored = recover_checkpoint(current, None, recover)
            self.assertEqual(restored.project, old.project)
            self.assertNotEqual(restored.workspace_key, old.workspace_key)
            self.assertEqual(
                (restored.phase, restored.checks, restored.verification),
                ("coding", [], None),
            )
            for field, value in {
                "implementation_choice": "A different rule",
                "disposition": "deferred",
                "owner_reply_id": "reply-two",
                "source_quote": "A different justification in the approved artifact",
            }.items():
                with self.subTest(field=field):
                    changed = ReadinessAssessment(
                        decisions=[decision.model_copy(update={field: value})]
                    )
                    _, recover = build_source_references(root, scope, changed)
                    self.assertIsNone(recover_checkpoint(current, None, recover))

    def test_upgrade_preserves_source_but_requires_fresh_coding_and_checks(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            old = BuildCheckpoint(
                workspace_key="a" * 32, phase="assessment", project=project()
            )
            save_snapshot(root / "old.json", old)
            recovered = recover_checkpoint(root / "current.json", root / "old.json")
            self.assertEqual(recovered.project, old.project)
            self.assertEqual(recovered.phase, "coding")
            self.assertIn("rerun current developer", recovered.feedback)
            self.assertEqual(
                BuildCheckpoint.model_validate_json(
                    (root / "old.json").read_text()
                ).phase,
                "assessment",
            )
            self.assertIsNone(recover_checkpoint(root / "missing.json", None))

    def test_changed_prompt_reuses_only_the_same_scope_and_keeps_current_qa(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            old_path = root / "resume" / ("a" * 64 + ".json")
            current = old_path.with_name("b" * 64 + ".json")
            old = BuildCheckpoint(
                workspace_key="a" * 32,
                phase="assessment",
                project=project(),
                attempt=2,
                feedback="Implement the superseded diagnosis",
            )
            save_snapshot(old_path, old)
            reference = source_reference_path(
                root, {"approved_input": "first", "task": "TASK-001"}
            )
            save_source_reference(reference, old_path)
            recovered = recover_checkpoint(current, None, reference)
            self.assertEqual(recovered.project, old.project)
            self.assertEqual(recovered.phase, "coding")
            self.assertIsNone(recovered.verification)
            self.assertNotIn(old.feedback, recovered.feedback)
            self.assertEqual(recovered.attempt, 0)
            self.assertNotEqual(recovered.workspace_key, old.workspace_key)
            self.assertEqual(
                BuildCheckpoint.model_validate_json(old_path.read_text()), old
            )
            for identity in (
                {"approved_input": "changed", "task": "TASK-001"},
                {"approved_input": "first", "task": "TASK-002"},
            ):
                self.assertIsNone(
                    recover_checkpoint(
                        current, None, source_reference_path(root, identity)
                    )
                )
            reference.write_text(
                '{"checkpoint_name":"../outside.json","scope_digest":"'
                + reference.stem
                + '"}'
            )
            self.assertIsNone(recover_checkpoint(current, None, reference))

    def test_scoped_checkpoint_keeps_only_a_traceable_qa_descendant_for_new_review(
        self,
    ):
        base = verification()
        saved = base.model_copy(deep=True)
        saved.files[0].content += "\n# Independently revised fixture"
        base_hash = files_hash(base.files)
        saved_hash = files_hash(saved.files)

        def revision(before, after):
            return VerificationRevision(
                previous_sha256=before,
                revised_sha256=after,
                changed_paths=[base.files[0].path],
                explanation="Correct fixture",
            )

        history = [revision("older", base_hash)]
        changes = [
            revision(base_hash, "intermediate"),
            revision("intermediate", saved_hash),
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            reference = source_reference_path(root, {"baseline": "fixed"})
            prior = root / "resume" / ("a" * 64 + ".json")
            current = prior.with_name("b" * 64 + ".json")
            old = BuildCheckpoint(
                workspace_key="a" * 32,
                project=project(),
                phase="assessment",
                verification=saved,
                verification_revisions=history + changes,
                verification_policy_sha256="old-approval",
            )
            save_snapshot(prior, old)
            save_source_reference(reference, prior)

            def recover(baseline=base, revisions=history):
                return recover_checkpoint(
                    current, None, reference, reviewed_qa=(baseline, revisions)
                )

            recovered = recover()
            self.assertEqual(recovered.verification, saved)
            self.assertEqual(recovered.verification_revisions, history + changes)
            self.assertIsNone(recovered.verification_policy_sha256)
            self.assertEqual(recovered.checks, [])
            self.assertNotEqual(recovered.workspace_key, old.workspace_key)
            self.assertIsNone(
                recover(
                    base.model_copy(update={"contract": "changed contract"})
                ).verification
            )
            changed_cases = base.model_copy(deep=True)
            changed_cases.cases[0].test_name = "different_case"
            self.assertIsNone(recover(changed_cases).verification)
            renamed = base.model_copy(deep=True)
            renamed.files[0].path = "another_fixture.py"
            self.assertIsNone(recover(renamed).verification)
            self.assertIsNone(
                recover(revisions=[revision("other", base_hash)]).verification
            )
            for invalid in [
                [revision("unrelated", saved_hash)],
                [
                    revision(base_hash, "intermediate"),
                    revision("unrelated", saved_hash),
                ],
                [revision(base_hash, "other-file-hash")],
                [
                    changes[0],
                    changes[1].model_copy(update={"changed_paths": ["other.py"]}),
                ],
            ]:
                with self.subTest(invalid=invalid):
                    candidate = old.model_copy(
                        update={"verification_revisions": history + invalid}
                    )
                    save_snapshot(prior, candidate)
                    self.assertIsNone(recover().verification)

    def test_command_reclaim_rechecks_its_measured_source_and_revised_fixture(self):
        owner = uuid4()
        request = initial_request(build_evidence())
        source, baseline, runtime = project(), verification(), build_test_profile()
        revised = baseline.model_copy(deep=True)
        revised.files[0].content += "\n# Independently revised setup.\n"
        change = VerificationRevision(
            previous_sha256=files_hash(baseline.files),
            revised_sha256=files_hash(revised.files),
            changed_paths=[revised.files[0].path],
            explanation="Use the configured fixture.",
        )
        measured = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": change.revised_sha256,
            }
        )
        original = BuildCheckpoint(
            workspace_key=uuid4().hex,
            agent_run_id=owner,
            phase="assessment",
            project=source,
            verification=revised,
            verification_revisions=[change],
            checks=[measured],
            verification_policy_sha256="previous-policy",
        )
        with TemporaryDirectory() as folder:
            root = Path(folder)
            config = BuildConfig(_env_file=None, AIAE_BUILD_ROOT=root)
            reference = source_reference_path(
                root,
                {"version": "v1", "command": str(owner), "origin": "approved-head"},
            )

            def lookup(instructions, run_id):
                return _recover_build_attempt(
                    replace(request, system_instruction=instructions),
                    runtime,
                    config,
                    measured.image_id,
                    None,
                    reference,
                    (baseline, []),
                    {"TC-001"},
                    agent_run_id=run_id,
                )

            prior, _, _ = lookup("old policy", owner)
            save_snapshot(prior, original)
            save_source_reference(reference, prior)
            current, state, _ = lookup("updated policy", owner)
            self.assertNotEqual(prior, current)
            self.assertEqual(state.agent_run_id, owner)
            self.assertEqual(
                (state.project, state.verification, state.verification_revisions),
                (source, revised, [change]),
            )
            self.assertEqual(state.phase, "checks")
            self.assertTrue(state.requires_fresh_check)
            self.assertNotEqual(state.workspace_key, original.workspace_key)
            self.assertEqual(
                (state.checks, state.reviews, state.diagnoses), ([], [], [])
            )
            self.assertIsNone(state.verification_policy_sha256)
            self.assertIsNone(state.native_receipt_origin)
            self.assertTrue(prior.exists())
            original.verification_policy_sha256 = verification_policy(
                request, revised, runtime
            )
            save_snapshot(prior, original)
            _, same, _ = lookup("updated policy", owner)
            self.assertEqual(
                same.verification_policy_sha256, original.verification_policy_sha256
            )
            self.assertTrue(same.requires_fresh_check)
            self.assertEqual((same.checks, same.reviews), ([], []))
            original.verification_policy_sha256 = verification_policy(
                request, baseline, runtime
            )
            save_snapshot(prior, original)
            _, stale, _ = lookup("updated policy", owner)
            self.assertIsNone(stale.verification_policy_sha256)
            other, missing, _ = lookup("updated policy", uuid4())
            self.assertNotEqual(current, other)
            self.assertIsNone(missing)
            for ineligible in (
                original.model_copy(update={"agent_run_id": None}),
                original.model_copy(update={"checks": []}),
                original.model_copy(
                    update={
                        "checks": [
                            measured.model_copy(update={"project_sha256": "different"})
                        ]
                    }
                ),
                original.model_copy(update={"verification_revisions": []}),
            ):
                save_snapshot(prior, ineligible)
                self.assertIsNone(lookup("updated policy", owner)[1])

    def test_source_pointer_without_a_readable_draft_defers_to_other_recovery(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "resume" / ("a" * 64 + ".json")
            current = source.with_name("b" * 64 + ".json")
            ref = source_reference_path(root, {"scope": "one"})
            empty = BuildCheckpoint(workspace_key="a" * 32, phase="coding")
            save_snapshot(source, empty)
            save_source_reference(ref, source)
            # Exact resumption can still use a coding journal before the first edit.
            self.assertEqual(recover_checkpoint(source, None), empty)
            self.assertIsNone(recover_checkpoint(current, None, ref))
            for malformed in (b"{", b'{"workspace_key":"invalid"}'):
                with self.subTest(snapshot=malformed):
                    source.write_bytes(malformed)
                    self.assertIsNone(recover_checkpoint(current, None, ref))
                    with self.assertRaises(ValueError):
                        recover_checkpoint(source, None)
                    self.assertEqual(source.read_bytes(), malformed)
                    self.assertFalse(current.exists())

    def test_empty_source_hint_preserves_historical_checkpoint_recovery(self):
        request, runtime = initial_request(build_evidence()), build_test_profile()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            settings = BuildConfig(_env_file=None, AIAE_BUILD_ROOT=root)
            reference = source_reference_path(root, {"scope": "one"})
            recorded = []

            def locate(*args, **kwargs):
                path = verification_checkpoint(*args, **kwargs)
                recorded.append(path)
                return path

            def recover():
                return _recover_build_attempt(
                    request, runtime, settings, "image", None, reference, None, None
                )

            with patch(
                "core.v1.services.build.drafting.verification_checkpoint", locate
            ):
                current, _, _ = recover()
            self.assertEqual(len(recorded), len(set(recorded)))
            historical = recorded[-1]
            self.assertNotEqual(current, historical)
            valid = BuildCheckpoint(
                workspace_key="c" * 32, project=project(), phase="checks"
            )
            save_snapshot(historical, valid)
            empty = current.with_name("e" * 64 + ".json")
            save_snapshot(empty, BuildCheckpoint(workspace_key="e" * 32))
            save_source_reference(reference, empty)
            _, state, _ = recover()
            self.assertEqual(state, valid)
            self.assertEqual(recover_checkpoint(current, None), valid)
            self.assertFalse(historical.exists())
            self.assertTrue(empty.exists())

    def test_exact_current_checkpoint_takes_priority(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            current = BuildCheckpoint(
                workspace_key="b" * 32, phase="checks", project=project()
            )
            save_snapshot(root / "current.json", current)
            self.assertEqual(
                recover_checkpoint(root / "current.json", root / "old.json"), current
            )

    def test_scoped_source_is_used_only_when_both_checkpoint_paths_are_missing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            saved = root / "resume" / ("a" * 64 + ".json")
            current = saved.with_name("b" * 64 + ".json")
            previous_executor = saved.with_name("c" * 64 + ".json")
            scoped = BuildCheckpoint(
                workspace_key="a" * 32,
                phase="assessment",
                project=project(),
                verification=verification(),
            )
            save_snapshot(saved, scoped)
            reference = source_reference_path(root, {"task": "TASK-001"})
            save_source_reference(reference, saved)

            recovered = recover_checkpoint(current, previous_executor, reference)
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered.project, scoped.project)
            self.assertNotEqual(recovered.workspace_key, scoped.workspace_key)
            self.assertEqual(recovered.phase, "coding")
            self.assertIsNone(recovered.verification)

            previous = scoped.model_copy(
                update={"workspace_key": "c" * 32, "phase": "checks"}
            )
            save_snapshot(previous_executor, previous)
            recovered = recover_checkpoint(current, previous_executor, reference)
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered.workspace_key, previous.workspace_key)
            self.assertEqual(recovered.verification, previous.verification)
            self.assertIsNone(
                recover_checkpoint(
                    current, previous_executor, reference, source_command_id=uuid4()
                )
            )
