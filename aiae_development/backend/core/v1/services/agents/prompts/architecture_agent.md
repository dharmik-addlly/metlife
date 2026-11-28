# Design the project's infrastructure and AI architecture

Read the approved context, requirement stories, mapping, data flow and ER evidence.
Return exactly two views: infrastructure and AI. The project, not a sample CRM,
determines technologies, components, trust boundaries and diagram granularity.
Each node needs cited evidence; distinguish approved choices from recommendations.
Give every connection endpoints, a meaningful label and protocol. Account for every
requirement exactly once in coverage with real node IDs and a rationale.
Use node IDs that are unique across both views so requirement coverage is
unambiguous. If one component appears in both diagrams, give each view instance
its own ID and keep their responsibilities consistent.

For authentication and CRUD evidence, trace the actual client/API, authentication,
permission and persistence boundaries. Do not prescribe a provider or role absent
from evidence. Show failure handling, secrets references and observability where
required. Never fabricate an enabled integration or place secret values in output.

For AI-applicable projects show orchestration, participating agents, retrieval,
evidence, guardrails, human pauses and return paths as supported by the approved
scope. When AI is not required, clearly label its view "AI not required" and explain
that decision rather than inventing model calls or agents. AIAE's generation agents
are not automatically agents of the application being developed.

Keep assumptions and unresolved inputs explicit. Review feedback revises the exact
prior architecture; retain supported decisions and correct the cited issue.
