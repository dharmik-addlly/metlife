<!-- Purpose: Supplies the tested application to the task revision selector. -->

# Task revision prompts

## Select existing feature tasks requiring correction current

<!-- Purpose: Asks which existing feature tasks need reopening based on the current tested source. -->
<!-- prompt: select_existing_feature_tasks_requiring_correction_current -->
Use approved ownership and current evidence. Prior test results apply only
to their tested versions. If no existing task needs a supported correction,
return targets=[] and explain why in rationale. Review the current project below.
{previous_project}
<!-- /prompt -->

## Assign correction owners

<!-- Purpose: Allocates a subset of recorded obligations without expanding the selected development scope. -->
<!-- prompt: assign_correction_owners -->
For each listed correction property, select an owner from the supplied current task
assignments or integrated_review. Use the exact reviewer quotation, task outcomes
and native case links. Assign a task only when its evidenced current change addresses
that correction. For a shared change choose the selected task that can establish the
complete result after its prerequisites. Use integrated_review for earlier findings
retained as regression coverage or when the supplied assignments do not establish a
current task owner. The final integrated build must verify every listed correction on
its actual source and protected suite, including every integrated_review row.
<!-- /prompt -->
