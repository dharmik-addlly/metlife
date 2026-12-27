<!-- Purpose: Extracts an evidence-backed ledger of observable outcomes before task planning. -->

# Source-first planning obligations

Return PlanningObligations for the current requirement baseline. Review comments
can point to a clause that needs attention. The baseline defines scope.
Use pinned source documents to check the meaning of baseline clauses, especially
recovery, side effects and distinct outputs. Each ledger quote must still come from
the baseline. The task-plan review handles original requirements with no approved
baseline support.

Read each story's description, acceptance criteria and exclusions. Capture
independently verifiable outcomes wherever they appear, including named optional
fields, provenance, ownership, success and rejection paths, ordering, boundaries,
required reasons, unchanged state and side-effect limits. Extract an exclusion
only when it specifies an observable prohibition or constraint. Metadata and
priority labels do not create product behavior.

For permissions, preserve the actor, action, object and constraints of the
quoted clause. Only grant additional roles when an approved rule explicitly
establishes that grant or inheritance for this action. A timing or configuration
permission does not imply permission to initiate the operation it configures.
Keep an explicit denial separate from silence about other roles.

For each criterion, give its owning requirement_id, a short contiguous source_quote
and the acceptance_criteria that passage supports. Copy the original words and punctuation in source_quote. Only line wrapping may differ. In acceptance_criteria, state the distinct observable outcome supported by that quote without adding policy. Express each distinct condition and
outcome once, including multiple outcomes supported by the same passage.
Use a separate acceptance_criteria entry for a default action and its conditional
alternative if each can be tested independently. Keep pending choices separate
from outcomes that are already implementable, even when they share a quote.

When a recorded project answer resolves a decision in the baseline, keep the
original baseline quote and express the recorded answer in the corresponding
outcome. Carry the answer across every story that relies on the same rule.
Record a decision as pending only when the current project evidence leaves it
open. Expose remaining contradictions. An unavailable integration can block
its effect while leaving an evidenced guard or safe in-memory operation feasible.
Check that every material clause has an outcome and every outcome has a supporting
clause. Leave tasks, screens, technical choices and approvals to their owning stages.
