"""Select supplemental evidence for drafts without changing approval lineage.

Keep lineage intact and retain full evidence when a draft or repair cannot be scoped.
"""

import re
from collections import Counter
from collections.abc import Set
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AISource

BUSINESS_DOCUMENTS = frozenset({"business_requirements", "business_rules"})
# Older requests used the artifact kind in place of the upload category.
SUPPLEMENTAL_DOCUMENTS = BUSINESS_DOCUMENTS | {"source_document"}
_REGISTER = "## Source register\n"
_CITATION = re.compile(r"\[[^\[\]\n]+ \| [a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\]")
_SUFFIX = re.compile(rf"(?: {_CITATION.pattern})+$", re.M)


def compact_context_citations(source: AISource) -> AISource:
    """Shorten repeated Context citations on prompt copies using their own register."""
    text = source.content
    if source.category != "context_package" or not isinstance(text, str):
        return source
    compact = compact_context_text(text)
    return replace(source, content=compact) if compact != text else source


def compact_context_text(text: str) -> str:
    """Keep repeated references short, with a reversible register in the package."""
    if text.count(_REGISTER) != 1 or "[source " in text:
        return text
    body, marker, register = text.partition(_REGISTER)
    counts = Counter(
        ref for tail in _SUFFIX.finditer(body) for ref in _CITATION.findall(tail[0])
    )
    entries = register.splitlines(keepends=True)
    aliases = {}
    for i, entry in enumerate(entries):
        label, _, ref = entry.rstrip("\n").partition(": ")
        if (
            label not in {"- Source", "- Formal answer", "- Project note"}
            or counts[ref] < 2
        ):
            continue
        if ref in aliases:
            return text
        aliases[ref] = f"[source {len(aliases) + 1}]"
        entries[i] = entry.replace(ref, f"{aliases[ref]} {ref}")
    if not aliases:
        return text
    # A literal reference inside a sentence is part of the claim. Only replace
    # the citation list at the end, preserving each document's position.
    body = _SUFFIX.sub(
        lambda tail: _CITATION.sub(lambda m: aliases.get(m[0], m[0]), tail[0]), body
    )
    compact = body + marker + "".join(entries)
    return compact if len(compact) < len(text) else text


def draft_sources(
    sources: tuple[AISource, ...],
    required: set[str],
    *,
    originals: tuple[AISource, ...],
    require_context_citation: bool = False,
) -> tuple[AISource, ...]:
    """Omit reviewed business text only on initial drafts with approved inputs."""
    available = {s.category for s in sources if s.content}
    if not {"requirement_baseline", *required} <= available or any(
        k.startswith("prior_") for k in available
    ):
        return sources
    # Design may have newly selected uploads that the Context never saw.
    context = next((s.content for s in sources if s.category == "context_package"), "")
    omit = {
        doc
        for doc in originals
        if doc.category in BUSINESS_DOCUMENTS
        and isinstance(doc.content, str)
        and (
            not require_context_citation
            or (isinstance(context, str) and f"| {doc.artifact_id}]" in context)
        )
    }
    return tuple(s for s in sources if s not in omit)


def repair_sources(
    sources: tuple[AISource, ...], selected: Set[str] | None
) -> tuple[AISource, ...]:
    """Unknown or absent selections mean the repair needs all available evidence."""
    if selected is None or not selected <= {str(s.artifact_id) for s in sources}:
        return sources
    return tuple(
        s
        for s in sources
        if s.category not in SUPPLEMENTAL_DOCUMENTS or str(s.artifact_id) in selected
    )
