"""Replay Design's local evidence preparation and verification on a pinned project.

Run from the backend with `python -m scripts.benchmark_design_evidence
--manifest MANIFEST --pairs 21`. The JSON manifest is an array. Each record has
the application's artifact kind, display name, artifact UUID, local object file
and SHA-256 as `kind`, `name`, `id`, `path` and `sha`. Optional `mime`
preserves the stored media type. Supply exactly one context_package,
requirement_baseline, data_source_catalog, data_mapping_feasibility,
data_flow_design, entity_relationship_design and architecture_design from the
same approved snapshot, plus its selected source documents.

Full source bytes count the complete evidence envelope before projection.
Focused bytes count sources supplied to the first actual writer dispatch.
Both arms run the production validators on the identical complete saved
artifact. Timings exclude file I/O, model execution and human review. One
warm-up pair is excluded. Only aggregate statistics are printed.
"""

import argparse
import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Never
from uuid import UUID

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.context.source_extractors import extract_source
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    scope_flow_baseline,
    scope_flow_baselines,
)
from core.v1.services.data_design.flow_views import check_route_plan
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
)
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.specs import SPECS, DataDesignSpec
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.delivery_stages.service import _draft_architecture
from core.v1.services.delivery_stages.validation import validate_architecture
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from model.api.v1.data_design import DataDesignStep
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import DomainError


class FirstRequest(RuntimeError):
    """Intercept the first draft locally before any model or transport is used."""


class Recorder:
    """Collect attempted writer requests without implementing a network client."""

    def __init__(self) -> None:
        """Start with no provider work or replies."""
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> Never:
        """Stop without responding, persisting an artifact or contacting a service."""
        self.requests.append(request)
        raise FirstRequest


def input_bytes(sources: tuple[AISource, ...]) -> int:
    """Count only source UTF-8 or binary content, excluding prompt and schema."""
    return sum(
        len(s.content.encode() if isinstance(s.content, str) else s.content)
        for s in sources
    )


def load_snapshot(path: Path) -> tuple[dict[str, EvidenceItem], tuple[AISource, ...]]:
    """Verify immutable file digests before using any local source or artifact."""
    artifacts: dict[str, EvidenceItem] = {}
    documents = []
    expected = {
        "context_package",
        "requirement_baseline",
        "architecture_design",
        *(s.kind for s in SPECS.values()),
    }
    seen = set()
    for row in json.loads(path.read_text()):
        filename = Path(row["path"])
        data = filename.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        identity, kind, name = UUID(row["id"]), row["kind"], row["name"]
        if digest != row["sha"] or identity in seen:
            raise ValueError("Duplicate input identity or changed snapshot bytes.")
        seen.add(identity)
        mime = row.get("mime") or (
            "application/json" if filename.suffix == ".json" else "text/markdown"
        )
        if kind in expected:
            if kind in artifacts:
                raise ValueError(
                    "The manifest contains multiple revisions of one stage."
                )
            source = AISource(identity, name, kind, mime, data.decode())
            artifacts[kind] = EvidenceItem(identity, UUID(int=0), digest, source)
        else:
            body = extract_source(name, data, max_output_characters=2_000_000)
            documents.append(AISource(identity, name, kind, mime, body))
    if artifacts.keys() != expected:
        raise ValueError("Pin exactly the approved inputs and five design artifacts.")
    return artifacts, tuple(documents)


@dataclass
class StageReplay:
    """Bind the same approved inputs, incumbent artifact and checks in both arms."""

    name: str
    spec: DataDesignSpec | None
    candidate: BaseModel
    evidence: DataDesignEvidence
    documents: tuple[AISource, ...]
    requirements: set[str]
    scenarios: set[str]
    inventory: MappingInventory | None = None

    @property
    def inputs(self) -> tuple[AISource, ...]:
        """Return the full pre-projection reference envelope in approval order."""
        return tuple(item.source for item in self.evidence.inputs) + self.documents

    async def capture(self) -> tuple[AIRequest, ...]:
        """Run the normal first-draft path through its first provider dispatch."""
        provider = Recorder()
        try:
            if self.spec:
                request = _design_request(
                    self.spec, self.evidence, self.documents, None
                )
                await DataDesignGenerationService._draft(
                    provider,
                    request,
                    self.evidence,
                    self.spec,
                    self.requirements,
                    (),
                    None,
                    None,
                    scenario_ids=self.scenarios
                    if self.spec.step is DataDesignStep.FLOW
                    else None,
                )
            else:
                base, *additional = self.evidence.inputs
                ctx = ApprovedEvidence(
                    self.evidence.system_version_id,
                    base.artifact_id,
                    base.object_id,
                    base.checksum_sha256,
                    self.evidence.classification,
                    self.evidence.fingerprint,
                    base.source,
                    (),
                    None,
                    additional=tuple(
                        PriorEvidence(
                            x.artifact_id,
                            x.object_id,
                            x.checksum_sha256,
                            self.evidence.classification,
                            x.source,
                        )
                        for x in additional
                    ),
                )
                await _draft_architecture(ctx, provider, None, self.documents, [], None)
        except* FirstRequest:
            pass
        if not provider.requests:
            raise ValueError("No measurable first writer dispatch.")
        return tuple(provider.requests)

    def verify(self, candidate: BaseModel, *, focused: bool) -> None:
        """Apply the production integrity and source-reference checks for the stage."""
        if self.spec:
            DataDesignGenerationService._render(
                self.spec,
                candidate,
                self.evidence,
                self.requirements,
                scenario_ids=self.scenarios,
                flow_sources=self.inputs,
                mapping_inventory=self.inventory if focused else None,
            )
            if self.spec.step in {DataDesignStep.SOURCES, DataDesignStep.MAPPING}:
                DataDesignRenderer.reference_ids(candidate, self.inputs)
            if self.spec.step is DataDesignStep.FLOW:
                check_route_plan(candidate, self.scenarios)
        else:
            validate_architecture(
                candidate,
                self.requirements,
                {
                    str(s.artifact_id): s.content
                    for s in self.inputs
                    if isinstance(s.content, str)
                },
                require_deployment=True,
            )

    def broken_reference(self) -> BaseModel:
        """Seed one invalid record identity, relationship or edge on a private copy."""
        broken = self.candidate.model_copy(deep=True)
        match self.name:
            case "sources":
                broken.sources.append(broken.sources[0])
            case "mapping":
                broken.mappings[0].target_entity_id = "ENT-9999999"
            case "flow":
                broken.steps[0].transitions[0].to_step_id = "STEP-9999999"
            case "model":
                broken.relationships[0].to_field = "missing_replay_field"
            case "architecture":
                broken.views[0].edges[0].target = "missing_replay_component"
        return broken


def stages(manifest: Path) -> list[StageReplay]:
    """Load stable baseline IDs and bind each stage to its own approved sources."""
    artifacts, documents = load_snapshot(manifest)
    baseline = artifacts["requirement_baseline"].source.content
    owners = set(re.findall(r"(?m)^## (REQ-\d+) · ", baseline))
    scenarios = set(re.findall(r"(?m)^### (REQ-\d+-SC-\d+) · ", baseline))
    if not owners or not scenarios:
        raise ValueError("A structured approved Requirement baseline is required.")
    result = []
    for spec in (*SPECS.values(), None):
        kinds = (
            spec.input_kinds
            if spec
            else (
                "requirement_baseline",
                "context_package",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
            )
        )
        inputs = tuple(artifacts[k] for k in kinds)
        evidence = DataDesignEvidence(
            UUID(int=0),
            ArtifactClassification.INTERNAL,
            "local-replay",
            inputs,
            None,
            (),
            None,
        )
        kind, schema = (
            (spec.kind, spec.schema)
            if spec
            else ("architecture_design", ArchitectureDesign)
        )
        candidate = schema.model_validate_json(artifacts[kind].source.content)
        result.append(
            StageReplay(
                spec.step.value if spec else "architecture",
                spec,
                candidate,
                evidence,
                documents,
                owners,
                scenarios,
                MappingInventory.from_sources(tuple(x.source for x in inputs))
                if spec and spec.step is DataDesignStep.FLOW
                else None,
            )
        )
    return result


def timing(samples: list[float]) -> dict[str, float]:
    """Report median and nearest-rank p95 in actual local milliseconds."""
    return {
        "p50": round(median(samples), 3),
        "p95": round(sorted(samples)[(95 * len(samples) + 99) // 100 - 1], 3),
    }


async def benchmark(manifest: Path, pairs: int) -> dict:
    """Alternate full and focused envelopes, checking the same artifact in both arms."""
    report = {}
    for stage in stages(manifest):
        broken = stage.broken_reference()
        dispatch = await stage.capture()
        rows = {}
        for arm in ("full", "focused"):
            rows[arm] = {"verify_ms": [], "source_bytes": 0}
        for pair in range(pairs + 1):
            for arm in ("focused", "full") if pair % 2 else ("full", "focused"):
                rows[arm]["source_bytes"] = (
                    sum(input_bytes(req.sources) for req in dispatch)
                    if arm == "focused"
                    else len(dispatch) * input_bytes(stage.inputs)
                )
                start = perf_counter_ns()
                stage.verify(stage.candidate, focused=arm == "focused")
                if pair:
                    rows[arm]["verify_ms"].append((perf_counter_ns() - start) / 1e6)
                try:
                    stage.verify(broken, focused=arm == "focused")
                except DomainError:
                    continue
                raise ValueError(f"{stage.name} accepted its invalid reference.")
        for row in rows.values():
            row["verify_ms"] = timing(row["verify_ms"])
        report[stage.name] = {
            "first_writers": [r.response_schema.__name__ for r in dispatch],
            **rows,
            "approved_passed": True,
            "invalid_reference_rejected": True,
        }
        if stage.name == "flow":
            report[stage.name]["requirement_scope_replay"] = scope_replay(stage, pairs)
    return report


def scope_replay(stage: StageReplay, pairs: int) -> dict:
    """Pair individual and batch scope construction for the same approved owners."""
    baseline = next(
        s.content for s in stage.inputs if s.category == "requirement_baseline"
    )
    groups = [
        {s for s in stage.scenarios if s.startswith(owner + "-SC-")}
        for owner in sorted(stage.requirements)
    ]
    groups = [g for g in groups if g]
    samples: dict[str, list[float]] = {"individual": [], "batched": []}
    for pair in range(pairs + 1):
        outcomes = {}
        for arm in ("individual", "batched") if pair % 2 else ("batched", "individual"):
            start = perf_counter_ns()
            outcomes[arm] = (
                [scope_flow_baseline(baseline, group) for group in groups]
                if arm == "individual"
                else scope_flow_baselines(baseline, groups)
            )
            if pair:
                samples[arm].append((perf_counter_ns() - start) / 1e6)
        if outcomes["batched"] != outcomes["individual"]:
            raise ValueError("Batch scope changed the approved evidence.")
    return {
        "groups": len(groups),
        "scenarios": sum(map(len, groups)),
        "local_ms": {k: timing(v) for k, v in samples.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=21)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    try:
        results = asyncio.run(benchmark(args.manifest, args.pairs))
    except Exception as failure:
        # Parsers can include private project text in errors. Print only the type.
        raise SystemExit(
            f"Replay stopped before verification ({type(failure).__name__})."
        ) from None
    print(json.dumps({"pairs": args.pairs, "design": results}, indent=2))
