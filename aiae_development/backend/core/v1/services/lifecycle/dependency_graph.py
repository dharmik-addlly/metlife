"""Record and traverse dependency edges in the current approved artifact collection.

Identify the owner of each fact from the artifact schema. Unsupported layouts and
unresolved links require wider review. These records never grant project access.
"""

import hashlib
import json
import re
from collections import defaultdict, deque
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict

REFERENCE = re.compile(
    r"\b(?:REQ-\d+(?:-SC-\d+)?|(?:TC|STEP|ENT|MAP|SRC|SCR|TASK|WF|OBL)-\d+|"
    r"(?:FLD|TRF|PERM)-[a-f0-9]{64}|CRIT-[a-f0-9]{16})\b",
    re.I,
)
_GROUPS = {
    "sources": "source_id",
    "target_entities": "entity_id",
    "mappings": "mapping_id",
    "steps": "step_id",
    "workflows": "workflow_id",
    "scenario_paths": "scenario_id",
    "entities": "entity_id",
    "screens": "screen_id",
    "tasks": "task_id",
    "cases": "test_id",
    "scenario_coverage": "test_id",
    "test_dependencies": "test_id",
}


class DependencyLink(BaseModel):
    """Locate a typed relationship in the original validated artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    consumer: str
    dependency: str
    relation: Literal["requires", "implements", "verifies", "uses", "owns"]
    locator: str


class DependencyImpact(BaseModel):
    """Return dependent owners or require a broader check when ownership is unclear."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    owners: frozenset[str]
    widened: bool
    reason: str | None = None


def record_owner(group: str, row: dict) -> str | None:
    """Recognize only a documented record owner, never an incidental identifier."""
    key = row.get(_GROUPS.get(group))
    return key if isinstance(key, str) and REFERENCE.fullmatch(key) else None


def permission_key(role: str, action: str) -> str:
    """Keep identity stable when the scope of a single named grant changes."""
    return (
        "PERM-"
        + hashlib.sha256(
            json.dumps([role, action], ensure_ascii=False).encode()
        ).hexdigest()
    )


def permission_links(text: str) -> tuple[set[str], list[DependencyLink], bool]:
    """Use the rendered source-backed grant and its explicit governing rule where
    available.
    """
    from core.v1.services.context.package_revision import saved_package

    owners = set()
    edges = []
    uncertain = False
    if "Permission · " not in text:
        return owners, edges, uncertain
    package = saved_package(text)
    if package is None:
        return owners, edges, True
    for i, section in enumerate(package.sections):
        for j, statement in enumerate(section.statements):
            grant = statement.permission
            if not grant:
                continue
            key = permission_key(grant.role, grant.action)
            uncertain |= key in owners
            owners.add(key)
            if (
                grant.rule_id
                and re.fullmatch(r"REQ-\d+", grant.rule_id)
                and statement.classification == "supported"
            ):
                edges.append(
                    DependencyLink(
                        consumer=grant.rule_id,
                        dependency=key,
                        relation="implements",
                        locator=f"/sections/{i}/statements/{j}",
                    )
                )
            else:
                uncertain = True
    return owners, edges, uncertain


def markdown_edges(owner: str, body: str, locator: str) -> Iterable[DependencyLink]:
    """Include every mentioned stable ID and bind scenarios to their own story."""
    for key in sorted(set(REFERENCE.findall(body)) - {owner}):
        if key.startswith(owner + "-SC-"):
            yield DependencyLink(
                consumer=key, dependency=owner, relation="owns", locator=locator
            )
        else:
            yield DependencyLink(
                consumer=owner,
                dependency=key,
                relation="verifies" if owner.startswith("TC-") else "requires",
                locator=locator,
            )


def design_dependencies(
    document: object,
) -> tuple[tuple[DependencyLink, ...], tuple[str, ...], bool]:
    """Extract graph links only from rows with a known and unambiguous owner field."""
    from core.v1.services.data_design.field_identity import source_field_id

    edges = set()
    locations = set()
    owners = set()
    uncertain = False

    def walk(value: object, path: str, group: str, owner: str | None = None) -> None:
        """Keep child references attached to the nearest typed owner."""
        nonlocal uncertain
        if isinstance(value, dict):
            field = _GROUPS.get(group)
            if field and field in value:
                candidate = value[field]
                if not isinstance(candidate, str) or not REFERENCE.fullmatch(candidate):
                    uncertain = True
                else:
                    owner = candidate
                    parent = path.rpartition("/")[0]
                    coordinate = parent, owner
                    if coordinate in locations:
                        uncertain = True
                    owners.add(owner)
                    locations.add(coordinate)
                    if group == "sources":
                        for n, field_row in enumerate(value.get("fields", ())):
                            if isinstance(field_row, dict) and isinstance(
                                field_row.get("name"), str
                            ):
                                key = source_field_id(owner, field_row["name"])
                                owners.add(key)
                                edges.add(
                                    DependencyLink(
                                        consumer=key,
                                        dependency=owner,
                                        relation="owns",
                                        locator=f"{path}/fields/{n}",
                                    )
                                )
                    elif (
                        group == "mappings"
                        and isinstance(value.get("source_id"), str)
                        and isinstance(value.get("source_field"), str)
                    ):
                        key = source_field_id(value["source_id"], value["source_field"])
                        edges.add(
                            DependencyLink(
                                consumer=owner,
                                dependency=key,
                                relation="uses",
                                locator=path + "/source_field",
                            )
                        )
            for name, child in value.items():
                loc = path + "/" + name.replace("~", "~0").replace("/", "~1")
                if (
                    name
                    in {
                        "unresolved_questions",
                        "unresolved_inputs",
                        "mapping_blockers",
                        "open_decisions",
                    }
                    and child
                ):
                    uncertain = True
                if name != field:
                    walk(child, loc, name, owner)
        elif isinstance(value, list):
            for i, row in enumerate(value):
                walk(row, f"{path}/{i}", group, owner)
        elif owner and isinstance(value, str):
            for target in REFERENCE.findall(value):
                if target == owner:
                    continue
                relation = "uses"
                if group in {"depends_on", "dependencies"}:
                    relation = "requires"
                elif group in {"requirement_ids", "scenario_ids"}:
                    relation = "verifies" if owner.startswith("TC-") else "implements"
                edges.add(
                    DependencyLink(
                        consumer=owner,
                        dependency=target,
                        relation=relation,
                        locator=path,
                    )
                )

    walk(document, "", "")
    return (
        tuple(sorted(edges, key=lambda e: (e.consumer, e.dependency, e.locator))),
        tuple(sorted(owners)),
        uncertain,
    )


def downstream(
    owners: set[str],
    links: Iterable[DependencyLink],
    changed: set[str],
    *,
    uncertain: bool = False,
) -> DependencyImpact:
    """Transitively identify consumers and avoid partial conclusions for unknown
    graphs.
    """
    edges = tuple(links)
    if (
        uncertain
        or not changed
        or not changed <= owners
        or any(e.dependency not in owners for e in edges)
    ):
        return DependencyImpact(
            owners=frozenset(owners), widened=True, reason="unresolved_dependencies"
        )
    consumers = defaultdict(set)
    for edge in edges:
        consumers[edge.dependency].add(edge.consumer)
    affected = set(changed)
    pending = deque(changed)
    while pending:
        next_owners = consumers[pending.popleft()] - affected
        affected.update(next_owners)
        pending.extend(next_owners)
    return DependencyImpact(owners=frozenset(affected), widened=False)
