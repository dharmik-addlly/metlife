"""Replay a localized edit and interruption on installed, isolated Build containers.

The deterministic adapter can edit only with a current source anchor in the actual
request. Both arms use identical approved cases, images, capacity and decisions.
"""

import argparse
import asyncio
import hashlib
import json
import math
import statistics
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from uuid import NAMESPACE_URL, uuid5

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.budget import request_payload_bytes
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
from core.v1.services.build.acceptance_reporting import acceptance_results
from core.v1.services.build.coding_agent import code_with_tools
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
)
from core.v1.services.build.coding_journal import CodingJournal
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.request_scope import targeted_requests
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildProject, ProjectFile, TaskBuildExecution
from core.v1.services.build.validation import files_hash
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile, profiled_project
from tests.test_build import verification


def fixture() -> tuple:
    """Freeze the accepted success/denial behavior and a faulty editable endpoint."""
    project = profiled_project(500)
    project.files[1].content = (
        "from app import application\n"
        "def test_developer_denial():\n"
        " status=[]\n"
        " body=application({'PATH_INFO':'/private'}, lambda s,h:status.append(s))\n"
        " assert (status,body)==(['403 Forbidden'],[b'denied'])\n"
    )
    project.files[0].content = project.files[0].content.replace(
        " start('500 OK', [])",
        " if env.get('PATH_INFO') == '/private':\n"
        "  start('403 Forbidden', [])\n  return [b'denied']\n start('500 OK', [])",
    )
    qa = verification()
    qa.files[0].content += (
        " def test_denied(self):\n  status=[]\n"
        "  body=list(app.application({'PATH_INFO':'/private'},"
        "lambda s,h:status.append(s)))\n"
        "  self.assertEqual((status,body),(['403 Forbidden'],[b'denied']))\n"
    )
    qa.cases.append(
        qa.cases[0].model_copy(update={"test_id": "TC-002", "test_name": "test_denied"})
    )
    for index in range(2, 34):
        path = f"docs/approved-{index}.txt"
        project.files.append(
            ProjectFile(path=path, content=f"Approved report definition {index}.")
        )
        project.tasks.append(
            project.tasks[0].model_copy(
                update={
                    "task_id": f"TASK-{index:03d}",
                    "paths": [path],
                    "explanation": (
                        f"Historical report {index} uses its approved input columns, "
                        "definitions and recorded exclusions. "
                    )
                    * 4,
                }
            )
        )
    evidence = build_evidence(
        cases={
            "TC-001": "REQ-001: GET / succeeds with status 200.",
            "TC-002": "REQ-001: Deny the private route with status 403 and no data.",
        }
    )
    req = initial_request(evidence)
    scope = TaskBuildExecution(
        task_id="TASK-001",
        title="Correct public status",
        requirement_ids=["REQ-001"],
        completed_task_ids=[],
        active_test_ids=["TC-001", "TC-002"],
        pending_test_ids=[],
    )
    source = AISource(
        uuid5(NAMESPACE_URL, "aiae-benchmark-scope"),
        "task.json",
        "build_task_scope",
        "application/json",
        scope.model_dump_json(),
    )
    return (
        project,
        qa,
        replace(req, sources=(*req.sources, source), model="deterministic-fixture"),
    )


class Disconnected(Exception):
    """Represent one known transport interruption after the edited source is durable."""


class Adapter:
    """Use the same content-driven behavior in both arms, including one interruption."""

    def __init__(self) -> None:
        """Keep the same local intervention counters in both trial arms."""
        self.sizes = []
        self.timings = []
        self.interrupted = False
        self.patches = 0
        self.checks = 0

    async def generate(self, request: AIRequest) -> AIResult:
        """Edit only with current source and resume the verified developer checks."""
        started = perf_counter()
        self.sizes.append(request_payload_bytes(request))
        state = json.loads(request.messages[-1].text)
        if state["successful_developer_commands"]:
            if not self.interrupted:
                self.interrupted = True
                raise Disconnected
            turn = CodingTurn(decision="finish")
        else:
            pages = [*state.get("current_task_files", [])]
            for item in state["recent_tool_results"]:
                pages.extend(item["observations"].get("reads", []))
            page = next(
                (p for p in pages if p.get("path") == "app.py" and p.get("text")), None
            )
            if not page:
                turn = CodingTurn(decision="continue", reads=[{"path": "app.py"}])
            else:
                config = next(
                    json.loads(s.content)
                    for s in request.sources
                    if s.category == "coding_session_config"
                )
                num, text = next(
                    line.split(": ", 1)
                    for line in page["text"].splitlines()
                    if "'500 OK'" in line
                )
                turn = CodingTurn(
                    decision="continue",
                    line_edits=[
                        {
                            "path": "app.py",
                            "sha256": page["sha256"],
                            "start_line": int(num),
                            "end_line": int(num),
                            "replacement": text.replace("'500 OK'", "'200 OK'"),
                        }
                    ],
                    commands=config["required_finish_commands"],
                )
                self.patches += 1
                self.checks += 1
        self.timings.append(round((perf_counter() - started) * 1000, 3))
        return AIResult(
            turn,
            "local-script",
            "deterministic-fixture",
            None,
            None,
            0,
            hashlib.sha256(turn.model_dump_json().encode()).hexdigest(),
        )


async def trial(
    enabled: bool, folder: Path, settings: BuildConfig, image: str, inputs: tuple
) -> dict:
    """Resume the journal after interruption and verify the exact final source."""
    original, qa, request, prior = inputs
    project = original.model_copy(deep=True)
    provider = Adapter()
    profile = build_test_profile()
    journal = folder / "journal.json"
    saved = folder / "candidate.json"
    folder.mkdir(exist_ok=True)
    CodingJournal(journal).save(CodingSession(observations=prior))

    async def same(p: BuildProject) -> BuildProject:
        """Preserve the fixture's exact source in both arms."""
        return p

    async def validate(p: BuildProject) -> None:
        """Require the same pinned runtime before native verification."""
        assert p.runtime_id == profile.id

    def commit(p: BuildProject, _details: dict | None) -> None:
        """Save the real candidate before simulating loss of transport."""
        saved.write_text(p.model_dump_json())

    started = perf_counter()
    phases = {}
    with targeted_requests.set(enabled):
        for attempt in range(2):
            phase_started = perf_counter()
            previous_requests = len(provider.sizes)
            workspace = CodingWorkspace(profile, image, folder / f"coder-{attempt}")
            try:
                final = await code_with_tools(
                    provider,
                    request,
                    project,
                    profile,
                    workspace,
                    settings,
                    journal,
                    same,
                    validate,
                    commit,
                    allowed_tasks={
                        t.task_id: set(t.requirement_ids) for t in project.tasks
                    },
                    protected_paths=frozenset({"tests/test_smoke.py"}),
                    check_inputs_sha256=hashlib.sha256(
                        qa.model_dump_json().encode()
                    ).hexdigest(),
                )
                break
            except Disconnected:
                project = BuildProject.model_validate_json(saved.read_bytes())
            finally:
                await workspace.close()
                phases["cold_workspace" if not attempt else "journal_resume"] = {
                    "milliseconds": round((perf_counter() - phase_started) * 1000),
                    "logical_requests": len(provider.sizes) - previous_requests,
                    "serialized_bytes": sum(provider.sizes[previous_requests:]),
                }
    verifying = perf_counter()
    check = await DockerBuildRunner(settings, image, profile).check(
        final, qa, folder / "final", 0
    )
    if not check.passed:
        raise ValueError("Native QA rejected the replay: " + check.log[-1500:])
    rows = acceptance_results(
        SimpleNamespace(checks=[check], verification=qa, deferred_cases=[])
    )
    assert {r["test_id"]: r["automated_result"] for r in rows} == {
        "TC-001": "passed",
        "TC-002": "passed",
    }
    assert provider.interrupted and provider.patches == provider.checks == 1
    assert [f for f in final.files if f.path != "app.py"] == [
        f for f in original.files if f.path != "app.py"
    ]
    observations = CodingJournal(journal).load().observations[len(prior) :]
    return dict(
        policy="targeted_v1" if enabled else "observe",
        wall_ms=round((perf_counter() - started) * 1000),
        logical_coding_requests=len(provider.sizes),
        serialized_input_bytes=sum(provider.sizes),
        request_bytes=provider.sizes,
        completed_turns=len(observations),
        turn_times_ms=[r.latency_ms for r in observations],
        developer_batches=provider.checks,
        interruptions=1,
        regenerated_edits=0,
        native_final_runs=1,
        final_regression_ms=round((perf_counter() - verifying) * 1000),
        coding_phases=phases,
        verified_test_ids=sorted(r["test_id"] for r in rows),
        source_sha256=files_hash(final.files),
        suite_sha256=files_hash(qa.files),
    )


async def main(output: Path) -> None:
    """Alternate paired arms and write measured timings with their sample limits."""
    settings = BuildConfig(_env_file=None, AIAE_BUILD_AUTO_BUILD_IMAGES=False)
    image = await image_identity(settings, build_test_profile().image)
    inputs = fixture()
    results = []
    with TemporaryDirectory() as tmp:
        prior = []
        for attempt in range(2):
            mutant = await DockerBuildRunner(
                settings, image, build_test_profile()
            ).check(inputs[0], inputs[1], Path(tmp) / "mutant", attempt)
            if mutant.passed or "test_home" not in mutant.failed_test_names:
                raise ValueError("Mutant did not fail the expected native assertion.")
            rows = acceptance_results(
                SimpleNamespace(
                    checks=[mutant], verification=inputs[1], deferred_cases=[]
                )
            )
            failed = next(r for r in rows if r["test_id"] == "TC-001")
            assert failed["automated_result"] == "failed"
            prior.append(
                CodingObservation(
                    sequence=attempt,
                    decision="continue",
                    source_sha256=mutant.project_sha256,
                    observations_json=json.dumps(
                        {"tool_error": json.dumps(failed["diagnostics"])}
                    ),
                    latency_ms=mutant.latency_ms,
                )
            )
        inputs = (*inputs, prior)
        for pair in range(3):
            for enabled in [False, True] if pair % 2 == 0 else [True, False]:
                row = await trial(
                    enabled, Path(tmp) / f"{pair}-{enabled}", settings, image, inputs
                )
                row["pair"] = pair + 1
                results.append(row)
    assert len({(r["source_sha256"], r["suite_sha256"]) for r in results}) == 1
    summaries = {}
    for group in ("observe", "targeted_v1"):
        rows = [r for r in results if r["policy"] == group]
        summaries[group] = {
            key: {
                "median": statistics.median(values),
                "p95_nearest_rank": sorted(values)[math.ceil(0.95 * len(values)) - 1],
            }
            for key in (
                "wall_ms",
                "logical_coding_requests",
                "serialized_input_bytes",
                "completed_turns",
            )
            if (values := [r[key] for r in rows])
        }
    report = {
        "method": (
            "Three alternating pairs of an interrupted localized edit. Each arm starts "
            "with a fresh journal and workspace. The installed image is warm. "
            "The same deterministic local adapter requests a source page only when the "
            "current anchor is absent. Frozen native QA checks the public and denial "
            "paths. Each arm starts with the same two actual failures of the public "
            "assertion on the unchanged source. Their shared setup time is separate."
        ),
        "limits": (
            "Local fixture only. Provider latency, semantic performance and tokens "
            "are unmeasured. Three observations per arm give an exploratory p95."
        ),
        "image_id": image,
        "context_target_tokens": settings.AIAE_BUILD_AGENT_CONTEXT_TOKENS,
        "remote_provider_calls": 0,
        "shared_failing_preflight_ms": [r.latency_ms for r in prior],
        "activation": (
            "AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS lists project UUIDs opted into "
            "targeted_v1. Other projects use observe mode."
        ),
        "reported_input_tokens": None,
        "reported_cached_input_tokens": None,
        "reported_output_tokens": None,
        "summaries": summaries,
        "runs": results,
    }
    output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args().output))
