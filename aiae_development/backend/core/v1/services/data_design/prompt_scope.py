"""Project approved evidence for local design work.

Preserve complete sections, citation labels and shared decisions. The independent
global review continues to use the original evidence.
"""

import re
from collections.abc import Set
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context.package_revision import saved_package

_OWNER = re.compile(r"\bREQ-\d+\b")
_SECTION = re.compile(r"(?m)^## (.+)$")
_REGISTER = "## Source register\n"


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
    if not cited_only and not any(_OWNER.search(title) for title in headings):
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
