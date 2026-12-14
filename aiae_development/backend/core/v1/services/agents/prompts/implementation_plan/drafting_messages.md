<!-- Purpose: Separates the outcome inventory pass from the implementation task breakdown. -->

# Drafting prompts

## Extract the required observable outcomes from the

<!-- Purpose: Extracts observable requirement outcomes before work is divided into tasks. -->
<!-- prompt: extract_the_required_observable_outcomes_from_the -->
Extract the current requirement baseline's observable outcomes into the assigned planning-obligations ledger. Do not decompose implementation tasks in this pass.
<!-- /prompt -->

## Derive the complete implementation task breakdown from

<!-- Purpose: Derives the task breakdown from requirements, Data Design, and the verified outcome ledger. -->
<!-- prompt: derive_the_complete_implementation_task_breakdown_from -->
Develop the complete TaskPlan from the current requirements, data design and source-first outcome ledger. The ledger checks coverage and cannot authorize new scope.
<!-- /prompt -->

<!-- Purpose: Gives the planner operator-provisioned acceptance capabilities. -->
<!-- prompt: configured_acceptance_environment -->
## Configured Build acceptance environment

{acceptance_context}
<!-- /prompt -->
