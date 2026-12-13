<!-- Purpose: Adds runtime-selection requirements and the available environment catalogue. -->

# Runtime selection prompts

## Specify executable checks for every original test

<!-- Purpose: Requests executable checks for every original case and a public interface the verifier can exercise. -->
<!-- prompt: specify_executable_checks_for_every_original_test -->
For each original test case, specify real executable verification at the approved public boundary. Keep explicitly provisioned controller cases separate and preserve their original IDs.
<!-- /prompt -->

## Feedback from the Build review

<!-- Purpose: Preserves attributed project feedback for application implementation and independent verification. -->
<!-- prompt: reviewed_verification_evidence -->
Review comments appear in chronological order. For application corrections, compare the requested behavior with the approved requirement and current implementation. For a reported test defect, inspect the approved case, public contract, setup outcomes, state transitions and actual test body. Validate reported reproductions independently and preserve approved scope.

{comments}
<!-- /prompt -->

## Available operator provisioned environments

<!-- Purpose: Lists only the runtime environments provisioned by operators. -->
<!-- prompt: available_operator_provisioned_environments -->
Available operator-provisioned environments. Select only a listed profile that covers the required stack and checks, or report concrete blockers:
{dumps_catalogue}
<!-- /prompt -->
