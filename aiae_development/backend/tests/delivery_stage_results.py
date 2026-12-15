"""Explicit auth and CRUD test fixtures; never used as production generation logic."""

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEdge,
    ArchitectureNode,
    ArchitectureStackItem,
    SyntheticDataset,
)


def er_model():
    def field(name, kind, primary=False):
        return dict(
            name=name,
            data_type=kind,
            required=True,
            primary_key=primary,
            unique=primary,
            mapping_ids=[],
            data_classification="internal",
            evidence_status="approved",
            rationale="Approved authentication/CRUD test contract",
            source_references=["REQ-001"],
        )

    return EntityRelationshipDesign(
        entities=[
            dict(
                entity_id="ENT-001",
                name="users",
                purpose="Authenticated users",
                fields=[field("id", "integer", True), field("email", "string")],
            ),
            dict(
                entity_id="ENT-002",
                name="products",
                purpose="User-owned CRUD records",
                fields=[
                    field("id", "integer", True),
                    field("owner_id", "integer"),
                    field("name", "string"),
                ],
            ),
        ],
        relationships=[
            dict(
                relationship_id="REL-001",
                from_entity_id="ENT-001",
                from_field="id",
                to_entity_id="ENT-002",
                to_field="owner_id",
                cardinality="one_to_many",
                required=True,
            )
        ],
        design_rationale="Authentication with owner-scoped product CRUD.",
        data_controls=["Owner isolation"],
        unresolved_questions=[],
    )


def architecture():
    return ArchitectureDesign(
        title="Auth and CRUD architecture",
        views=[
            dict(
                kind="infrastructure",
                title="Web/API/storage",
                nodes=[
                    dict(
                        node_id="api",
                        label="Application API",
                        responsibility="Authorize requests",
                        technology="Approved API stack",
                        status="approved",
                        evidence=[dict(reference_id="REQ-001")],
                    ),
                    dict(
                        node_id="db",
                        label="Application store",
                        responsibility="Persist users and products",
                        technology="Approved SQL store",
                        status="approved",
                        evidence=[dict(reference_id="REQ-001")],
                    ),
                ],
                edges=[
                    dict(
                        source="api",
                        target="db",
                        label="Owner-scoped CRUD",
                        protocol="SQL",
                        status="approved",
                        evidence=[dict(reference_id="REQ-001")],
                    )
                ],
                controls=["JWT verification"],
                assumptions=[],
            ),
            dict(
                kind="ai",
                title="AI not required",
                nodes=[
                    dict(
                        node_id="no-ai",
                        label="No runtime AI",
                        responsibility="Deterministic application business API",
                        technology="Not applicable",
                        status="approved",
                        evidence=[dict(reference_id="REQ-001")],
                    )
                ],
                edges=[],
                controls=[],
                assumptions=[],
            ),
        ],
        coverage=[
            dict(
                requirement_id="REQ-001",
                node_ids=["api", "db"],
                rationale="Auth and owner-scoped CRUD",
            )
        ],
        decisions=[],
        unresolved_inputs=[],
    )


def azure_architecture():
    design = architecture()
    infrastructure = design.views[0]
    for node_id, name, consumer, purpose in (
        ("aks", "Azure Kubernetes Service (AKS)", "api", "Hosts the application API"),
        ("acr", "Azure Container Registry (ACR)", "aks", "Supplies application images"),
        ("vnet", "Azure Virtual Network", "aks", "Contains the hosted workloads"),
        ("monitor", "Azure Monitor", "aks", "Receives workload health metrics"),
        ("vault", "Azure Key Vault", "api", "Holds runtime secret references"),
    ):
        evidence = [dict(reference_id="REQ-001")]
        infrastructure.nodes.append(
            ArchitectureNode(
                node_id=node_id,
                label=name,
                technology=name,
                responsibility=purpose,
                status="proposed",
                evidence=evidence,
            )
        )
        infrastructure.edges.append(
            ArchitectureEdge(
                source=consumer if node_id in {"monitor", "vault"} else node_id,
                target=node_id if node_id in {"monitor", "vault"} else consumer,
                label=purpose,
                protocol="HTTPS",
                status="proposed",
                evidence=evidence,
            )
        )
        design.technology_stack.append(
            ArchitectureStackItem(
                layer="azure",
                name=name,
                purpose=purpose,
                component_ids=[node_id, consumer],
            )
        )
    return design


def dataset():
    return SyntheticDataset(
        title="Auth and CRUD fixture",
        tables=[
            dict(
                entity_id="ENT-001",
                columns=["id", "email"],
                rows=[[i, f"user{i}@example.test"] for i in range(1, 4)],
                record_count_rationale="Three identity fixtures",
            ),
            dict(
                entity_id="ENT-002",
                columns=["id", "owner_id", "name"],
                rows=[[i, (i % 3) + 1, f"Product {i}"] for i in range(1, 51)],
                record_count_rationale="Fifty CRUD records",
            ),
        ],
        scenario_coverage=[
            dict(
                test_id="TC-001",
                rows=[],
                execution_input="Use a contact without confirmed consent.",
            ),
        ],
        limitations=[],
    )
