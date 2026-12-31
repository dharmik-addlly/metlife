"""Run a bounded, paired review trial on four embedded synthetic artifacts.

From backend: .venv/bin/python -m scripts.trial_early_reviews --output results.json
No database, project artifacts, or live workflow are used.
"""

import argparse
import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import Any
from unittest.mock import patch
from uuid import UUID

import httpx

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import (
    GeminiAIProvider,
    GeminiClient,
    _create_gemini_client,
)
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AIResult,
    AISource,
    request_metrics,
)
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    _audit_package,
)
from core.v1.services.context.permission_evidence import PermissionEvidence
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.requirements.story_generation import (
    StoryPlan,
    _complete_plan_assignments,
)
from utils.v1.enum import ArtifactClassification

SOURCE = UUID("00000000-0000-4000-8000-000000000001")
VERSION = UUID("00000000-0000-4000-8000-000000000002")


class TrialProvider:
    """Count actual sends and enforce the selected trial's dispatch ceiling."""

    route_name = "gemini"

    def __init__(self, budget: int) -> None:
        """Wrap the configured provider and enforce the trial’s HTTP send budget."""
        self.budget = budget
        self.sends = 0
        self.calls = []

        def client(**kwargs: Any) -> GeminiClient:
            """Install the budget check on every outbound generation request."""
            # HTTPX invokes this hook before *each* actual HTTP request, even if
            # a transport retry was initiated below the provider adapter.
            hooks = kwargs["http_options"].async_client_args["event_hooks"]["request"]
            hooks.insert(0, self.admit_send)
            return _create_gemini_client(**kwargs)

        self.target = GeminiAIProvider(gemini_config, client_factory=client)

    async def admit_send(self, request: httpx.Request) -> None:
        """Count each actual model dispatch before the request goes on the wire."""
        if request.url.path.endswith((":generateContent", ":streamGenerateContent")):
            if self.sends >= self.budget:
                raise RuntimeError("trial HTTP generation budget reached")
            self.sends += 1

    async def generate(self, request: AIRequest) -> AIResult:
        """Measure one review request and retain its verdict evidence."""
        if len(self.calls) >= self.budget:
            raise RuntimeError("trial call limit reached")
        request_digest = hashlib.sha256(
            json.dumps(
                [
                    request.system_instruction,
                    [(message.role, message.text) for message in request.messages],
                    [
                        (str(s.artifact_id), s.display_name, s.category, s.content)
                        for s in request.sources
                    ],
                    request.response_schema.model_json_schema(),
                    request.thinking_level,
                    request.model,
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        entry = {
            "schema": request.response_schema.__name__,
            "model": request.model,
            "thinking_level": request.thinking_level,
            "request_digest": request_digest,
        }
        self.calls.append(entry)
        metrics = {"single_dispatch": True}
        token = request_metrics.set(metrics)
        started = perf_counter()
        try:
            result = await self.target.generate(request)
            if result.output.__class__.__name__ == "ArtifactQualityReview":
                entry["coverage"] = [
                    r.model_dump(exclude_none=True) for r in result.output.coverage
                ]
            entry.update(
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
            )
            return result
        finally:
            entry.update(
                seconds=round(perf_counter() - started, 3),
                http_sends=metrics.get("generation_http_attempts", 0),
            )
            request_metrics.reset(token)


async def permission(provider: TrialProvider, flawed: bool) -> None:
    """Review a fixed, sourced grant with either correct or overbroad scope."""
    text = "Clerk may view all trays."
    if flawed:
        text = (
            "A clerk may view only assigned trays. "
            "Viewing an unassigned tray must be denied."
        )
    source = AISource(SOURCE, "policy.txt", "general_document", "text/plain", text)
    ctx = SourceContext(
        VERSION,
        "synthetic",
        (SOURCE,),
        (source,),
        (),
        (),
        ArtifactClassification.INTERNAL,
        (),
    )
    package = ContextPackageOutput.model_validate(
        {
            "sections": [
                {
                    "heading": "Access",
                    "statements": [
                        {
                            "text": "Permission · Clerk · view · all trays",
                            "classification": "supported",
                            "source_references": [str(SOURCE)],
                        }
                    ],
                }
            ]
        }
    )
    await _audit_package(
        provider,
        ContextPackageService._provider_request(ctx, ()),
        package,
        [],
        None,
        None,
        has_cases=False,
        permission_evidence=PermissionEvidence(ctx, (), ()),
    )


async def plan(provider: TrialProvider, flawed: bool, consolidated: bool) -> None:
    """Review the matched synthetic story plan and its fixed acceptance outcomes."""
    ref = f"[spec.txt | {VERSION}]"
    conditions = (
        (
            "Opening",
            "On opening the tray, show the item count.",
            "A tray exists.",
            "The user opens the tray.",
            "The tray shows the item count.",
        ),
        (
            "Closing",
            "On closing the tray, clear the search text.",
            "The search contains text.",
            "The user closes the tray.",
            "The search text is cleared.",
        ),
    )
    markdown = (
        "# Context Package\n"
        + "".join(
            f"\n## {heading}\n\n- **Supported:** {rule} {ref}\n"
            for heading, rule, *_ in conditions
        )
        + f"\n## Source register\n\n- Source: {ref}"
    )
    src = AISource(SOURCE, "context.md", "context_package", "text/markdown", markdown)
    rows, stories = [], []
    for i, (heading, rule, given, when, then) in enumerate(conditions, 1):
        rid = f"REQ-{i:03d}"
        rows.append(
            dict(
                requirement_id=rid,
                title=heading,
                outcome=rule,
                priority="must",
                priority_recommendation=None,
                source_references=[str(SOURCE)],
                context_sections=[heading],
                related_story_ids=None if flawed else [],
                unresolved_decisions=[],
            )
        )
        if flawed and i == 2:
            rule = "On closing the tray, export its contents."
            then = "The tray contents are exported."
        stories.append(
            dict(
                requirement_id=rid,
                title=heading,
                priority="must",
                description=rule,
                requirement_type="functional",
                source_references=[str(SOURCE)],
                implementation_details=[
                    dict(area="business_rule", status="specified", detail=rule)
                ],
                acceptance_scenarios=[
                    dict(
                        scenario_id=rid + "-SC-01",
                        scenario_type="positive",
                        coverage_status="specified",
                        coverage_rationale=rule,
                        title=heading,
                        given=given,
                        when=when,
                        then=then,
                    )
                ],
            )
        )
    candidate = StoryPlan(stories=rows, open_questions=[], assumptions=[])
    contract = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    request = AIRequest(
        contract,
        (),
        (src,),
        StoryPlan,
        gemini_config.GEMINI_MODEL,
        "synthetic-paired-v1",
        "medium",
    )
    if not consolidated or not _complete_plan_assignments(candidate, src, {}, set()):
        await review_artifact(
            provider,
            request,
            candidate,
            require_candidate_quotes=True,
            include_generation_contract=False,
            repair_quote_at_claimed_field=True,
            review_instruction=contract
            + "\n\n"
            + render_prompt(
                "requirements/story_generation_messages",
                "review_capability_inventory_before_story_expansion_compare",
            ),
        )
    authored = RequirementsBaselineOutput(requirements=stories)
    await review_artifact(
        provider,
        replace(request, response_schema=RequirementsBaselineOutput),
        authored,
        require_candidate_quotes=True,
        include_generation_contract=False,
        review_instruction=contract
        + (
            "\nCompare the complete baseline and its acceptance outcomes with the "
            "approved rules. Identify omissions, contradictions and unsupported "
            "obligations. Treat the source as the complete scope."
        ),
    )


def score(result: dict) -> dict:
    """Score seeded issues from the independent reviewer’s material findings."""
    totals = {}
    for row in result["runs"]:
        arm = totals.setdefault(
            row["route"],
            {
                "samples": 0,
                "incorrect_passes": 0,
                "incorrect_rejections": 0,
                "inconclusive": 0,
                "seeded_defects": 0,
                "missed_seeded_defects": 0,
                "http_sends": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "times": [],
            },
        )
        arm["samples"] += 1
        arm["times"].append(row["seconds"])
        arm["inconclusive"] += int(row["verdict"] == "inconclusive")
        arm["incorrect_passes"] += int(
            row["verdict"] == "pass" and row["expected"] == "reject"
        )
        arm["incorrect_rejections"] += int(
            row["verdict"] == "reject" and row["expected"] == "pass"
        )
        findings = " ".join(
            f["issue"].lower() for f in row.get("review", {}).get("findings", [])
        )
        assertions = {}
        if row["case"] == "context-defect":
            assertions = {
                "overbroad grant": "all trays" in findings and "assigned" in findings,
                "lost denial": "unassigned" in findings
                and any(word in findings for word in ("deny", "deni", "prohibit")),
            }
        elif row["case"] == "requirements-defect":
            assertions = {
                "invented export": "export" in findings,
                "omitted clearing": "clear" in findings and "search" in findings,
            }
        row["evidenced_defects"] = assertions
        arm["seeded_defects"] += len(assertions)
        arm["missed_seeded_defects"] += sum(
            not observed for observed in assertions.values()
        )
        for call in row["calls"]:
            for metric, key in (
                ("http_sends", "http_sends"),
                ("input_tokens", "input_tokens"),
                ("output_tokens", "output_tokens"),
            ):
                arm[metric] += call.get(key) or 0
    for arm in totals.values():
        durations = sorted(arm.pop("times"))
        arm["median_seconds"] = round(median(durations), 3)
        # Empirical nearest-rank p95 is the maximum for these small cohorts.
        arm["p95_seconds_nearest_rank"] = durations[-1]
    result["scores"] = totals
    return result


async def run(
    output: Path,
    *,
    confirm_permission: bool = False,
    replicate: bool = False,
    budget: int = 20,
) -> None:
    """Run the matched arms and persist every completed or inconclusive result."""
    provider = TrialProvider(budget)
    result = {
        "seed": "early-review-v1",
        "model": gemini_config.GEMINI_MODEL,
        "http_send_limit": budget,
        "order": "reverse cases and reverse matched arms" if replicate else "original",
        "method": (
            "Matched immutable synthetic candidates. Fixed case order with alternating "
            "arm order. Expected decisions and route names withheld from reviewer. "
            "Context uses production coverage/access audits. Requirements uses the "
            "production plan preflight and a full evidence review of fixed stories, "
            "excluding writing and graph orchestration."
        ),
        "runs": [],
    }
    try:
        matched_cases = (
            ("context", False),
            ("requirements", True),
            ("context", True),
            ("requirements", False),
        )
        if confirm_permission:
            matched_cases = matched_cases[:1]
        pairs = list(enumerate(matched_cases))
        for index, (kind, flawed) in reversed(pairs) if replicate else pairs:
            arms = (False, True) if index % 2 == 0 else (True, False)
            for consolidated in reversed(arms) if replicate else arms:
                first = len(provider.calls)
                row = {
                    "case": f"{kind}-{'defect' if flawed else 'clean'}",
                    "route": "consolidated" if consolidated else "baseline",
                    "expected": "reject" if flawed else "pass",
                }
                started = perf_counter()
                try:
                    with patch.object(
                        gemini_config, "GEMINI_CONSOLIDATE_PROVEN_REVIEWS", consolidated
                    ):
                        if kind == "context":
                            await permission(provider, flawed)
                        else:
                            await plan(provider, flawed, consolidated)
                    row["verdict"] = "pass"
                except QualityReviewError as failure:
                    row["verdict"] = "reject"
                    row["review"] = failure.review.model_dump(exclude_none=True)
                except Exception as error:
                    row.update(
                        verdict="inconclusive",
                        error=type(error).__name__,
                        code=getattr(error, "error_code", None),
                    )
                row["seconds"] = round(perf_counter() - started, 3)
                row["calls"] = provider.calls[first:]
                result["observed_http_sends"] = provider.sends
                result["runs"].append(row)
                output.write_text(json.dumps(score(result), indent=2) + "\n")
                print(
                    row["case"],
                    row["route"],
                    row["verdict"],
                    row["seconds"],
                    len(row["calls"]),
                    flush=True,
                )
                if row.get("error") == "ProviderUnavailableError" and not any(
                    call.get("input_tokens") for call in provider.calls
                ):
                    return
    finally:
        await provider.target.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--confirm-permission",
        action="store_true",
        help="Repeat the paired clean grant check with a five-call cap.",
    )
    parser.add_argument(
        "--replicate",
        action="store_true",
        help="Repeat all four pairs in reverse case and arm order with an 18-send cap.",
    )
    parser.add_argument(
        "--score-only",
        action="store_true",
        help="Score existing saved verdicts without sending any request.",
    )
    parser.add_argument(
        "--prior-results",
        type=Path,
        help="Original paired trial when running confirmation.",
    )
    args = parser.parse_args()
    if args.score_only:
        args.output.write_text(
            json.dumps(score(json.loads(args.output.read_text())), indent=2) + "\n"
        )
    else:
        if args.output.exists():
            parser.error("Use a new --output to preserve prior measurements.")
        if args.replicate and args.confirm_permission:
            parser.error("Select either --replicate or --confirm-permission.")
        budget = 18 if args.replicate else 20
        if args.confirm_permission:
            if (
                not args.prior_results
                or args.prior_results.resolve() == args.output.resolve()
            ):
                parser.error(
                    "Confirmation requires --prior-results and a separate --output."
                )
            prior = json.loads(args.prior_results.read_text())
            if (
                prior.get("seed") != "early-review-v1"
                or len(prior.get("runs", [])) != 8
            ):
                parser.error(
                    "Use the complete original matched trial for --prior-results."
                )
            previous = sum(
                c["http_sends"] for row in prior["runs"] for c in row["calls"]
            )
            budget = min(5, budget - previous)
            if budget < 1:
                parser.error("The original trial consumed the request budget.")
        asyncio.run(
            run(
                args.output,
                confirm_permission=args.confirm_permission,
                replicate=args.replicate,
                budget=budget,
            )
        )
