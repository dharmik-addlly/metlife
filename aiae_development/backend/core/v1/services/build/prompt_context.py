"""Render build instructions and scope approved evidence for model requests.

Prompt formatting and evidence filtering are shared by coding, runtime selection,
and review without depending on any generation or review workflow.
"""

import json
import re
from dataclasses import replace
from html.parser import HTMLParser

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.requirements.case_baseline import case_sections
from model.api.v1.build_runtime import BuildRuntimeProfile


def native_acceptance_instruction(profile: BuildRuntimeProfile) -> str:
    """Describe the runner's evidence channels without exposing settings."""
    if profile.acceptance_server:
        boundary = render_prompt(
            "build/prompt_context_messages",
            "isolated_http_acceptance",
            developer_reports=json.dumps(profile.developer_reports),
        )
    else:
        boundary = render_prompt(
            "build/prompt_context_messages", "in_process_acceptance"
        )
    if profile.acceptance_server and profile.id in {"react-fastapi", "python-browser"}:
        boundary += "\n\n" + render_prompt(
            "build/prompt_context_messages", "isolated_browser_acceptance"
        )
    return (
        boundary
        + "\n\n"
        + render_prompt("build/prompt_context_messages", "external_service_evidence")
    )


def runtime_instruction(profile: BuildRuntimeProfile | None) -> str:
    """Provide the actual stack contract to the coder, verifier and reviewer."""
    if profile is None:
        return load_agent_prompt(AgentPromptName.BUILD_PYTHON_STDLIB)
    public_profile = profile.model_copy(
        update={
            "environment": {
                key: "Supplied by the runner at execution"
                if re.search(r"(?:^|_)(?:SECRET|PASSWORD|TOKEN|KEY)$", key, re.I)
                else value
                for key, value in profile.environment.items()
            }
        }
    )
    runtime = render_prompt(
        "build/prompt_context_messages",
        "runtime_instruction",
        model_dump_json_indent=public_profile.model_dump_json(indent=2),
        profile_id=profile.id,
    )
    acceptance = native_acceptance_instruction(profile)
    if profile.acceptance_server and profile.id == "react-fastapi":
        acceptance += "\n\n" + render_prompt(
            "build/prompt_context_messages", "isolated_privileged_account"
        )
    return f"{runtime}\n\n{acceptance}"


_VISUAL_REFERENCE_LIMIT = 12_000


class _PrototypeStyles(HTMLParser):
    """Read stylesheet text while ignoring HTML, scripts and HTML comments."""

    def __init__(self) -> None:
        """Initialize the stylesheet collection and element state."""
        super().__init__()
        self.styles: list[str] = []
        self.in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Start collecting text only inside a style element."""
        if tag == "style":
            self.in_style = True

    def handle_endtag(self, tag: str) -> None:
        """Stop collecting stylesheet text when its element closes."""
        if tag == "style":
            self.in_style = False

    def handle_data(self, data: str) -> None:
        """Keep CSS text without including page content or scripts."""
        if self.in_style:
            self.styles.append(data)


def prototype_context(
    request: AIRequest, *, include_visual_reference: bool = False
) -> AIRequest:
    """Retain the approved plan and optionally CSS evidence for visual decisions."""
    sources = []
    for source in request.sources:
        content = source.content
        if source.category == "html_prototype":
            document = json.loads(content)
            plan = {
                key: value
                for key, value in document["plan"].items()
                if key != "criterion_coverage"
            }
            context: dict[str, object] = {"plan": plan}
            if include_visual_reference and plan.get("screens"):
                styles = document.get("visual_reference_css", "")
                html = (document.get("application") or {}).get("html")
                if html:
                    parser = _PrototypeStyles()
                    parser.feed(html)
                    parser.close()
                    styles = "\n".join(parser.styles).strip()
                if styles:
                    context["visual_reference_css"] = styles[:_VISUAL_REFERENCE_LIMIT]
            content = json.dumps(context)
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def _selected_case_text(content: str, selected: set[str]) -> str:
    """Keep the original text and order of exactly the selected acceptance cases."""
    sections = case_sections(content)
    if not selected <= sections.keys():
        raise ValueError("Cannot scope the exact selected baseline cases.")
    return "\n".join(body for key, body in sections.items() if key in selected)


def _selected_fixtures(content: str, selected: set[str]) -> str:
    """Show the stored cells behind each selected case's one-based row references."""
    try:
        dataset = json.loads(content)
    except ValueError, TypeError:
        return content  # Earlier evidence can be plain text.
    if not isinstance(dataset, dict) or not isinstance(
        dataset.get("scenario_coverage"), list
    ):
        return content
    tables = {table["entity_id"]: table for table in dataset.get("tables", [])}
    coverage = []
    for case in dataset["scenario_coverage"]:
        if isinstance(case, str):
            coverage.append(case)  # Legacy narrative coverage has no stable case key.
            continue
        if case["test_id"] not in selected:
            continue
        for reference in case.get("rows", []):
            table = tables[reference["entity_id"]]
            number = reference["row"]
            if not 1 <= number <= len(table["rows"]):
                raise ValueError("Approved fixture row reference is outside its table.")
            reference["stored_values"] = dict(
                zip(table["columns"], table["rows"][number - 1], strict=True)
            )
        coverage.append(case)
    return json.dumps({**dataset, "scenario_coverage": coverage}, ensure_ascii=False)


def verification_context(
    request: AIRequest,
    selected: set[str] | None = None,
    *,
    include_visual_reference: bool = False,
) -> AIRequest:
    """Remove implementation duplication while retaining complete QA obligations."""
    sources = []
    for source in prototype_context(
        request, include_visual_reference=include_visual_reference
    ).sources:
        if source.category in {
            "implementation_plan",
            "data_mapping_feasibility",
            "data_flow_design",
        }:
            continue
        content = source.content
        if source.category == "test_case_baseline" and selected:
            content = _selected_case_text(content, selected)
        elif source.category == "synthetic_dataset" and selected:
            content = _selected_fixtures(content, selected)
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def coding_context(request: AIRequest) -> AIRequest:
    """Show cumulative active cases while retaining approved design and shared rules."""
    request = prototype_context(request, include_visual_reference=True)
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
