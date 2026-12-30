"""Prepare evidence for a Data Flow outline retry.

Repeated scenario labels, citations and sample values use shorter encodings
so the planner can read the same evidence on its second attempt.
"""

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.data_design.tabular_evidence import compact_csv_sample
from core.v1.services.requirements.baseline_contract import pack_review_scenarios


def compact_outline_sources(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Share repeated statuses, sample constants and citations; retain every clause."""
    return tuple(
        pack_review_scenarios(compact_csv_sample(compact_context_citations(source)))
        for source in sources
    )
