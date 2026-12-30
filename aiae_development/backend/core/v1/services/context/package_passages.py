"""Bind model-selected evidence lines to immutable source and statement identities.

Share each eligible source line once with the reviewer. Retain the original
candidate and source IDs so the reviewer still has to prove each claim.
"""

import json
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, replace

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review_models import StatementMatch
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.context.provisional_cases import result_tables
from core.v1.services.context.source_extractors import UNTRUSTED_SOURCE_NOTICE
from core.v1.services.context.source_inventory import PreparedSource

_WRAPPERS = frozenset({UNTRUSTED_SOURCE_NOTICE, "BEGIN SOURCE DATA", "END SOURCE DATA"})


def number_passages(
    sources: tuple[AISource, ...],
    *,
    retained: Collection[int] | None = None,
) -> tuple[tuple[AISource, ...], dict[int, tuple[str, str]]]:
    """Address the original lines. On review mark lines lacking a verbatim copy."""
    passages = {}
    indexed = []
    for source in sources:
        if (
            isinstance(source, PreparedSource)
            or not isinstance(source.content, str)
            or source.category == "data_sample"
            or source.media_type == "text/csv"
        ):
            indexed.append(source)
            continue
        lines = []
        for line in source.content.splitlines(keepends=True):
            text = line.strip()
            if (
                text
                and len(text) <= 1024
                and text.expandtabs().isprintable()
                and text not in _WRAPPERS
            ):
                key = len(passages) + 1
                passages[key] = (str(source.artifact_id), text)
                label = "L" if retained is None or key in retained else "U"
                line = f"{label}{key}\t{line}"
            lines.append(line)
        indexed.append(replace(source, content="".join(lines)))
    # Keep the original sources whenever labels would exceed the evidence budget.
    if (
        sum(
            len(s.content.encode()) if isinstance(s.content, str) else len(s.content)
            for s in indexed
        )
        > gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES
    ):
        return sources, {}
    return tuple(indexed), passages


@dataclass(frozen=True)
class PassageProjection:
    """Keep every original line visible once and restore review proof locally."""

    sources: tuple[AISource, ...]
    candidate: str
    matches: dict[int, StatementMatch]
    result_ids: frozenset[str] = frozenset()


def project_passages(
    output: ContextPackageOutput,
    sources: tuple[AISource, ...],
    candidate: str,
    field_refs: dict[str, str],
    *,
    inline_paths: Collection[str] | None = None,
    compact_results: bool = False,
) -> PassageProjection:
    """Share only verbatim single-source facts. Never infer a coverage verdict."""
    _, lines = number_passages(sources)
    original = PassageProjection(sources, candidate, {})
    if not lines and not compact_results:
        return original
    # The same wording under two headings may refer to different scopes.
    counts = Counter(lines.values())
    lookup = {value: n for n, value in lines.items() if counts[value] == 1}
    # A rendered result row includes column names, so it cannot match a raw
    # passage. Only share it when the source, sheet and full rendering agree.
    results = {}
    if compact_results:
        for (source, sheet), table in result_tables(sources).items():
            for item, statement in zip(
                table.source_inventory, table.sections[0].statements, strict=True
            ):
                results[source, sheet, statement.text] = item.identifier
    refs = {path: key for key, path in field_refs.items()}
    body = json.loads(candidate)
    matches = {}
    result_ids = set()
    for i, section in enumerate(output.sections):
        for j, row in enumerate(section.statements):
            path = f"/sections/{i}/statements/{j}/text"
            if path not in refs:
                return original
            statements = body["sections"][i]["statements"]
            if inline_paths is None or path in inline_paths:
                statements[j]["ref"] = refs[path]
            if (
                row.classification != "supported"
                or row.permission
                or len(row.source_references) != 1
            ):
                continue
            source = row.source_references[0]
            if result_id := results.get((source, section.heading, row.text)):
                result_ids.add(result_id)
                del statements[j]["text"]
                statements[j]["result_id"] = result_id
                continue
            number = lookup.get((source, row.text))
            if number is None or number in matches:
                continue
            matches[number] = StatementMatch(
                evidence=f"Source {source} L{number} {row.text}", ref=refs[path]
            )
            # Full and corrective checklists still require explicit verdicts.
            # Preserve positions but offer only eligible fields as proof.
            if inline_paths is None:
                statements[j] = number
            else:
                statements[j] = {"line": number}
                if path in inline_paths:
                    statements[j]["ref"] = refs[path]
    if not matches and not results:
        return original
    # Render from the originals. A literal label inside untrusted text must
    # never be rewritten or treated as a link to a candidate statement.
    indexed, _ = number_passages(sources, retained=matches.keys())
    compact = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    overhead = sum(
        len(new.content) - len(old.content)
        for new, old in zip(indexed, sources, strict=True)
    )
    if len(compact) + overhead >= len(candidate):
        return original
    return PassageProjection(indexed, compact, matches, frozenset(result_ids))
