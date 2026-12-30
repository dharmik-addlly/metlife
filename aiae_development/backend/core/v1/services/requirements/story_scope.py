"""Choose planning effort and restrict review reuse to verified inventories.

Keep all decisions, business rules and original links in the approved context.
"""

import re
from dataclasses import replace

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review import source_need_inventory
from core.v1.services.agents.runtime.schemas import RequirementsBaselineOutput
from core.v1.services.context.context_records import stable_rule_ids
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.source_inventory import CASE_ROW_ID

_NEED = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b")
_SUPPORTED_ID = re.compile(r"^- \*\*Supported:\*\* ([A-Z][A-Z0-9_]*-\d+)\b", re.M)
_REGISTER = "## Source register\n"
WORKSHEET_CASE = re.compile(
    r"^([A-Z][A-Z0-9_]*-\d+|[A-Z]+\d+): [^:·\n]+: .+ · [^:·\n]+: "
)


def package_decisions(source: AISource) -> tuple[AIMessage, ...]:
    """Index only decisions cited in the approved package, without replaying chat."""
    if source.category != "context_package" or not isinstance(source.content, str):
        return ()
    package = saved_package(source.content)
    if package is None:
        return ()
    # The parser resolves aliases from the register. Keep the statement text
    # in the source once. The planner and reviewer still require each answer ID.
    answer_ids = set(
        re.findall(
            r"(?m)^- Formal answer: (?:\[source \d+\] )?\[Conversation answer \| "
            r"([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})\]$",
            source.content.partition(_REGISTER)[2],
        )
    )
    links: dict[str, list[str]] = {}
    for section in package.sections:
        for row in section.statements:
            for ref in row.source_references:
                if ref in answer_ids:
                    links.setdefault(ref, []).append(section.heading)
    return tuple(
        AIMessage(
            "user",
            render_prompt(
                "requirements/story_generation_messages", "package_answer", key=key
            ),
            decision_records=(
                (key, "Context Package", ", ".join(dict.fromkeys(headings))),
            ),
        )
        for key, headings in links.items()
    )


def section_keys_for(sources: tuple[AISource, ...]) -> dict[str, str]:
    """Give the planner unambiguous short names for large, structured packages."""
    if len(sources) != 1 or sources[0].category != "context_package":
        return {}
    text = sources[0].content
    if (
        not isinstance(text, str)
        or len(text.encode()) < 16_000
        or not text.startswith("# Context Package\n")
        or text.count(_REGISTER) != 1
    ):
        return {}
    names = [line[3:] for line in text.splitlines() if line.startswith("## ")]
    if (
        len(names) < 4
        or names[-1] != "Source register"
        or len(set(names)) != len(names)
        or any(not name.strip() or re.fullmatch(r"SEC[0-9]+", name) for name in names)
    ):
        return {}
    return {f"SEC{i}": name for i, name in enumerate(names[:-1], 1)}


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
    ids = set()
    for source in sources:
        if source.category != "context_package" or not isinstance(source.content, str):
            continue
        body = source.content.partition(_REGISTER)[0]
        ids.update(_SUPPORTED_ID.findall(body))
        for line in body.splitlines():
            if line.startswith("- **Supported:** ") and (
                case := CASE_ROW_ID.match(line.removeprefix("- **Supported:** "))
            ):
                ids.add(case[1])
    return ids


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


def statement_headings(
    sources: tuple[AISource, ...],
    context_rules: tuple[tuple[int, str, int], ...] = (),
) -> dict[int, tuple[str, int]]:
    """Use compact rule aliases. Line offsets only identify the bytes to copy."""
    if len(sources) != 1 or sources[0].category != "context_package":
        return {}
    text = sources[0].content
    if not isinstance(text, str) or text.count(_REGISTER) != 1:
        return {}
    try:
        package = saved_package(text)
    except ValueError:
        return {}
    if not package or len({s.heading for s in package.sections}) != len(
        package.sections
    ):
        return {}
    # Keep linked permission rows, named rules and their surrounding exceptions
    # together. Do not narrow sections containing any unresolved evidence.
    eligible = {
        section.heading
        for section in package.sections
        if len(section.statements) > 1
        and (
            all(WORKSHEET_CASE.match(row.text) for row in section.statements)
            or all(not _NEED.match(row.text) for row in section.statements)
        )
        and all(
            row.classification == "supported" and row.permission is None
            for row in section.statements
        )
    }
    identities = {}
    if context_rules:
        # The caller binds the verified record to this exact source. Check
        # the complete layout before accepting any stored line coordinates.
        layout = []
        heading = ""
        for number, line in enumerate(text.partition(_REGISTER)[0].splitlines(), 1):
            if line.startswith("## "):
                heading = line[3:]
            elif line.startswith("- **"):
                layout.append((heading, number))
        if layout == [(name, n) for _, name, n in context_rules]:
            identities = {n: uid for uid, _, n in context_rules}
    if not identities:
        identities = stable_rule_ids(text, package=package)
    if not identities:
        return {}
    # Two tokens per numeric alias. Prefer the full IDs to a collision.
    aliases = {n: 100000 + uid % 900000 for n, uid in identities.items()}
    if len(set(aliases.values())) != len(aliases):
        aliases = identities
    heading = None
    result = {}
    for number, line in enumerate(text.partition(_REGISTER)[0].splitlines(), 1):
        if line.startswith("## "):
            heading = line[3:]
        elif heading in eligible and line.startswith("- **Supported:** "):
            if number not in aliases:
                return {}
            result[aliases[number]] = (heading, number)
    return result


def numbered_plan_sources(
    sources: tuple[AISource, ...],
    context_rules: tuple[tuple[int, str, int], ...] = (),
    *,
    headings: dict[int, tuple[str, int]] | None = None,
) -> tuple[AISource, ...]:
    """Use inline list numbers for routing without repeating the source text."""
    if headings is None:
        headings = statement_headings(sources, context_rules)
    if not headings:
        return sources
    source = sources[0]
    lines = source.content.splitlines(keepends=True)
    for uid, (_, number) in headings.items():
        lines[number - 1] = f"{uid}. {lines[number - 1][2:]}"
    return (replace(source, content="".join(lines)),)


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
