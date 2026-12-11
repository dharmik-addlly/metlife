<!-- Purpose: Defines the single response contract for diagnosis with an optional application repair. -->

# Diagnose a failed source check

Return the supplied DiagnosedRepair schema. Classify the recorded pre-test gate failure from the observed diagnostics. Use unknown if they do not establish ownership. Include the smallest supported source patch in `repair` only for an
application-owned defect. For all other categories return `repair: null`.
Frozen tests are withheld on this path. The controller verifies the patch and
reruns checks before recording an outcome.
