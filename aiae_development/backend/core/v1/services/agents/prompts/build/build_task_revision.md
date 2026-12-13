<!-- Purpose: Selects existing implementation tasks that require rework after the application has been tested and merged. -->

# Select existing feature tasks for requested corrections

Return only TaskRevisionSelection. The complete application has already been tested
and merged task by task. Compare the current source, approved requirement/task links,
and reviewer feedback. Select only existing task IDs whose implemented behavior or
required deliverables still need correction. Explain their actual relationship to
the feedback. Do not select already-resolved findings, invent requirements, add
features, change task ownership or claim checks passed. For a shared change, select each existing task with an evidenced affected outcome or deliverable once. Do not select a task just because it imports the shared component. New product scope needs
an updated approved requirement and plan, not a repair disguised as existing scope.
AIAE will test the complete regression baseline and create a new fix PR for each
selected task, preserving the already merged features and delivery history.

For each selected task return one target with its task_id, kind and a verbatim
feedback_quote from the reviewer that supports the assignment. Choose
application_source when the product's implementation, configuration or shipped
assets must change on the reviewed source. Use it for mixed application and
verification work as well. Choose verification_or_evidence when the requested
correction can be satisfied entirely in protected tests, measurements or review
evidence. Use the approved requirements and the current source to determine
whether an application change is still needed.
