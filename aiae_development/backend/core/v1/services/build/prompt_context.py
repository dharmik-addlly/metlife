"""Render build instructions and scope approved evidence for model requests.

Prompt formatting and evidence filtering are shared by coding, runtime selection,
and review without depending on any generation or review workflow.
"""

import json
import re
from dataclasses import replace
from html.parser import HTMLParser

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIRequest
from model.api.v1.build_runtime import BuildRuntimeProfile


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
    return (
        "## Selected runtime contract\n"
        + public_profile.model_dump_json(indent=2)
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
