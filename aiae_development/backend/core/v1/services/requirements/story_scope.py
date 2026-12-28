"""Choose planning effort and restrict review reuse to verified inventories.

Keep all decisions, business rules and original links in the approved context.
"""

import re
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review import source_need_inventory
from core.v1.services.agents.runtime.schemas import RequirementsBaselineOutput
from core.v1.services.context.package_revision import saved_package

_NEED = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b")
_SUPPORTED_ID = re.compile(r"^- \*\*Supported:\*\* ([A-Z][A-Z0-9_]*-\d+)\b", re.M)
_REGISTER = "## Source register\n"


def unchanged_assumptions(
    sources: tuple[AISource, ...], assumptions: list[str]
) -> bool:
    """Allow overlap only for verbatim assumptions in a closed, approved package."""
    contexts = [
        source.content for source in sources if source.category == "context_package"
    ]
    if len(contexts) != 1 or not isinstance(contexts[0], str):
        return False
    package = saved_package(contexts[0])
    if package is None:
        return False
    approved = set()
    for section in package.sections:
        for row in section.statements:
            if row.classification == "open_item":
                return False
            if row.classification == "assumption":
                approved.add(row.text)
    return (
        bool(approved)
        and len(approved) == len(assumptions)
        and approved == set(assumptions)
    )


def bounded_context_draft(
    request: AIRequest, byte_limit: int, *, allow_open: bool = False
) -> bool:
    """Bound the first planning pass. Open decisions still need independent review."""
    if request.recovery or len(request.sources) != 1:
        return False
    source = request.sources[0]
    text = source.content
    return (
        source.category == "context_package"
        and isinstance(text, str)
        and text.startswith("# Context Package\n")
        and text.count(_REGISTER) == 1
        and "- **Supported:** " in text
        and (
            allow_open
            or ("**Open item:**" not in text and "**Assumption:**" not in text)
        )
        and len(text.encode()) + sum(len(m.text.encode()) for m in request.messages)
        <= byte_limit
    )


def explicit_context_ids(sources: tuple[AISource, ...]) -> set[str]:
    """List IDs at the start of supported claims, including acceptance examples."""
    return {
        key
        for source in sources
        if source.category == "context_package" and isinstance(source.content, str)
        for key in _SUPPORTED_ID.findall(source.content.partition(_REGISTER)[0])
    }


def small_story_inventory(request: AIRequest) -> set[str]:
    """Return explicit source IDs only for a simple first draft, else fail closed."""
    if request.recovery or len(request.sources) != 1:
        return set()
    source = request.sources[0]
    text = source.content
    if (
        source.category != "context_package"
        or not isinstance(text, str)
        or len(text) > 16_000
        or not text.startswith("# Context Package\n")
        or text.count(_REGISTER) != 1
        or text.count("- Source: ") != 1
        or text.count("- **Supported:** ") > 60
        or "**Open item:**" in text
        or len(request.messages) > 4
        or sum(len(m.text) for m in request.messages) > 2400
    ):
        return set()
    rows = _SUPPORTED_ID.findall(text)
    ids = set(rows)
    if (
        not 1 <= len(ids) <= 16
        or len(rows) != len(ids)
        or set(source_need_inventory(request.sources)) != ids
        or not all(re.fullmatch(r"(?:BR|FR|NFR)-\d+", key) for key in ids)
    ):
        return set()
    return ids


def compact_sources(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Keep every fact and alias only repeated citations in approved Context."""
    return tuple(map(compact_context_citations, sources))


def writer_sources(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Share the default status on a canonical Context copy for one story."""
    if len(sources) != 1 or sources[0].category != "context_package":
        return sources
    source = sources[0]
    text = source.content
    if not isinstance(text, str) or text.count("- **Supported:** ") < 10:
        return sources
    try:
        if saved_package(text) is None:
            return sources
    except ValueError:
        return sources
    body, register, citations = text.partition(_REGISTER)
    header = "All unlabelled bullets before the source register are **Supported**."
    compact = re.sub(r"(?m)^- \*\*Supported:\*\* ", "- ", body)
    compact = compact.replace(
        "# Context Package\n", f"# Context Package\n\n{header}\n", 1
    )
    return (replace(source, content=compact + register + citations),)


def covers_inventory(ids: set[str], outcomes: list[str]) -> bool:
    """Require meaningful outcomes with known IDs and complete collective coverage."""
    covered = set()
    for text in outcomes:
        keys = set(_NEED.findall(text))
        if not keys or not keys <= ids or not re.search(r"\w{3,}", _NEED.sub("", text)):
            return False
        covered.update(keys)
    return bool(ids) and covered == ids


def simple_baseline(request: AIRequest, output: RequirementsBaselineOutput) -> bool:
    """Reserve normal review reasoning for bounded, fully traced, resolved stories."""
    if output.open_questions or len(output.requirements) > 5:
        return False
    scenarios = [s for item in output.requirements for s in item.acceptance_scenarios]
    if len(scenarios) > 24 or any(
        s.scenario_type in {"consent", "recovery"} or s.coverage_status != "specified"
        for s in scenarios
    ):
        return False
    return covers_inventory(
        small_story_inventory(request),
        [
            " ".join(
                [item.description, *(d.detail for d in item.implementation_details)]
            )
            for item in output.requirements
        ],
    )
