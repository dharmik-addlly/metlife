"""Project approved evidence for local design work.

Preserve complete sections, citation labels and shared decisions. The independent
global review continues to use the original evidence.
"""

import re
from collections import Counter
from collections.abc import Set
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.evidence_scope import compact_context_text
from core.v1.services.context.package_revision import saved_package

_OWNER = re.compile(r"\bREQ-\d+\b")
_SECTION = re.compile(r"(?m)^## (.+)$")
_REGISTER = "## Source register\n"
_DETAIL = re.compile(r"^- \*\*([\w ]+) \(specified\):\*\* (.+)$")
_PROTECTED = re.compile(
    r"\b(?:den(?:y|ied|ial)|cannot|prohibit\w*|forbid\w*|must not|only if|"
    r"except\w*|withdraw\w*|permission\w*|conflict\w*)\b",
    re.I,
)
# Only areas explicitly typed by the approved Requirements baseline can be linked
# out of the inline packet. The complete quoted rule remains in the same request.
_REFERENCE_AREAS = {
    "sources": {"User Experience", "Observability"},
    "architecture": {"User Experience"},
    "flow": set(),
}


def _baseline_details(
    baseline: str, source: AISource, areas: set[str]
) -> dict[str, str]:
    """Locate uniquely owned, verbatim implementation details in a bound baseline."""
    heading = "# Requirement Story Baseline\n"
    binding = (
        f"- [Approved Context Package]: [{source.display_name} | {source.artifact_id}]"
    )
    bodies, separator, register = baseline.partition("\n## Evidence Source\n")
    if not baseline.startswith(heading) or not separator or register.strip() != binding:
        return {}
    owners: set[str] = set()
    details: dict[str, str] = {}
    # A link's location is the ordinal under that area *within* the named story.
    ordinal: Counter[str] = Counter()
    owner = None
    for line in bodies.splitlines():
        if line.startswith("## "):
            owner = None
            match = re.match(r"## (REQ-\d{3,}) · ", line)
            if match:
                owner = match[1]
                if owner in owners:
                    return {}
                owners.add(owner)
                ordinal.clear()
        elif owner and (match := _DETAIL.fullmatch(line)) and match[1] in areas:
            area, quote = match.groups()
            ordinal[area] += 1
            details[quote] = (
                "" if quote in details else f"{owner} {area} {ordinal[area]}"
            )
    return details if owners else {}


def _draft_rule_packet(source: AISource, baseline: str, stage: str) -> str | None:
    """Keep decisions and exceptions verbatim with their source register."""
    text = source.content
    if not isinstance(text, str):
        return None
    try:
        package = saved_package(text)
    except ValueError:
        return None
    if package is None or any(
        row.classification != "supported"
        for section in package.sections
        for row in section.statements
    ):
        return None
    links = _baseline_details(baseline, source, _REFERENCE_AREAS[stage])
    # Detect a complete canonical binding even if every approved rule needs to
    # stay inline. In that case the only optimization is grouping repeated labels.
    if not links and stage != "flow":
        return None
    packed = compact_context_text(text)
    body, marker, register = packed.partition(_REGISTER)
    blocks = re.split(r"(?m)(?=^## )", body)
    if len(blocks) != 1 + len(package.sections):
        return None
    decisions = {
        line.rpartition(" | ")[-1].rstrip("]")
        for line in register.splitlines()
        if line.startswith(("- Project note:", "- Formal answer:"))
    }
    parts = [blocks[0].rstrip(), "Supported rules are grouped by source."]
    if links:
        parts[-1] += (
            " A baseline link names the story, implementation area and numbered detail."
        )
    for section, block in zip(package.sections, blocks[1:], strict=True):
        protected = {
            row.text
            for row in section.statements
            if row.permission
            or _PROTECTED.search(row.text)
            or decisions.intersection(row.source_references)
        }
        lines = [
            line for line in block.splitlines() if line.startswith("- **Supported:** ")
        ]
        if len(lines) != len(section.statements):
            return None
        parts.append(f"## {section.heading}")
        previous = None
        for line, row in zip(lines, section.statements, strict=True):
            if row.text in protected:
                parts.append(line)
                previous = None
                continue
            quote, sep, citation = line.removeprefix("- **Supported:** ").partition(
                row.text
            )
            if quote or not sep or not citation.strip():
                return None
            if citation != previous:
                parts.append(f"Supported{citation}")
                previous = citation
            # A shared permission or denial can qualify the entire section.
            # Keep all its rule text inline, including adjacent positive clauses.
            link = None if protected else links.get(row.text)
            parts.append(
                "- "
                + (
                    "See " + link
                    if link and len(link) + 4 < len(row.text)
                    else row.text
                )
            )
    return "\n".join(parts) + "\n\n" + marker + register


def design_writer_context(
    originals: tuple[AISource, ...], prepared: tuple[AISource, ...], *, stage: str
) -> tuple[AISource, ...]:
    """Group draft evidence after the approved Context and baseline are bound."""
    contexts = [s for s in originals if s.category == "context_package"]
    supplied = [s for s in prepared if s.category == "context_package"]
    baselines = [s for s in prepared if s.category == "requirement_baseline"]
    if (
        len(contexts) != 1
        or len(supplied) != 1
        or len(baselines) != 1
        or contexts[0].artifact_id != supplied[0].artifact_id
        or not isinstance(baselines[0].content, str)
        or not isinstance(supplied[0].content, str)
        or "decision_required" in baselines[0].content
    ):
        return prepared
    content = _draft_rule_packet(contexts[0], baselines[0].content, stage)
    if not content or len(content.encode()) >= len(supplied[0].content.encode()):
        return prepared
    return tuple(
        replace(s, content=content, evidence_index=None) if s is supplied[0] else s
        for s in prepared
    )


def scope_context(
    sources: tuple[AISource, ...],
    *,
    owners: Set[str],
    references: Set[str] = frozenset(),
    cited_only: bool = False,
) -> tuple[AISource, ...]:
    """Retain complete sections so qualifiers and exceptions travel with the claim.

    A local citation check may supply a complete set of exact Context anchors.
    For drafting, only explicitly owned sections are eligible for omission.
    Unidentified sections, permissions, formal answers and open items are shared.
    """
    packages = [s for s in sources if s.category == "context_package"]
    if len(packages) != 1 or not owners or (cited_only and not references):
        return sources
    source = packages[0]
    text = source.content
    if not isinstance(text, str) or text.count(_REGISTER) != 1:
        return sources
    body, _, register = text.partition(_REGISTER)
    if any(not _OWNER.fullmatch(key) for key in owners):
        return sources
    headings = _SECTION.findall(body)
    if not cited_only and not owners <= set(_OWNER.findall(body)):
        return sources
    try:
        package = saved_package(text)
    except ValueError:
        return sources
    if not package:
        return sources
    sections = re.split(r"(?m)(?=^## )", body)
    if headings != [s.heading for s in package.sections] or len(set(headings)) != len(
        headings
    ):
        return sources
    if any(
        row.classification == "open_item"
        for section in package.sections
        for row in section.statements
    ):
        return sources

    # Never infer a business relationship from overlapping vocabulary.
    anchors = set()
    names = set(headings)
    for ref in references:
        if not ref.strip():
            return sources
        if ref in names:
            anchors.add(ref)
            continue
        # Flow locators may list several exact headings in a single citation.
        parts = {part.strip() for part in ref.split(";")}
        if parts <= names:
            anchors.update(parts)
            continue
        matches = [
            section.heading
            for section in package.sections
            if any(ref in row.text for row in section.statements)
        ]
        if not matches:
            return sources
        anchors.update(matches)

    # A register entry may be a short source alias or a full citation.
    decisions = {
        line.rpartition(" | ")[-1].rstrip("]")
        for line in register.splitlines()
        if line.startswith(("- Formal answer: ", "- Project note: "))
    }
    keep = [sections[0]]
    for section, block in zip(package.sections, sections[1:], strict=True):
        # An incidental mention of another story is not an ownership claim.
        assigned = set(_OWNER.findall(section.heading))
        shared = any(
            row.permission is not None
            or row.classification != "supported"
            or any(
                ref.rpartition(" | ")[-1].rstrip("]") in decisions
                for ref in row.source_references
            )
            for row in section.statements
        )
        if (
            shared
            or section.heading in anchors
            or owners.intersection(_OWNER.findall(block))
            or (not cited_only and not assigned)
        ):
            keep.append(block)
    if len(keep) in (1, len(sections)):
        return sources
    scoped = replace(
        source,
        content="".join(keep) + _REGISTER + register,
        cacheable=False,
        evidence_index=None,
    )
    return tuple(scoped if item is source else item for item in sources)
