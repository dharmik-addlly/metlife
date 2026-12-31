"""Expand explicit production workload bindings before design review.

Use the workspace service inventory and preserve application-specific citations.
Only complete, unambiguous bindings can define a standard deployment.
"""

from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.delivery_stages.architecture_profile import (
    default_azure_services,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEdge,
    ArchitectureEvidence,
    ArchitectureNode,
    ArchitectureStackItem,
)

SERVICES = {
    "azure-aks": "Azure Kubernetes Service (AKS)",
    "azure-acr": "Azure Container Registry (ACR)",
    "azure-vnet": "Azure Virtual Network",
    "azure-monitor": "Azure Monitor",
}


class InvalidBindings(ValueError):
    """A valid application diagram needs corrected service endpoints."""


class ProductionBindings(StructuredOutput):
    """Application component IDs selected for the standard Azure services."""

    workloads: list[str]
    ingress: list[str]
    telemetry: list[str]


class ArchitectureDraft(ArchitectureDesign):
    """Extra writer-only fields are consumed before review and storage."""

    production: ProductionBindings | None

    def assemble(self) -> ArchitectureDesign:
        """Keep a complete scoped override or expand the standard deployment."""
        design = ArchitectureDesign.model_validate(
            self.model_dump(exclude={"production"})
        )
        if self.production is None:
            if design.deployment_override is None:
                raise ValueError("Missing production bindings")
            return design
        return expand_deployment(
            design,
            {
                "azure-aks": self.production.workloads,
                "azure-vnet": self.production.ingress,
                "azure-monitor": self.production.telemetry,
            },
        )


def expand_deployment(
    design: ArchitectureDesign, bindings: dict[str, list[str]]
) -> ArchitectureDesign:
    """Use only the selected workload, ingress and telemetry sources as evidence."""
    if design.deployment_override or set(default_azure_services()) != set(
        SERVICES.values()
    ):
        raise ValueError("The standard deployment is not applicable")
    infra = next(view for view in design.views if view.kind == "infrastructure")
    nodes = {node.node_id: node for node in infra.nodes}
    ids = {node.node_id for view in design.views for node in view.nodes}
    labels = {name.casefold() for name in SERVICES.values()}
    if (
        ids.intersection(SERVICES)
        or any(node.label.casefold() in labels for node in infra.nodes)
        or any(item.name.casefold() in labels for item in design.technology_stack)
    ):
        raise ValueError("A service already exists")
    workloads = bindings["azure-aks"]
    ingress = bindings.get("azure-vnet", [])
    telemetry = bindings["azure-monitor"]
    consumers = set(workloads) | set(ingress)
    if (
        not workloads
        or not telemetry
        or not set(telemetry) <= consumers
        or len(set(telemetry)) != len(telemetry)
        or len(set(workloads)) != len(workloads)
        or len(set(ingress)) != len(ingress)
        or not consumers <= nodes.keys()
        or any(nodes[key].status not in {"approved", "proposed"} for key in consumers)
    ):
        raise InvalidBindings("Ambiguous production workload bindings")
    services = {
        "azure-aks": ("Host the selected application workloads.", workloads),
        "azure-acr": ("Supply container images to AKS.", ["azure-aks"]),
        "azure-vnet": ("Isolate the production cluster.", ["azure-aks", *ingress]),
        "azure-monitor": ("Collect workload health, logs and metrics.", telemetry),
    }
    evidence = {
        key: [
            ArchitectureEvidence(reference_id=ref) if isinstance(ref, str) else ref
            for ref in nodes[key].evidence
        ]
        for key in consumers
    }
    evidence["azure-aks"] = [ref for key in workloads for ref in evidence[key]]
    new_nodes = []
    new_edges = []
    stack = list(design.technology_stack)
    for key, (purpose, targets) in services.items():
        name = SERVICES[key]
        new_nodes.append(
            ArchitectureNode(
                node_id=key,
                label=name,
                technology=name,
                responsibility=purpose,
                status="proposed",
                evidence=list(
                    {
                        (ref.reference_id, ref.quote): ref
                        for target in targets
                        for ref in evidence[target]
                    }.values()
                ),
            )
        )
        stack.append(
            ArchitectureStackItem(
                layer="azure",
                name=name,
                purpose=purpose,
                component_ids=[key, *targets],
            )
        )
        for target in targets:
            https_ingress = key == "azure-vnet" and target in ingress
            incoming = key == "azure-monitor" or https_ingress
            new_edges.append(
                ArchitectureEdge(
                    source=target if incoming else key,
                    target=key if incoming else target,
                    label="Route HTTPS traffic" if https_ingress else purpose,
                    protocol="Kubernetes" if key == "azure-aks" else "HTTPS",
                    status="proposed",
                    evidence=evidence[target],
                )
            )
    expanded = infra.model_copy(
        update={
            "nodes": [*infra.nodes, *new_nodes],
            "edges": [*infra.edges, *new_edges],
        }
    )
    return design.model_copy(
        update={
            "views": [expanded if view is infra else view for view in design.views],
            "technology_stack": stack,
        }
    )
