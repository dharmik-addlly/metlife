"""Single governed agent-stream API tests."""

import re
from collections.abc import Sequence

from core.v1.services.agents.provider_contracts import AIRequest, AIResult
from core.v1.services.agents.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    UnderstandingOutput,
    UnderstandingSectionOutput,
    UnderstandingStatementOutput,
)


class LifecycleProvider:
    def __init__(self, results: Sequence[AIResult]) -> None:
        self.results = list(results)
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        self.requests.append(request)
        result = self.results.pop(0)
        if not isinstance(result.output, ContextPackageOutput):
            return result
        match = re.search(
            r"\[Understanding \| ([0-9a-f-]+)\]",
            request.messages[-1].text,
        )
        if match is None:
            raise AssertionError("Understanding reference was not supplied")
        reference = f"Understanding | {match.group(1)}"
        output = result.output.model_copy(deep=True)
        for section in output.sections:
            for statement in section.statements:
                statement.source_references = [
                    reference if value == "CURRENT_UNDERSTANDING" else value
                    for value in statement.source_references
                ]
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
        response_hash=marker * 64,
    )


def _understanding_result(text: str) -> AIResult:
    return _agent_result(
        UnderstandingOutput(
            sections=[
                UnderstandingSectionOutput(
                    heading="Scope",
                    statements=[
                        UnderstandingStatementOutput(
                            text=text,
                            classification="assumption",
                            source_references=[],
                        )
                    ],
                )
            ]
        ),
        "u",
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
                            source_references=(
                                []
                                if heading in {"Assumptions", "Open items"}
                                else ["CURRENT_UNDERSTANDING"]
                            ),
                        )
                    ],
                )
                for heading in headings
            ]
        ),
        "p",
    )
