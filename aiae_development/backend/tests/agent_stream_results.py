"""Single governed agent-stream API tests."""

import hashlib
import json
import re
from collections.abc import Sequence
from os.path import commonprefix

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from core.v1.services.agents.runtime.schemas import (
    BusinessUATView,
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    RequirementImplementationDetailOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    RequirementScenarioOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
)


class LifecycleProvider:
    def __init__(self, results: Sequence[AIResult]) -> None:
        self.results = list(results)
        self.requests: list[AIRequest] = []
        self.planned_result = None

    async def generate(self, request: AIRequest) -> AIResult:
        from core.v1.services.planning.schemas import (
            TestPrerequisite,
            TestPrerequisites,
        )
        from core.v1.services.planning.test_dependencies import case_sections

        if request.response_schema is TestPrerequisites:
            self.requests.append(request)
            outcomes = json.loads(
                next(
                    s.content
                    for s in request.sources
                    if s.category == "implementation_task_outcomes"
                )
            )
            root = next(t["task_id"] for t in outcomes if not t["depends_on"])
            cases = case_sections(
                str(
                    next(
                        s.content
                        for s in request.sources
                        if s.category == "test_case_baseline"
                    )
                )
            )
            return _agent_result(
                TestPrerequisites(
                    cases=[
                        TestPrerequisite(
                            test_id=key,
                            test_quote=body.splitlines()[0],
                            required_task_ids=[root],
                            reason="Fixture prerequisite",
                        )
                        for key, body in cases.items()
                    ]
                ),
                "d",
            )
        from core.v1.services.planning.schemas import PlanningObligations

        if request.response_schema is PlanningObligations:
            self.requests.append(request)
            return _agent_result(
                PlanningObligations(
                    criteria=[
                        source
                        for task in self.results[0].output.tasks
                        for source in task.source_criteria
                    ]
                ),
                "o",
            )
        from core.v1.services.agents.runtime.quality_review_models import (
            ArtifactQualityReview,
            SubjectReview,
        )

        if request.response_schema is SubjectReview and not (
            self.results and isinstance(self.results[0].output, SubjectReview)
        ):
            keys = next(
                json.loads(m.text.split("Coverage subjects: ", 1)[1])
                for m in request.messages
                if "Coverage subjects: " in m.text
            )
            return _agent_result(
                SubjectReview(
                    coverage=[
                        dict(
                            evidence=key,
                            status="covered",
                            explanation="Fixture covers the supplied claim.",
                        )
                        for key in keys
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "q",
            )

        if request.response_schema is ArtifactQualityReview:
            candidate = json.loads(request.sources[-1].content)
            from core.v1.services.agents.runtime.quality_review import (
                _candidate_locations,
                _text_values,
            )

            locations = _candidate_locations(candidate)
            if "sections" in candidate:
                locations = {
                    key: value
                    for key, value in locations.items()
                    if key.endswith("/text")
                }
            location, quote = next(
                (path, value)
                for path, item in locations.items()
                if path
                for value in _text_values(item)
                if value.strip()
            )
            required = next(
                (
                    json.loads(m.text.split("Required coverage IDs: ", 1)[1])
                    for m in reversed(request.messages)
                    if "Required coverage IDs: " in m.text
                ),
                None,
            )
            subjects = next(
                (
                    json.loads(m.text.split("Coverage subjects: ", 1)[1])
                    for m in request.messages
                    if "Coverage subjects: " in m.text
                ),
                {},
            )
            need_ids = required or re.findall(
                r"\bREQ-\d{3,}-SC-\d{2,}\b", request.messages[-1].text
            )
            review_keys = list(dict.fromkeys([*subjects, *need_ids]))
            # A positive reviewer fixture must cite behavior owned by the
            # subject, even when the first serialized field is a title or ID.
            if "screens" in candidate and candidate.get("coverage"):
                for i, entry in enumerate(candidate["coverage"]):
                    if entry:
                        location, quote = f"/coverage/{i}/rationale", entry["rationale"]
                        subjects.setdefault(entry["requirement_id"], (location, quote))
            for i, item in enumerate(candidate.get("requirements", ())):
                if not isinstance(item, dict) or "description" not in item:
                    continue
                location, quote = f"/requirements/{i}/description", item["description"]
                subjects.setdefault(item["requirement_id"], (location, quote))
                for j, scenario in enumerate(item.get("acceptance_scenarios", ())):
                    if isinstance(scenario, dict):
                        subjects.setdefault(
                            scenario["scenario_id"],
                            (
                                f"/requirements/{i}/acceptance_scenarios/{j}/then",
                                scenario["then"],
                            ),
                        )
            for i, case in enumerate(candidate.get("cases", ())):
                if not isinstance(case, dict) or "expected_result" not in case:
                    continue
                location, quote = f"/cases/{i}/expected_result", case["expected_result"]
                for key in (
                    *case.get("scenario_ids", ()),
                    *case.get("requirement_ids", ()),
                ):
                    subjects.setdefault(key, (location, quote))
            if "decisions" in candidate and any(
                key.startswith("ARCH-QUESTION-") for key in review_keys
            ):
                records = {
                    key: answer
                    for message in request.messages
                    for key, _, answer in message.decision_records
                }
                for message in request.messages:
                    if not message.text.startswith(
                        "Questions on saved Architecture artifact "
                    ):
                        continue
                    for key, row in json.loads(message.text.splitlines()[1]).items():
                        for i, value in enumerate(candidate["decisions"]):
                            if value == records.get(row["exact_answer_id"]):
                                subjects[key] = (f"/decisions/{i}", value)
                        for i, value in enumerate(candidate["unresolved_inputs"]):
                            if value == row["question"]:
                                subjects[key] = (f"/unresolved_inputs/{i}", value)
            if "start_step_id" in candidate:
                for i, step in enumerate(candidate["steps"]):
                    for key in review_keys:
                        if key.partition("-SC-")[0] in step["requirement_ids"]:
                            subjects.setdefault(
                                key, (f"/steps/{i}/description", step["description"])
                            )
            if (
                any('"case_paths":' in m.text for m in request.messages)
                and "files" in candidate
            ):
                from core.v1.services.build.schemas import VerificationSuite
                from core.v1.services.build.verification_integrity import (
                    verification_case_citations,
                    verification_case_references,
                )

                suite = VerificationSuite.model_validate(candidate)
                citations = verification_case_citations(suite, set(need_ids))
                refs = verification_case_references(
                    suite, set(need_ids), citations=citations
                )
                for key, body in citations.items():
                    subjects[key] = next(iter(refs.get(key, {}).values()), body)
            return _agent_result(
                ArtifactQualityReview(
                    decision_checks=[],
                    coverage=[
                        dict(
                            evidence=evidence,
                            candidate_location=subjects.get(
                                evidence, (location, quote)
                            )[0],
                            status="covered",
                            candidate_quote=subjects.get(evidence, (location, quote))[
                                1
                            ],
                            explanation="Fixture covers its evidence",
                        )
                        for evidence in review_keys or ["Fixture evidence"]
                    ],
                    findings=[],
                ),
                "q",
            )
        from core.v1.services.requirements.story_generation import (
            PlannedStory,
            StoryPlan,
        )

        if request.response_schema is StoryPlan:
            if request.prompt_version != "story-plan-review-v1":
                self.planned_result = self.results.pop(0)
            baseline = self.planned_result.output
            return _agent_result(
                StoryPlan(
                    stories=[
                        PlannedStory(
                            priority="must",
                            priority_recommendation="Enables the main workflow.",
                            requirement_id=item.requirement_id,
                            title=item.title,
                            outcome=item.description,
                            source_references=item.source_references,
                            unresolved_decisions=[],
                            answer_ids=[
                                answer_id
                                for message in request.messages
                                for answer_id, _, _ in message.decision_records
                            ],
                        )
                        for item in baseline.requirements
                    ],
                    assumptions=baseline.assumptions,
                    open_questions=baseline.open_questions,
                ),
                "p",
            )
        if request.response_schema is RequirementOutput and self.planned_result:
            self.requests.append(request)
            planned_id = re.search(
                r'"requirement_id":"(REQ-[0-9]+)"', request.messages[-1].text
            ).group(1)
            from dataclasses import replace

            return replace(
                self.planned_result,
                output=next(
                    item
                    for item in self.planned_result.output.requirements
                    if item.requirement_id == planned_id
                ),
            )
        self.requests.append(request)
        result = self.results.pop(0)
        from model.api.v1.code_change import BuildOutcomeCheck, CodeReviewAssessment

        if (
            isinstance(result.output, CodeReviewAssessment)
            and result.output.verdict == "ready"
        ):
            catalog = next(
                (
                    m.text.split("Build outcome catalog: ", 1)[1]
                    for m in request.messages
                    if "Build outcome catalog: " in m.text
                ),
                None,
            )
            if catalog and not result.output.outcome_checks:
                message = request.messages[0].text
                source = json.JSONDecoder().raw_decode(message[message.index("{") :])[0]
                files = {f["path"]: f["content"] for f in source["files"]}
                for key, row in json.loads(catalog).items():
                    path = next(p for p in row["paths"] if p in files)
                    result.output.outcome_checks.append(
                        BuildOutcomeCheck(
                            outcome_id=key,
                            status="supported",
                            path=path,
                            quote=next(
                                line
                                for line in files[path].splitlines()
                                if line.strip()
                            ),
                            rationale="Fixture reviews current source.",
                        )
                    )
        from core.v1.services.delivery_stages.fixture_repair import (
            SyntheticDatasetRevision,
        )
        from core.v1.services.delivery_stages.schemas import SyntheticDataset
        from core.v1.services.prototype.application_revision import (
            HtmlEdit,
            PrototypeApplicationRevision,
            PrototypePlanRevision,
        )
        from core.v1.services.prototype.schemas import (
            PrototypeApplication,
            PrototypePlan,
        )

        if request.response_schema is PrototypePlanRevision and isinstance(
            result.output, PrototypePlan
        ):
            old = PrototypePlan.model_validate_json(
                request.messages[-1].text.split("Current plan:\n", 1)[1]
            )
            edits = result.output.model_dump(exclude_none=True)
            for key, value in old.model_dump().items():
                if edits.get(key) == value:
                    edits.pop(key, None)
            if "screens" in edits:
                edits["screens"] = [
                    s for s in result.output.screens if s not in old.screens
                ]
            return _agent_result(
                PrototypePlanRevision(
                    plan_sha256=hashlib.sha256(
                        old.model_dump_json().encode()
                    ).hexdigest(),
                    **edits,
                ),
                "p",
            )

        if request.response_schema is SyntheticDatasetRevision and isinstance(
            result.output, SyntheticDataset
        ):
            base = json.JSONDecoder().raw_decode(
                request.messages[-1].text.split(
                    "Current dataset, supplied as data for repair:\n", 1
                )[1]
            )[0]
            # Reconstruct a complete numbered catalog before binding the mock
            # revision. A projection with hidden rows cannot reproduce the hash.
            for table in base["tables"]:
                if isinstance(table["rows"], dict):
                    count = table.pop("row_count")
                    if len(table["rows"]) != count:
                        raise ValueError("Expected a complete fixture catalog")
                    table["rows"] = [table["rows"][str(i + 1)] for i in range(count)]
            old = SyntheticDataset.model_validate(base)
            old_tables = {table.entity_id: table for table in old.tables}
            old_cases = {case.test_id: case for case in old.scenario_coverage}
            return _agent_result(
                SyntheticDatasetRevision(
                    dataset_sha256=hashlib.sha256(
                        old.model_dump_json().encode()
                    ).hexdigest(),
                    tables=[
                        table
                        for table in result.output.tables
                        if old_tables.get(table.entity_id) != table
                    ],
                    scenario_coverage=[
                        case
                        for case in result.output.scenario_coverage
                        if old_cases.get(case.test_id) != case
                    ],
                    limitations=result.output.limitations
                    if result.output.limitations != old.limitations
                    else None,
                ),
                "s",
            )

        if request.response_schema is PrototypeApplicationRevision and isinstance(
            result.output, PrototypeApplication
        ):
            old = request.messages[-1].text.split(
                "The exact HTML begins on the next line. "
                "Copy anchors from this text and apply ordinary JSON escaping "
                "once when encoding the response.\n",
                1,
            )[1]
            new = result.output.html
            if new == old:
                new = new.replace("</body>", "<!-- fixture revision -->\n</body>", 1)
            # Represent the fixture change with a single unique local anchor.
            start = len(commonprefix([old, new]))
            end = len(commonprefix([old[::-1], new[::-1]]))
            end = min(end, len(old) - start, len(new) - start)
            while start and old.count(old[start : len(old) - end]) != 1:
                start -= 1
            return _agent_result(
                PrototypeApplicationRevision(
                    html_sha256=hashlib.sha256(old.encode()).hexdigest(),
                    edits=[
                        HtmlEdit(
                            old_text=old[start : len(old) - end],
                            new_text=new[start : len(new) - end],
                        )
                    ],
                ),
                "p",
            )
        if not isinstance(result.output, ContextPackageOutput):
            return result
        messages = "\n".join(message.text for message in request.messages)
        reference = next(
            (
                match.group(1)
                for label in (
                    "Understanding",
                    "Conversation answer",
                    "Conversation note",
                )
                if (match := re.search(r"\[" + label + r" \| ([0-9a-f-]+)\]", messages))
            ),
            str(request.sources[0].artifact_id) if request.sources else None,
        )
        if reference is None:
            raise AssertionError(
                "No authorized Context evidence reference was supplied"
            )
        output = result.output.model_copy(deep=True)
        for section in output.sections:
            for statement in section.statements:
                statement.source_references = [
                    reference if value == "CONTEXT_EVIDENCE" else value
                    for value in statement.source_references
                ]
        from core.v1.services.context.package_revision import (
            PackageRevision,
            StatementEdit,
        )

        if issubclass(request.response_schema, PackageRevision):
            base = json.JSONDecoder().raw_decode(
                request.messages[-1].text.split("exact statement anchors:\n", 1)[1]
            )[0]
            old = {
                row["heading"]: row["statements"][0]["text"] for row in base["sections"]
            }
            output = request.response_schema(
                edits=[
                    StatementEdit(
                        heading=row.heading,
                        old_text=old.get(row.heading),
                        statement=row.statements[0],
                    )
                    for row in output.sections
                    if row.statements and row.statements[0].text != old.get(row.heading)
                ]
            )
        return AIResult(
            output=output,
            provider=result.provider,
            model=result.model,
            input_token_count=result.input_token_count,
            output_token_count=result.output_token_count,
            latency_ms=result.latency_ms,
            response_hash=result.response_hash,
        )

    async def aclose(self) -> None:
        return None


def _agent_result(output: object, marker: str) -> AIResult:
    return AIResult(
        output=output,
        provider="fake-provider",
        model="gemini-test",
        input_token_count=12,
        output_token_count=8,
        latency_ms=4,
        response_hash=(
            marker * 64
            if len(marker) == 1
            else hashlib.sha256(marker.encode()).hexdigest()
        ),
    )


def _package_result(suffix: str) -> AIResult:
    headings = (
        "Goal",
        "Scope",
        "Journeys",
        "Sources and fields",
        "Channels",
        "Rules",
        "Handoff",
        "Measures",
        "Assumptions",
        "Open items",
    )
    return _agent_result(
        ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            text=f"Confirm {heading.lower()} {suffix}.",
                            classification=(
                                "assumption"
                                if heading == "Assumptions"
                                else "open_item"
                                if heading == "Open items"
                                else "supported"
                            ),
                            source_references=["CONTEXT_EVIDENCE"],
                        )
                    ],
                )
                for heading in headings
            ]
        ),
        "p",
    )


def requirements_result(context_artifact_id: object) -> AIResult:
    return _agent_result(
        RequirementsBaselineOutput(
            requirements=[
                RequirementOutput(
                    requirement_id="REQ-001",
                    title="Consent-based lead contact",
                    description=(
                        "As an advisor, I want contact to require valid consent, "
                        "so that only permitted India leads are contacted."
                    ),
                    requirement_type="control",
                    priority="must",
                    implementation_details=[
                        RequirementImplementationDetailOutput(
                            area="business_rule",
                            detail="Require valid consent before scheduling contact.",
                            status="specified",
                        )
                    ],
                    dependencies=[],
                    acceptance_scenarios=[
                        RequirementScenarioOutput(
                            scenario_id=f"REQ-001-SC-{index:02d}",
                            scenario_type=category,
                            coverage_status="specified",
                            coverage_rationale="The approved consent rule covers it.",
                            title=f"{category.title()} consent handling",
                            given="A lead and its consent state are available.",
                            when="An advisor attempts to schedule contact.",
                            then="The consent rule produces the documented outcome.",
                        )
                        for index, category in enumerate(
                            ("positive", "negative", "boundary", "edge"), 1
                        )
                    ],
                    exclusions=["Non-India leads"],
                    source_references=[str(context_artifact_id)],
                )
            ]
        ),
        "r",
    )


def test_cases_result() -> AIResult:
    categories = (
        "positive",
        "negative",
        "boundary",
        "edge",
        "failure",
        "consent",
        "permission",
        "recovery",
    )
    return _agent_result(
        TestCaseBaselineOutput(
            cases=[
                TestCaseOutput(
                    case_id=f"TC-{index:03}",
                    requirement_ids=["REQ-001"],
                    scenario_ids=[f"REQ-001-SC-{min(index, 4):02d}"],
                    title=f"Consent control: {category}",
                    category=category,
                    preconditions=["The lead has no valid consent."],
                    steps=["Attempt to schedule a contact."],
                    expected_result="No contact is scheduled and the reason is logged.",
                    mandatory=True,
                    audience="business",
                    business_workflow="Consent workflow",
                    business_uat=BusinessUATView(
                        scenario="Schedule a contact without valid consent",
                        steps=["Attempt to schedule a contact."],
                        expected_result="No contact is scheduled.",
                    ),
                )
                for index, category in enumerate(categories, 1)
            ]
        ),
        "t",
    )
