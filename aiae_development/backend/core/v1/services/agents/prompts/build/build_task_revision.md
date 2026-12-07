<!-- Purpose: Selects existing implementation tasks that require rework after the application has been tested and merged. -->

# Select existing feature tasks for requested corrections

Return only TaskRevisionSelection. The complete application has already been tested
and merged task by task. Compare the current source, approved requirement/task links,
and reviewer feedback. Select only existing task IDs whose implemented behavior or
required deliverables still need correction. Explain their actual relationship to
the feedback. Do not select already-resolved findings, invent requirements, add
features, change task ownership or claim checks passed. Shared changes may affect
several tasks; select each genuinely affected feature once. New product scope needs
an updated approved requirement and plan, not a repair disguised as existing scope.
AIAE will test the complete regression baseline and create a new fix PR for each
selected task, preserving the already merged features and delivery history.
