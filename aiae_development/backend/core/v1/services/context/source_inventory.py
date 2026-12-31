"""Verify model-identified source obligations without inferring meaning from syntax.

Report the positions of invalid evidence so a revision can target individual items.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    SourceInventoryItem,
)
from utils.v1.errors import ProviderUnavailableError

# A compact example ID is meaningful only at the start of a rendered
# worksheet row. A reference in prose can be a status or an agent name.
CASE_ROW_ID = re.compile(r"^([A-Z]+[0-9]+): [^:·\n]+: .+ · [^:·\n]+: ")


class InvalidInventoryEvidence(ProviderUnavailableError):
    """Locate rejected evidence without discarding the rest of a draft."""

    def __init__(self, positions: list[int]) -> None:
        """Identify the inventory entries that need original source evidence."""
        self.positions = positions
        super().__init__(
            "provider_invalid_response",
            message=(
                "Use a unique selected document ID for every source_inventory "
                "item and copy its exact identifier and a contiguous original "
                "quote containing it. Do not cite a summary."
            ),
        )


@dataclass(frozen=True, slots=True)
class PreparedSource(AISource):
    """Keep exact source passages separate from model-written digest prose."""

    passages: tuple[str, ...] = field(default=(), repr=False)
    inventory: tuple[SourceInventoryItem, ...] = field(default=(), repr=False)


def source_passages(source: AISource) -> tuple[str, ...]:
    """Use only original source text or the verified portions of a digest."""
    if isinstance(source, PreparedSource):
        return source.passages
    return (source.content,) if isinstance(source.content, str) else ()


def restore_table_rows(
    sources: tuple[AISource, ...],
    items: list[SourceInventoryItem],
    positions: list[int],
) -> list[SourceInventoryItem] | None:
    """Resolve only unique, complete spreadsheet rows with flattened tab separators."""
    ids = {items[i].source_reference for i in positions}
    matches: dict[tuple[str, str], str | None] = {}
    for source in sources:
        ref = str(source.artifact_id)
        if ref not in ids or not source.display_name.lower().endswith(
            (".xlsx", ".xls")
        ):
            continue
        for text in source_passages(source):
            for line in text.splitlines():
                label, _, cells = line.partition("\t")
                if (
                    not label.startswith("Row ")
                    or not label[4:].isdigit()
                    or "\t" not in cells
                ):
                    continue
                key = (ref, re.sub(r"\t+", " ", cells))
                matches[key] = None if key in matches else cells
    restored = items.copy()
    for i in positions:
        item = items[i]
        original = matches.get((item.source_reference, item.quote))
        if not original or len(original) > 2000 or item.identifier not in original:
            return None
        restored[i] = item.model_copy(update={"quote": original})
    return restored


def validate_inventory(
    sources: tuple[AISource, ...], items: Sequence[SourceInventoryItem]
) -> dict[str, set[str]]:
    """Validate exact passages and index the documents behind each rule ID."""
    rules: dict[str, set[str]] = {}
    references: dict[str, list[AISource]] = {}
    for source in sources:
        key = str(source.artifact_id)
        if isinstance(source, PreparedSource):
            for item in source.inventory:
                if item.kind == "need":
                    rules.setdefault(item.identifier, set()).add(key)
        references[key] = [source]
        references.setdefault("@" + key[:8], []).append(source)
    invalid = []
    for index, item in enumerate(items):
        matches = references.get(item.source_reference.casefold(), [])
        if (
            len(matches) != 1
            or not item.identifier.isprintable()
            or item.identifier not in item.quote
            or not any(item.quote in text for text in source_passages(matches[0]))
        ):
            invalid.append(index)
        elif item.kind == "need":
            rules.setdefault(item.identifier, set()).add(str(matches[0].artifact_id))
    if invalid:
        raise InvalidInventoryEvidence(invalid)
    return rules


def inventory_rows(
    sources: tuple[AISource, ...],
    items: Sequence[SourceInventoryItem],
    *,
    cases_only: bool = False,
) -> dict[str, str]:
    """Merge verified extraction and drafting results, retaining competing rows."""
    validate_inventory(sources, items)
    rows: dict[str, dict[str, None]] = {}
    prepared = [
        item
        for source in sources
        if isinstance(source, PreparedSource)
        for item in source.inventory
    ]
    for item in (*prepared, *items):
        if not cases_only or item.kind == "case":
            rows.setdefault(item.identifier, {})[item.quote] = None
    return {key: "\n".join(quotes) for key, quotes in rows.items()}


def owning_paths(
    package: ContextPackageOutput,
    identifiers: Collection[str],
    *,
    cases_only: bool = False,
) -> dict[str, set[str]]:
    """Use the explicit grant ID or the longest exact leading statement ID."""
    ordered = sorted(identifiers, key=len, reverse=True)
    found: dict[str, set[str]] = {}
    for i, section in enumerate(package.sections):
        for j, statement in enumerate(section.statements):
            if statement.classification != "supported":
                continue
            if statement.permission:
                key = statement.permission.rule_id
                if not cases_only and key and key in identifiers:
                    found.setdefault(key, set()).add(
                        f"/sections/{i}/statements/{j}/text"
                    )
                continue
            raw = statement.text.strip()
            table_row = raw.startswith("|")
            text = raw[1:].strip() if table_row else raw
            delimiters = ":：|" if table_row else ":："
            for key in ordered:
                if text.startswith(key) and (
                    len(text) == len(key)
                    or text[len(key)].isspace()
                    or text[len(key)] in delimiters
                ):
                    found.setdefault(key, set()).add(
                        f"/sections/{i}/statements/{j}/text"
                    )
                    break
    return found
