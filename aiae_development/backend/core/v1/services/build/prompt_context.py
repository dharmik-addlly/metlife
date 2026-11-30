"""Render build instructions and scope approved evidence for model requests.

Prompt formatting and evidence filtering are shared by coding, runtime selection,
and review without depending on any generation or review workflow.
"""

import json
import re
from dataclasses import replace

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIRequest
from model.api.v1.build_runtime import BuildRuntimeProfile


def runtime_instruction(profile: BuildRuntimeProfile | None) -> str:
    """Provide the actual stack contract to the coder, verifier and reviewer."""
    if profile is None:
        return load_agent_prompt(AgentPromptName.BUILD_PYTHON_STDLIB)
    return (
        "## Selected runtime contract\n"
        + profile.model_dump_json(indent=2)
        + "\nUse runtime_id="
        + profile.id
        + ". Native tests must write real JUnit XML to the configured paths. "
        "Commands substitute ${PROJECT}, ${WORK}, ${VERIFICATION}, "
        "${DEVELOPER_REPORT} and ${ACCEPTANCE_REPORT}. "
        "Native test processes receive AIAE_PROJECT_DIR (candidate root), "
        "AIAE_VERIFICATION_DIR (protected test root), AIAE_DEVELOPER_REPORT and "
        "AIAE_ACCEPTANCE_REPORT. PROJECT is a command placeholder, not an "
        "environment variable. Resolve candidate files with AIAE_PROJECT_DIR, "
        "never verification __file__ parents or filesystem-root aliases. "
        "The controller's Python is infrastructure; "
        "it does not prescribe the application language."
    )


def prototype_context(request: AIRequest) -> AIRequest:
    """Retain approved screen/design contracts without repeating simulation code."""
    sources = []
    for source in request.sources:
        content = source.content
        if source.category == "html_prototype":
            document = json.loads(content)
            # The approved screen inventory is the UI contract. Simulation code is
            # not an API implementation and must not bias executable acceptance.
            content = json.dumps(
                {
                    "plan": {
                        key: value
                        for key, value in document["plan"].items()
                        if key != "criterion_coverage"
                    }
                }
            )
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def _selected_case_text(content: str, selected: set[str]) -> str:
    """Keep the original text and order of exactly the selected acceptance cases."""
    blocks = re.split(r"(?m)^(?=(?:#{1,6}\s+)?TC-\d{3,}\b)", content)
    scoped = "\n".join(
        block
        for block in blocks
        if (match := re.search(r"\bTC-\d{3,}\b", block)) and match[0] in selected
    )
    if set(re.findall(r"(?m)^(?:#{1,6}\s+)?(TC-\d{3,})\b", scoped)) != selected:
        raise ValueError("Cannot scope the exact selected baseline cases.")
    return scoped


def verification_context(
    request: AIRequest, selected: set[str] | None = None
) -> AIRequest:
    """Remove implementation duplication while retaining complete QA obligations."""
    sources = []
    for source in prototype_context(request).sources:
        if source.category in {
            "implementation_plan",
            "data_mapping_feasibility",
            "data_flow_design",
        }:
            continue
        content = source.content
        if source.category == "test_case_baseline" and selected:
            content = _selected_case_text(content, selected)
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def coding_context(request: AIRequest) -> AIRequest:
    """Show cumulative active cases while retaining approved design and shared rules."""
    request = prototype_context(request)
    scope = next((s for s in request.sources if s.category == "build_task_scope"), None)
    if scope is None:
        return request
    selected = set(json.loads(str(scope.content))["active_test_ids"])
    if not selected:
        raise ValueError("Feature coding context requires active acceptance cases")
    scoped = {
        s.artifact_id: _selected_case_text(s.content, selected)
        for s in request.sources
        if s.category == "test_case_baseline"
    }
    return replace(
        request,
        sources=tuple(
            replace(source, content=scoped[source.artifact_id])
            if source.category == "test_case_baseline"
            else source
            for source in request.sources
        ),
    )
