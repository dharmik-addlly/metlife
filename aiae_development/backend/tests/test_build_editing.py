"""Ensure AI-authored repairs cannot overwrite stale or protected source."""

import asyncio
import json
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.coding_contracts import SourceLineEdit
from core.v1.services.build.editing import (
    DiagnosedSourceEdits,
    FeaturePatch,
    FileEdit,
    MissingFeatureFiles,
    ProjectRepair,
    apply_repair,
    repair_diagnosed_source,
    repair_project,
)
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import ProjectFile
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project
from utils.v1.errors import ProviderUnavailableError, SavedBuildRepairError


class RepairBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_format_and_lint_repairs_keep_the_assembled_feature(self):
        app = project()
        a = ProjectFile(path="backend/new.py", content="x = (1))\n")
        b = ProjectFile(path="frontend/src/new.ts", content="let x = 1;\n")
        linked = app.tasks[0].model_copy(update={"paths": [a.path, b.path]})
        proposal = ProjectRepair(new_files=[a, b], tasks=[linked])
        errors = [
            ValueError(
                "Provisioned formatter rejected source: Traceback\nRuntimeError: "
                "Import formatting failed for backend/new.py: invalid-syntax"
            ),
            ValueError("Native lint preflight:\nfrontend/src/new.ts:1:1 prefer-const"),
        ]
        validate = AsyncMock(side_effect=[*errors, None])
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(proposal, "proposal"),
            _agent_result(
                DiagnosedSourceEdits(
                    edits=[FileEdit(path=a.path, old_text="(1))", new_text="(1)")]
                ),
                "syntax",
            ),
            _agent_result(
                DiagnosedSourceEdits(
                    edits=[FileEdit(path=b.path, old_text="let x", new_text="const x")]
                ),
                "lint",
            ),
        ]
        request = replace(
            initial_request(build_evidence()),
            messages=(
                AIMessage("assistant", prompt_project(app)),
                AIMessage("user", "full task context"),
            ),
        )
        result = await repair_project(provider, request, app, validate)
        self.assertEqual(validate.await_count, 3)
        self.assertEqual(
            [f.content for f in result.files[-2:]], ["x = (1)\n", "const x = 1;\n"]
        )
        self.assertEqual(result.tasks[0].paths[-2:], [a.path, b.path])
        self.assertEqual(app, project())
        for call, file, other in zip(
            provider.generate.await_args_list[1:], [a, b], [b, a], strict=True
        ):
            req = call.args[0]
            self.assertIs(req.response_schema, DiagnosedSourceEdits)
            self.assertTrue(req.recovery)
            self.assertFalse(req.sources)
            self.assertIn(file.path, str(req.messages))
            self.assertNotIn(other.path, str(req.messages))
            self.assertNotIn("full task context", str(req.messages))

    async def test_preflight_edit_must_target_a_diagnosed_file(self):
        app = project()
        proposal = ProjectRepair(
            new_files=[ProjectFile(path="ui.ts", content="let n = 1;")]
        )
        unrelated = DiagnosedSourceEdits(
            edits=[FileEdit(path="app.py", old_text="200 OK", new_text="201 OK")]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(proposal, "proposal"),
            _agent_result(unrelated, "unrelated"),
            _agent_result(
                proposal.model_copy(update={"limitations": ["corrected"]}), "fallback"
            ),
        ]
        validate = AsyncMock(
            side_effect=[
                ValueError("Native lint preflight:\nui.ts:1:1 prefer-const"),
                None,
            ]
        )
        result = await repair_project(
            provider, initial_request(build_evidence()), app, validate
        )
        self.assertEqual(result.files[0], app.files[0])
        self.assertEqual(validate.await_count, 2)
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in provider.generate.await_args_list
            ],
            [ProjectRepair, DiagnosedSourceEdits, ProjectRepair],
        )

    async def test_writer_retries_while_sibling_runs_and_merged_lint_fix_resumes(self):
        app = project()
        owner = app.tasks[0].model_copy(update={"task_id": "TASK-099"})
        allowed = {t.task_id: set(t.requirement_ids) for t in [*app.tasks, owner]}
        for side in ("frontend", "backend"):
            app.files.append(ProjectFile(path=f"{side}/entry.py", content="x = 1\n"))
        retry_started = asyncio.Event()

        async def generate(request):
            if request.response_schema is DiagnosedSourceEdits:
                raise asyncio.CancelledError
            side = request.prompt_version.split("-")[-1]
            if side == "frontend":
                await asyncio.wait_for(retry_started.wait(), 2)
            elif not request.recovery:
                raise ProviderUnavailableError("provider_invalid_response")
            else:
                retry_started.set()
            path = f"{side}/entry.py"
            return _agent_result(
                FeaturePatch(
                    edits=[FileEdit(path=path, old_text="x = 1", new_text="x = 2")],
                    tasks=[owner.model_copy(update={"paths": [path]})],
                ),
                "feature",
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate
        validate = AsyncMock(
            side_effect=[
                ValueError("Native lint preflight:\nfrontend/entry.py:1:1: F401"),
                None,
            ]
        )
        request = initial_request(build_evidence())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "source.json"
            options = dict(
                selected_cases={"TC-001"},
                allowed_tasks=allowed,
                parallel_feature=True,
                repair_checkpoint=path,
            )
            with self.assertRaises(asyncio.CancelledError):
                await repair_project(provider, request, app, validate, **options)
            stored = FeaturePatch.model_validate(
                json.loads(path.read_text())["candidate"]
            )
            self.assertEqual(len(stored.edits), 2)
            provider.generate.side_effect = [
                _agent_result(
                    DiagnosedSourceEdits(
                        edits=[
                            FileEdit(
                                path="frontend/entry.py",
                                old_text="x = 2",
                                new_text="value = 2",
                            )
                        ]
                    ),
                    "corrected",
                )
            ]
            repaired = await repair_project(provider, request, app, validate, **options)
            self.assertFalse(path.exists())
        self.assertEqual(provider.generate.await_count, 5)
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, DiagnosedSourceEdits
        )
        self.assertEqual(
            [f.content for f in repaired.files[-2:]], ["value = 2\n", "x = 2\n"]
        )
        validate.assert_awaited_with(repaired)

    async def test_large_patch_retries_one_stale_anchor_on_intermediate_bytes(self):
        app = project()
        app.files[0].content = "value = 1\n"
        first = FileEdit(path="app.py", old_text="value = 1", new_text="value = 2")
        stale = FileEdit(path="app.py", old_text="value = 0", new_text="value = 3")
        retained = ProjectFile(path="unrelated.ts", content="// retained\n" * 1500)
        proposal = ProjectRepair(edits=[first, stale], new_files=[retained])
        correction = stale.model_copy(update={"old_text": "value = 2"})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(proposal, "proposal"),
            _agent_result(correction, "corrected"),
        ]
        validate = AsyncMock()
        result = await repair_project(
            provider, initial_request(build_evidence()), app, validate
        )
        retry = provider.generate.await_args.args[0]
        self.assertIs(retry.response_schema, FileEdit)
        self.assertFalse(retry.sources)
        self.assertNotIn("retained", str(retry.messages))
        self.assertIn("value = 2", str(retry.messages))
        self.assertEqual(result.files[0].content, "value = 3\n")
        self.assertEqual(result.files[-1], retained)
        validate.assert_awaited_once_with(result)

    async def test_feature_writers_join_before_validation_or_fall_back(self):
        app = project()
        app.files.extend(
            ProjectFile(path=f"{side}/entry.py", content="value = 1\n")
            for side in ("frontend", "backend")
        )
        owner = app.tasks[0].model_copy(update={"task_id": "TASK-099"})
        allowed = {t.task_id: set(t.requirement_ids) for t in [*app.tasks, owner]}
        for conflict in (False, True):
            provider = AsyncMock()
            started = set()
            both = asyncio.Event()

            async def generate(
                request, *, started=started, both=both, conflict=conflict
            ):
                side = request.prompt_version.split("-")[-1]
                if side not in {"frontend", "backend"}:
                    sides = ["frontend", "backend"]
                else:
                    started.add(side)
                    if len(started) == 2:
                        both.set()
                    await asyncio.wait_for(both.wait(), 2)
                    sides = ["backend" if conflict else side]
                paths = [f"{item}/entry.py" for item in sides]
                patch = FeaturePatch(
                    edits=[
                        FileEdit(path=path, old_text="value = 1", new_text="value = 2")
                        for path in paths
                    ],
                    tasks=[owner.model_copy(update={"paths": paths})],
                )
                return _agent_result(patch, "feature")

            provider.generate.side_effect = generate
            validate = AsyncMock()
            result = await repair_project(
                provider,
                initial_request(build_evidence()),
                app,
                validate,
                selected_cases={"TC-001"},
                allowed_tasks=allowed,
                parallel_feature=True,
            )
            self.assertEqual(provider.generate.await_count, 3 if conflict else 2)
            validate.assert_awaited_once_with(result)
            self.assertEqual(len(result.tasks[-1].paths), 2)
            self.assertEqual([f.content for f in app.files[-2:]], ["value = 1\n"] * 2)
            self.assertEqual(
                [f.content for f in result.files[-2:]], ["value = 2\n"] * 2
            )

    async def test_parallel_feature_retries_only_the_failed_side(self):
        app = project()
        app.files.extend(
            ProjectFile(path=f"{side}/entry.py", content="value = 1\n")
            for side in ("frontend", "backend")
        )
        owner = app.tasks[0].model_copy(update={"task_id": "TASK-099"})
        allowed = {t.task_id: set(t.requirement_ids) for t in [*app.tasks, owner]}
        test_file = ProjectFile(path="backend/test_entry.py", content="assert True\n")
        for problem in (
            "provider_invalid_response",
            "provider_output_truncated",
            "schema",
            "missing",
            "anchor",
            "repeated",
            "stopped",
        ):
            with self.subTest(problem=problem):
                provider = AsyncMock()
                validate = AsyncMock()
                calls = []

                async def generate(request, *, calls=calls, problem=problem):
                    side = request.prompt_version.split("-")[-1]
                    if side not in {"frontend", "backend"}:
                        side = "coordinated"
                    calls.append(side)
                    failing = side == "backend" and (
                        calls.count(side) == 1 or problem == "repeated"
                    )
                    if failing and problem.startswith("provider_"):
                        raise ProviderUnavailableError(problem)
                    if failing and problem == "stopped":
                        error = ProviderUnavailableError("provider_output_truncated")
                        error.retry_stopped = True
                        raise error
                    if failing and problem == "schema":
                        return _agent_result(ProjectRepair(), "feature")
                    if side == "backend" and not failing and problem == "missing":
                        self.assertIs(request.response_schema, MissingFeatureFiles)
                        return _agent_result(
                            MissingFeatureFiles(new_files=[test_file]), "feature"
                        )
                    sides = ["frontend", "backend"] if side == "coordinated" else [side]
                    paths = [f"{item}/entry.py" for item in sides]
                    edits = [
                        FileEdit(
                            path=path,
                            old_text="stale"
                            if failing and problem != "missing"
                            else "value = 1",
                            new_text="value = 3"
                            if side == "coordinated"
                            else "value = 2",
                        )
                        for path in paths
                    ]
                    if failing and problem == "missing":
                        paths.append(test_file.path)
                    return _agent_result(
                        FeaturePatch(
                            edits=edits,
                            tasks=[owner.model_copy(update={"paths": paths})],
                        ),
                        "feature",
                    )

                provider.generate.side_effect = generate
                run = repair_project(
                    provider,
                    initial_request(build_evidence()),
                    app,
                    validate,
                    selected_cases={"TC-001"},
                    allowed_tasks=allowed,
                    parallel_feature=True,
                )
                if problem == "stopped":
                    with self.assertRaises(ProviderUnavailableError):
                        await run
                    self.assertCountEqual(calls, ["frontend", "backend"])
                    validate.assert_not_awaited()
                    continue
                result = await run
                expected = ["frontend", "backend", "backend"]
                if problem == "repeated":
                    expected.append("coordinated")
                self.assertCountEqual(calls, expected)
                retry = provider.generate.await_args_list[2].args[0]
                self.assertTrue(retry.recovery)
                self.assertIn(
                    "backend/",
                    retry.messages[-1].text
                    if problem == "missing"
                    else retry.messages[-2].text,
                )
                validate.assert_awaited_once_with(result)
                expected_value = (
                    "value = 3\n" if problem == "repeated" else "value = 2\n"
                )
                self.assertEqual(
                    [
                        file.content
                        for file in result.files
                        if file.path.endswith("/entry.py")
                    ],
                    [expected_value] * 2,
                )
                if problem == "missing":
                    self.assertIn(test_file, result.files)
                self.assertEqual(
                    [f.content for f in app.files[-2:]], ["value = 1\n"] * 2
                )

    async def test_parallel_feature_preserves_patch_on_single_side_and_lint_error(self):
        app = project()
        app.files.extend(
            ProjectFile(path=f"{side}/entry.py", content="value = 1\n")
            for side in ("frontend", "backend")
        )
        owner = app.tasks[0].model_copy(update={"task_id": "TASK-099"})
        allowed = {t.task_id: set(t.requirement_ids) for t in [*app.tasks, owner]}
        # Case 1: unlinked file on backend retries only backend.
        calls = []

        async def side_link_error(request):
            side = request.prompt_version.split("-")[-1]
            calls.append(side)
            paths = [f"{side}/entry.py"]
            linked = [] if side == "backend" and calls.count("backend") == 1 else paths
            return _agent_result(
                FeaturePatch(
                    edits=[
                        FileEdit(path=p, old_text="value = 1", new_text="value = 2")
                        for p in paths
                    ],
                    tasks=[owner.model_copy(update={"paths": linked})],
                ),
                "feature",
            )

        provider = AsyncMock()
        provider.generate.side_effect = side_link_error
        validate = AsyncMock()
        result = await repair_project(
            provider,
            initial_request(build_evidence()),
            app,
            validate,
            selected_cases={"TC-001"},
            allowed_tasks=allowed,
            parallel_feature=True,
        )
        self.assertCountEqual(calls, ["frontend", "backend", "backend"])
        validate.assert_awaited_once_with(result)

        # Case 2: lint failure after parallel merge keeps patch + diagnostic.
        seen_requests = []

        async def lint_repair(request):
            seen_requests.append(request)
            side = request.prompt_version.split("-")[-1]
            sides = (
                [side] if side in {"frontend", "backend"} else ["frontend", "backend"]
            )
            paths = [f"{s}/entry.py" for s in sides]
            new_val = (
                "value = 3" if side not in {"frontend", "backend"} else "value = 2"
            )
            return _agent_result(
                FeaturePatch(
                    edits=[
                        FileEdit(path=p, old_text="value = 1", new_text=new_val)
                        for p in paths
                    ],
                    tasks=[owner.model_copy(update={"paths": paths})],
                ),
                "feature",
            )

        provider2 = AsyncMock()
        provider2.generate.side_effect = lint_repair
        validate2 = AsyncMock(
            side_effect=[ValueError("Native lint preflight: bad template"), None]
        )
        repaired = await repair_project(
            provider2,
            initial_request(build_evidence()),
            app,
            validate2,
            selected_cases={"TC-001"},
            allowed_tasks=allowed,
            parallel_feature=True,
        )
        self.assertEqual(len(seen_requests), 3)
        self.assertIn(
            "Native lint preflight: bad template", seen_requests[2].messages[-1].text
        )
        self.assertEqual([f.content for f in repaired.files[-2:]], ["value = 3\n"] * 2)

    async def test_feature_retry_scopes_project_after_anchor_or_missing_test(self):
        app = project()
        app.files[0].content = "first = 1\nsecond = 1\n"
        app.files.append(ProjectFile(path="unrelated.py", content="OTHER" * 1000))
        test_file = ProjectFile(path="tests/new.py", content="assert True\n")
        good = FeaturePatch(
            edits=[
                FileEdit(path="app.py", old_text="second = 1", new_text="second = 2")
            ],
            new_files=[test_file],
            tasks=[
                dict(
                    task_id="TASK-099",
                    requirement_ids=["REQ-099"],
                    paths=["app.py", test_file.path],
                    explanation="Update second",
                )
            ],
        )
        request = initial_request(
            build_evidence(
                requirements={"REQ-099": "Update second."},
                cases={"TC-099": "REQ-099: Update second."},
            )
        )
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(role="assistant", text=prompt_project(app)),
            ),
        )
        for problem in (
            "ambiguous",
            "missing",
            "additional_failure",
            "wrong_path",
            "duplicate",
            "protected",
        ):
            bad = good.model_copy(deep=True)
            if problem == "ambiguous":
                bad.edits[0].old_text = "= 1"
            else:
                bad.new_files = []
                if problem == "additional_failure":
                    bad.edits[0].old_text = "stale"
            provider = AsyncMock()
            replies = [_agent_result(bad, "bad")]
            if problem != "ambiguous":
                files = [test_file]
                if problem == "wrong_path":
                    files = [test_file.model_copy(update={"path": "tests/other.py"})]
                elif problem == "duplicate":
                    files.append(test_file)
                replies.append(
                    _agent_result(MissingFeatureFiles(new_files=files), "files")
                )
            if problem == "protected":
                good_retry = good.model_copy(deep=True)
                good_retry.new_files = []
                good_retry.tasks[0].paths = ["app.py"]
            else:
                good_retry = good
            provider.generate.side_effect = [
                *replies,
                _agent_result(good_retry, "good"),
            ]
            validate = AsyncMock()
            result = await repair_project(
                provider,
                request,
                app,
                validate,
                selected_cases={"TC-099"},
                allowed_tasks={"TASK-099": {"REQ-099"}},
                protected_paths=frozenset({test_file.path})
                if problem == "protected"
                else frozenset(),
            )
            first, retry, *fallback = [
                call.args[0] for call in provider.generate.await_args_list
            ]
            if problem not in ("ambiguous", "missing"):
                self.assertEqual(len(fallback), 1)
                self.assertIs(fallback[0].response_schema, FeaturePatch)
                self.assertIn("OTHER", str(fallback[0].messages))
            else:
                self.assertFalse(fallback)
            self.assertIs(
                retry.response_schema,
                FeaturePatch if problem == "ambiguous" else MissingFeatureFiles,
            )
            self.assertEqual(retry.sources, first.sources)
            self.assertIn("OTHER", str(first.messages))
            self.assertNotIn("OTHER", str(retry.messages))
            self.assertIn("unrelated.py", str(retry.messages))
            self.assertIn("first = 1", str(retry.messages))
            self.assertIn("tests/new.py", str(retry.messages))
            self.assertIn("TASK-099", str(retry.messages))
            self.assertIn(
                "Anchor occurs" if problem == "ambiguous" else "links absent",
                str(retry.messages),
            )
            validate.assert_awaited_once_with(result)
            self.assertEqual(result.files[0].content, "first = 1\nsecond = 2\n")
            self.assertEqual(test_file in result.files, problem != "protected")
            self.assertEqual(result.tasks[-1], good_retry.tasks[0])
            self.assertEqual(app.files[0].content, "first = 1\nsecond = 1\n")

    async def test_new_feature_requires_mapping_in_first_response_only(self):
        app = project()
        source = ProjectFile(path="backend/service.py", content="value = 1\n")
        owned = app.tasks[0].model_copy(
            update={
                "task_id": "TASK-099",
                "requirement_ids": ["REQ-099"],
                "paths": [source.path],
            }
        )
        allowed = {t.task_id: set(t.requirement_ids) for t in [*app.tasks, owned]}
        request = initial_request(
            build_evidence(
                requirements={"REQ-099": "Write a value."},
                cases={"TC-099": "REQ-099: Write a value."},
            )
        )
        provider = AsyncMock()
        proposal = ProjectRepair(new_files=[source], tasks=[owned])
        provider.generate.return_value = _agent_result(
            proposal.model_dump(), "new feature"
        )
        result = await repair_project(
            provider,
            request,
            app,
            AsyncMock(),
            selected_cases={"TC-099"},
            allowed_tasks=allowed,
        )
        provider.generate.assert_awaited_once()
        sent = provider.generate.await_args.args[0]
        self.assertIn("TASK-099", sent.messages[-1].text)
        self.assertIn("REQ-099", sent.messages[-1].text)
        self.assertIn("tasks", sent.response_schema.model_json_schema()["required"])
        for missing in (None, []):
            with self.assertRaises(ValueError):
                sent.response_schema.model_validate({"tasks": missing})
        self.assertIn(owned, result.tasks)

        change = source.model_copy(update={"content": "value = 2\n"})
        provider.generate.return_value = _agent_result(
            ProjectRepair(replace_files=[change]), "edit"
        )
        await repair_project(
            provider,
            request,
            result,
            AsyncMock(),
            selected_cases={"TC-099"},
            allowed_tasks=allowed,
        )
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, ProjectRepair
        )

    async def test_malformed_replies_keep_the_exact_source_proposal_across_cycles(
        self,
    ):
        app = project()
        original = app.files[0]
        updated = original.model_copy(
            update={"content": original.content + "\n# corrected\n"}
        )
        bad_link = app.tasks[0].model_copy(update={"paths": ["absent/file.py"]})
        bad = ProjectRepair(replace_files=[updated], tasks=[bad_link])
        good = ProjectRepair(replace_files=[updated], tasks=[app.tasks[0]])
        request = initial_request(build_evidence())
        for corrected in (True, False):
            with self.subTest(corrected=corrected), TemporaryDirectory() as tmp:
                path = Path(tmp) / "source-draft-0.json"
                validate = AsyncMock()
                invalid = ProviderUnavailableError(
                    "provider_invalid_response", message="Malformed JSON reply"
                )
                provider = AsyncMock()
                provider.generate.side_effect = [
                    _agent_result(bad, "b"),
                    invalid,
                    invalid,
                ]
                with self.assertRaises(SavedBuildRepairError):
                    await repair_project(
                        provider, request, app, validate, repair_checkpoint=path
                    )
                self.assertEqual(
                    json.loads(path.read_text())["candidate"], bad.model_dump()
                )
                validate.assert_not_awaited()
                provider.generate.side_effect = (
                    [_agent_result(good, "g")] if corrected else [invalid] * 6
                )
                if corrected:
                    result = await repair_project(
                        provider, request, app, validate, repair_checkpoint=path
                    )
                    self.assertEqual(result.files[0], updated)
                    validate.assert_awaited_once_with(result)
                    self.assertFalse(path.exists())
                else:
                    for _ in range(2):
                        with self.assertRaises(SavedBuildRepairError):
                            await repair_project(
                                provider, request, app, validate, repair_checkpoint=path
                            )
                    self.assertEqual(provider.generate.await_count, 9)
                    validate.assert_not_awaited()
                    provider.generate.side_effect = [_agent_result(good, "late")]
                    result = await repair_project(
                        provider, request, app, validate, repair_checkpoint=path
                    )
                    validate.assert_awaited_once_with(result)
                    self.assertFalse(path.exists())
                resumed = provider.generate.call_args_list[3].args[0]
                self.assertNotIn("absent/file.py", resumed.system_instruction)
                self.assertTrue(
                    any(
                        "absent/file.py" in m.text
                        for m in resumed.messages
                        if m.role == "user"
                    )
                )
                self.assertIn("Malformed JSON reply", str(resumed.messages))
                self.assertEqual(
                    json.loads(
                        next(m.text for m in resumed.messages if m.role == "assistant")
                    ),
                    bad.model_dump(),
                )

    async def test_only_malformed_source_replies_have_no_resumable_proposal(self):
        provider = AsyncMock()
        provider.generate.side_effect = ProviderUnavailableError(
            "provider_invalid_response"
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source-draft-0.json"
            with self.assertRaises(ProviderUnavailableError) as failure:
                await repair_project(
                    provider,
                    initial_request(build_evidence()),
                    project(),
                    AsyncMock(),
                    repair_checkpoint=path,
                )
            self.assertFalse(failure.exception.recoverable)
            self.assertFalse(path.exists())
            self.assertEqual(provider.generate.await_count, 3)

    async def test_resume_one_bad_anchor_preserves_five_other_edits_atomically(self):
        app = project()
        paths = ["api.py", "ui.tsx", "dash.tsx", "form.tsx", "records.tsx"]
        original = "const run = hook(() => value);\nconst visible = false;\n"
        app.files.extend(ProjectFile(path=p, content=original) for p in paths)
        edits = [FileEdit(path=p, old_text="false", new_text="true") for p in paths]
        edits.insert(
            1,
            FileEdit(
                path=paths[1],
                old_text="const run = hook(()) => value);",
                new_text="const run = hook(()) => guarded(value));",
            ),
        )
        patch = ProjectRepair(edits=edits, limitations=["A retained limitation"])
        line = SourceLineEdit(
            path=paths[1],
            sha256=sha256(original.encode()).hexdigest(),
            start_line=1,
            end_line=1,
            replacement="const run = hook(() => guarded(value));",
        )
        request = initial_request(build_evidence())
        validate = AsyncMock()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(patch, "proposal"),
            _agent_result(patch, "same-error"),
            asyncio.CancelledError,
        ]
        with TemporaryDirectory() as tmp:
            checkpoint = Path(tmp) / "source-draft-2.json"
            with self.assertRaises(asyncio.CancelledError):
                await repair_project(
                    provider, request, app, validate, repair_checkpoint=checkpoint
                )
            stored = json.loads(checkpoint.read_text())
            self.assertEqual(ProjectRepair.model_validate(stored["candidate"]), patch)
            self.assertEqual(
                provider.generate.call_args.args[0].response_schema, SourceLineEdit
            )
            self.assertEqual([f.content for f in app.files[-5:]], [original] * 5)
            validate.assert_not_awaited()

            # Reject the wrong path and stale snapshot before applying the patch.
            provider.reset_mock()
            provider.generate.side_effect = [
                _agent_result(line.model_copy(update={"path": "api.py"}), "wrong-path"),
                _agent_result(line.model_copy(update={"sha256": "f" * 64}), "stale"),
                _agent_result(line, "corrected"),
            ]
            revised = await repair_project(
                provider,
                request,
                app,
                validate,
                repair_checkpoint=checkpoint,
                protected_paths=frozenset({app.files[0].path}),
                allowed_tasks={app.tasks[0].task_id: set(app.tasks[0].requirement_ids)},
            )
            validate.assert_awaited_once_with(revised)
            self.assertEqual(revised.tasks, app.tasks)
            self.assertEqual(revised.limitations, patch.limitations)
            self.assertEqual(
                revised.files[-4].content,
                "const run = hook(() => guarded(value));\nconst visible = true;\n",
            )
            for file in revised.files[-5:]:
                if file.path != paths[1]:
                    self.assertEqual(file.content, original.replace("false", "true"))
            self.assertFalse(checkpoint.exists())
            self.assertEqual(revised.files[:-5], app.files[:-5])
            for call in provider.generate.await_args_list:
                self.assertIs(call.args[0].response_schema, SourceLineEdit)
            data = json.loads(
                provider.generate.await_args_list[0].args[0].messages[0].text
            )
            self.assertEqual(data["proposed_edit"], edits[1].model_dump())
            self.assertEqual(data["sha256"], line.sha256)
            self.assertIn("1: const run = hook(() => value);", data["source"])
            # Repeated stale replies yield promptly and keep the other edits intact.
            stored["corrections"] = [stored["corrections"][-1]] * 5
            checkpoint.write_text(json.dumps(stored))
            rejected = AsyncMock()
            rejected.generate.return_value = _agent_result(
                line.model_copy(update={"sha256": "f" * 64}), "stale"
            )
            for _ in range(2):
                with self.assertRaises(ProviderUnavailableError):
                    await repair_project(
                        rejected, request, app, validate, repair_checkpoint=checkpoint
                    )
            self.assertEqual(rejected.generate.await_count, 3)
            self.assertTrue(
                all(
                    call.args[0].response_schema is SourceLineEdit
                    for call in rejected.generate.await_args_list
                )
            )
            self.assertEqual(
                ProjectRepair.model_validate(
                    json.loads(checkpoint.read_text())["candidate"]
                ),
                patch,
            )

    async def test_diagnosed_retry_cannot_edit_an_unrelated_file(self):
        candidate = project()
        unrelated = candidate.files[1]
        edits = DiagnosedSourceEdits(
            edits=[
                FileEdit(
                    path=unrelated.path, old_text=unrelated.content, new_text="changed"
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(edits, "repair")
        validate = AsyncMock()
        with self.assertRaises(ProviderUnavailableError):
            await repair_diagnosed_source(
                provider,
                initial_request(build_evidence()),
                candidate,
                {"app.py"},
                validate,
                allowed_tasks={},
                protected_paths=frozenset(),
            )
        validate.assert_not_awaited()
        self.assertEqual(candidate, project())

    async def test_structured_repair_keeps_complex_implementation_budget(self):
        candidate = project()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ProjectRepair(
                edits=[FileEdit(path="app.py", old_text="b'ok'", new_text="b'yes'")]
            ),
            "repair",
        )
        revised = await repair_project(
            provider,
            replace(initial_request(build_evidence()), thinking_level="high"),
            candidate,
            lambda value: None,
        )
        self.assertIn("b'yes'", revised.files[0].content)
        self.assertEqual(provider.generate.call_args.args[0].thinking_level, "high")


class AnchoredRepairTests(unittest.TestCase):
    def test_independent_stale_anchors_are_reported_together_atomically(self):
        original = project()
        paths = [file.path for file in original.files[:3]]
        edits = [
            FileEdit(path=path, old_text="obsolete source", new_text="replacement")
            for path in paths[:2]
        ]
        edits.append(FileEdit(path=paths[0], old_text="unvalidated", new_text="later"))
        edits.append(
            FileEdit(
                path=paths[2],
                old_text=original.files[2].content,
                new_text="valid independent change",
            )
        )
        with self.assertRaises(ValueError) as raised:
            apply_repair(original, ProjectRepair(edits=edits))
        message = str(raised.exception)
        self.assertIn("no changes committed", message)
        for path in paths[:2]:
            self.assertIn(path, message[:1000])
        self.assertNotIn(paths[2], message)
        self.assertEqual(original, project())

    def test_repeated_edits_require_the_exact_declared_match_count(self):
        original = project()
        original.files[0].content = "alpha = 1\nbeta = 1\n"
        path = original.files[0].path
        edit = FileEdit(
            path=path, old_text="= 1", new_text="= 2", expected_occurrences=2
        )
        repaired = apply_repair(original, ProjectRepair(edits=[edit]))
        self.assertEqual(repaired.files[0].content, "alpha = 2\nbeta = 2\n")
        self.assertEqual(original.files[0].content, "alpha = 1\nbeta = 1\n")
        for count in (1, 3):
            with self.assertRaisesRegex(ValueError, "expected"):
                apply_repair(
                    original,
                    ProjectRepair(
                        edits=[edit.model_copy(update={"expected_occurrences": count})]
                    ),
                )
        with self.assertRaises(ValueError):
            apply_repair(
                original, ProjectRepair(edits=[edit]), protected_paths=frozenset({path})
            )

    def test_unchanged_anchor_preserves_other_effective_edits(self):
        original = project(500)
        result = apply_repair(
            original,
            ProjectRepair(
                edits=[
                    FileEdit(path="app.py", old_text="500 OK", new_text="500 OK"),
                    FileEdit(path="app.py", old_text="500 OK", new_text="200 OK"),
                ]
            ),
        )
        self.assertIn("200 OK", result.files[0].content)
        self.assertIn("500 OK", original.files[0].content)

    def test_all_independent_path_errors_are_returned_in_one_correction(self):
        original = project()
        replacements = [
            original.files[0].model_copy(update={"path": path})
            for path in ("missing_one.py", "missing_two.py")
        ]
        task = original.tasks[0].model_copy(update={"paths": ["missing_three.py"]})
        with self.assertRaises(ValueError) as error:
            apply_repair(
                original, ProjectRepair(replace_files=replacements, tasks=[task])
            )
        for path in ("missing_one.py", "missing_two.py", "missing_three.py"):
            self.assertIn(path, str(error.exception))

    def test_structural_replacement_preserves_other_files_and_protected_bytes(self):
        original = project()
        replacement = original.files[0].model_copy(update={"content": "refactored"})
        repair = ProjectRepair(replace_files=[replacement])
        changed = apply_repair(original, repair)
        self.assertEqual(changed.files[0], replacement)
        self.assertEqual(changed.files[1:], original.files[1:])
        for invalid in (
            ProjectRepair(replace_files=[replacement, replacement]),
            ProjectRepair(
                replace_files=[replacement.model_copy(update={"path": "new"})]
            ),
        ):
            with self.assertRaises(ValueError):
                apply_repair(original, invalid)
        with self.assertRaises(ValueError):
            apply_repair(
                original, repair, protected_paths=frozenset({replacement.path})
            )

    def test_file_mode_repairs_are_explicit_and_cannot_change_managed_files(self):
        original = project()
        path = original.files[0].path
        mode = not original.files[0].executable
        repair = ProjectRepair(file_modes={path: mode})
        updated = apply_repair(original, repair)
        self.assertEqual(updated.files[0].content, original.files[0].content)
        self.assertEqual(updated.files[0].executable, mode)
        with self.assertRaises(ValueError):
            apply_repair(original, repair, protected_paths=frozenset({path}))
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair(file_modes={"missing.py": False}))

    def test_incremental_task_paths_preserve_existing_feature_traceability(self):
        original = project()
        added = original.files[0].model_copy(update={"path": "new_module.py"})
        updated = original.tasks[0].model_copy(
            update={"paths": [added.path], "explanation": "Add a feature helper"}
        )
        repaired = apply_repair(
            original, ProjectRepair(new_files=[added], tasks=[updated])
        )
        self.assertEqual(
            repaired.tasks[0].paths,
            list(dict.fromkeys([*original.tasks[0].paths, added.path])),
        )
        removed = original.tasks[0].paths[0]
        remaining = apply_repair(repaired, ProjectRepair(delete_files=[removed]))
        self.assertNotIn(removed, remaining.tasks[0].paths)
        self.assertIn(added.path, remaining.tasks[0].paths)

    def test_partial_task_updates_keep_unmentioned_tasks_and_ownership(self):
        original = project()
        original.tasks.append(
            original.tasks[0].model_copy(update={"task_id": "TASK-002"})
        )
        updated = original.tasks[0].model_copy(
            update={"explanation": "Updated binding"}
        )
        result = apply_repair(original, ProjectRepair(tasks=[updated]))
        self.assertEqual(result.tasks, [updated, original.tasks[1]])
        self.assertNotEqual(original.tasks[0].explanation, updated.explanation)
        for invalid in (
            updated.model_copy(update={"task_id": "TASK-999"}),
            updated.model_copy(update={"requirement_ids": ["REQ-999"]}),
        ):
            with self.assertRaisesRegex(ValueError, "ownership"):
                apply_repair(original, ProjectRepair(tasks=[invalid]))
        with self.assertRaisesRegex(ValueError, "ownership"):
            apply_repair(original, ProjectRepair(tasks=[updated, updated]))
        with self.assertRaisesRegex(ValueError, "no-op"):
            apply_repair(original, ProjectRepair(tasks=[]))

    def test_stale_anchor_feedback_includes_current_source_without_changing_it(self):
        before = project()
        with self.assertRaisesRegex(ValueError, "Current source region") as raised:
            apply_repair(
                before,
                ProjectRepair(
                    edits=[
                        dict(
                            path="app.py",
                            old_text="def obsolete():\n    pass",
                            new_text="fixed",
                        )
                    ]
                ),
            )
        self.assertIn("200 OK", str(raised.exception))
        self.assertEqual(before, project())

    def test_stale_decorator_anchor_reports_the_matching_function(self):
        before = project()
        unrelated = "\n".join(
            f'@router.post("/other-{i}")\ndef unrelated_{i}():\n    return {i}\n'
            for i in range(12)
        )
        current = (
            '@router.get("/target", response_model=Response)\n'
            "def target(\n    value: str,\n):\n    return value\n"
        )
        before.files[0].content = unrelated + current
        with self.assertRaises(ValueError) as raised:
            apply_repair(
                before,
                ProjectRepair(
                    edits=[
                        dict(
                            path="app.py",
                            old_text=(
                                '@router.get(\n    "/target", '
                                "response_model=Response\n)\n"
                                "def target(\n    value: str,\n):"
                            ),
                            new_text="replacement",
                        )
                    ]
                ),
            )
        self.assertIn(current.rstrip(), str(raised.exception))
        self.assertEqual(before.files[0].content, unrelated + current)

    def test_valid_change_preserves_unaffected_files_tasks_and_executable_metadata(
        self,
    ):
        original = project(500)
        result = apply_repair(
            original,
            ProjectRepair(
                edits=[
                    dict(
                        path="app.py",
                        old_text="500 OK",
                        new_text="200 OK",
                    )
                ],
                new_files=[
                    dict(
                        path="tests/test_regression.py",
                        content="assert status == 200\n",
                    )
                ],
            ),
        )
        self.assertIn("200 OK", result.files[0].content)
        self.assertIn("500 OK", original.files[0].content)
        self.assertEqual(result.tasks, original.tasks)
        self.assertEqual(result.files[1:4], original.files[1:4])
        self.assertEqual(result.files[0].executable, original.files[0].executable)

    def test_stale_ambiguous_noop_and_unknown_paths_fail_atomically(self):
        original = project()
        for path, old, new in [
            ("app.py", "missing", "fixed"),
            ("app.py", " ", "changed"),
            ("app.py", "200 OK", "200 OK"),
            ("test_hidden.py", "x", "fixed"),
            ("../verification/test_api.py", "x", "fixed"),
        ]:
            with self.subTest(path=path, old=old), self.assertRaises(ValueError):
                apply_repair(
                    original,
                    ProjectRepair(
                        edits=[
                            dict(
                                path=path,
                                old_text=old,
                                new_text=new,
                            )
                        ]
                    ),
                )
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair())
        with self.assertRaises(ValueError):
            apply_repair(original, ProjectRepair(new_files=[original.files[0]]))
        self.assertEqual(original.model_dump(), project().model_dump())

    def test_project_repair_scopes_missing_task_links_to_missing_files_only(self):
        import asyncio

        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.build.editing import MissingFeatureFiles
        from tests.agent_stream_results import LifecycleProvider

        original = project()
        updated_task = original.tasks[0].model_copy(
            update={"paths": [*original.tasks[0].paths, "extra.py"]}
        )
        initial = ProjectRepair(tasks=[updated_task])
        missing_reply = MissingFeatureFiles(
            new_files=[{"path": "extra.py", "content": "VALUE = 1\n"}]
        )
        provider = LifecycleProvider(
            [
                _agent_result(initial, "first"),
                _agent_result(missing_reply, "missing"),
            ]
        )
        request = AIRequest("Repair", (), (), ProjectRepair, "fixture", "v1", "medium")
        repaired = asyncio.run(
            repair_project(
                provider,
                request,
                original,
                lambda candidate: None,
            )
        )
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ProjectRepair, MissingFeatureFiles],
        )
        self.assertIn("extra.py", {f.path for f in repaired.files})
