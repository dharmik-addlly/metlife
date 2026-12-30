"""Index approved Mapping once for Flow checks and the corresponding ER draft.

Reject missing mandatory writes locally and ask the independent reviewer to
verify ambiguous lineage against the original inputs before approval.
"""

import json
from collections import defaultdict
from dataclasses import dataclass

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.model_integrity import GeneratedCreationField
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import DataFlowDesign


@dataclass(frozen=True)
class CreationCheck:
    """Facts about one explicit create. Unknown extensions remain reviewable."""

    step_id: str
    entity_id: str
    missing: frozenset[str]
    unbound: frozenset[str]
    extensions: frozenset[str]
    owners: frozenset[str]
    conditional: frozenset[str]


@dataclass(frozen=True)
class MappingInventory:
    """A projection of a single approved catalog and mapping, never a new authority."""

    fields: dict[str, dict[str, bool]]
    roles: dict[str, str]
    sources: frozenset[str]
    mapped_entities: dict[str, str]
    confirmed: dict[str, set[str]]
    owners: dict[str, set[str]]
    conditional: dict[tuple[str, str], set[str]]

    @classmethod
    def from_sources(cls, sources: tuple[AISource, ...]) -> MappingInventory | None:
        """Do not include any previous Flow draft in the input contract."""
        inputs = {
            s.category: json.loads(s.content)
            for s in sources
            if s.category in {"data_mapping_feasibility", "data_source_catalog"}
        }
        if len(inputs) != 2:
            return None
        return cls.build(
            inputs["data_source_catalog"], inputs["data_mapping_feasibility"]
        )

    @classmethod
    def build(cls, catalog: dict, mapping: dict) -> MappingInventory:
        """Keep application ownership separate from source availability."""
        sources = {s["source_id"]: s for s in catalog["sources"]}
        approved = {
            (key, f["name"]) for key, s in sources.items() for f in s.get("fields", ())
        }
        stores = {
            key
            for key, s in sources.items()
            if s.get("origin") == "application_created"
            and (s.get("creation_authority") or "").strip()
        }
        fields = {
            t["entity_id"]: {
                f["name"]: f.get("required") is True for f in t.get("fields", ())
            }
            for t in mapping["target_entities"]
        }
        roles = {
            t["entity_id"]: t["state_role"]
            for t in mapping["target_entities"]
            if t.get("state_role")
        }
        confirmed = defaultdict(set)
        owners = defaultdict(set)
        conditional = defaultdict(set)
        targets = {}
        for m in mapping["mappings"]:
            entity = m["target_entity_id"]
            targets[m["mapping_id"]] = entity
            field = m.get("target_field")
            source = m.get("source_id")
            if field not in fields.get(entity, {}):
                continue
            if (
                m.get("status") != "confirmed"
                or (source, m.get("source_field")) not in approved
            ):
                conditional[entity, field].add(m["mapping_id"])
                continue
            confirmed[entity].add(field)
            if source in stores:
                owners[entity].add(source)
        return cls(
            fields,
            roles,
            frozenset(sources),
            targets,
            dict(confirmed),
            dict(owners),
            dict(conditional),
        )

    @property
    def data_ids(self) -> set[str]:
        """Expose exactly the approved identifiers used by the flow renderer."""
        return self.fields.keys() | self.sources | self.mapped_entities.keys()

    def missing_roles(self, flow: DataFlowDesign) -> list[str]:
        """Recognize an entity only by its own ID or an approved binding."""
        used = {
            self.mapped_entities.get(key, key)
            for step in flow.steps
            for key in (*step.input_ids, *step.output_ids)
        }
        return [
            f"{entity} ({role})"
            for entity, role in self.roles.items()
            if entity not in used
        ]

    def creations(self, flow: DataFlowDesign) -> list[CreationCheck]:
        """Check each declared branch separately, without guessing from descriptions."""
        checks = []
        for step in flow.steps:
            for write in step.record_writes:
                entity = write.entity_id
                target = self.fields.get(entity)
                if write.operation != "create" or not target:
                    continue
                written = set(write.fields)
                required = {name for name, mandatory in target.items() if mandatory}
                unbound = (written & target.keys()) - self.confirmed.get(entity, set())
                checks.append(
                    CreationCheck(
                        step.step_id,
                        entity,
                        frozenset(required - written),
                        frozenset(unbound),
                        frozenset(written - target.keys()),
                        frozenset(self.owners.get(entity, ())),
                        frozenset(
                            key
                            for name in unbound
                            for key in self.conditional.get((entity, name), ())
                        ),
                    )
                )
        return checks

    def check_required(
        self, flow: DataFlowDesign, generated: GeneratedCreationField | None = None
    ) -> None:
        """Check each mutation before spending model calls on views and reviews."""
        errors = [
            f"{w.step_id} creates {w.entity_id} without required fields "
            f"{sorted(w.missing)}. "
            "Check the source and initialization before saving them in record_writes."
            for w in self.creations(flow)
            if w.missing
        ]
        if generated is not None:
            writes = [
                w
                for step in flow.steps
                if step.step_id == generated.step_id
                for w in step.record_writes
                if w.entity_id == generated.entity_id
            ]
            if (
                len(writes) != 1
                or writes[0].operation != "create"
                or generated.field not in writes[0].fields
            ):
                errors.append(
                    f"{generated.step_id}: declare {generated.field} in the create "
                    f"of {generated.entity_id}. The bound ER proposal assigns this "
                    f"local value to the writer on {generated.source_id}."
                )
        for step in flow.steps:
            for write in step.record_writes:
                if write.entity_id not in self.fields:
                    errors.append(f"{step.step_id}: unknown entity {write.entity_id}.")
                elif write.operation == "update":
                    unknown = set(write.fields) - self.fields[write.entity_id].keys()
                    if unknown:
                        errors.append(
                            f"{step.step_id}: update of {write.entity_id} uses "
                            f"unknown fields {sorted(unknown)}."
                        )
        if errors:
            raise DataDesignValidationError("\n".join(errors))

    def review_focus(
        self, flow: DataFlowDesign, generated: GeneratedCreationField | None = None
    ) -> str:
        """Send unresolved ownership to the global reviewer, never assume a source."""
        notes = []
        for write in self.creations(flow):
            # A partly mapped record may also have local, generated fields. Keep
            # its ordinary checks and call out actual gaps, not every generated ID.
            extensions = write.extensions
            if generated and (write.step_id, write.entity_id) == (
                generated.step_id,
                generated.entity_id,
            ):
                # The shared ER message accounts only for this proposed field.
                # Every other extension still needs independent lineage review.
                extensions = extensions - {generated.field}
            unowned = write.entity_id not in self.confirmed
            if not ((write.unbound and unowned) or extensions or write.conditional):
                continue
            notes.append(
                [
                    write.step_id,
                    write.entity_id,
                    len(write.unbound),
                    sorted(extensions),
                    sorted(write.owners),
                    sorted(write.conditional),
                ]
            )
        if not notes:
            return ""
        return render_prompt(
            "data_design/model_inventory_messages",
            "lineage",
            entries=json.dumps(notes, separators=(",", ":")),
        )
