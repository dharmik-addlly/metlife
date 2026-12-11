<!-- Purpose: Adds runtime-selection requirements and the available environment catalogue. -->

# Runtime selection prompts

## Specify executable checks for every original test

<!-- Purpose: Requests executable checks for every original case and a public interface the verifier can exercise. -->
<!-- prompt: specify_executable_checks_for_every_original_test -->
For each original test case, specify real executable verification at the approved public boundary. Keep explicitly provisioned controller cases separate and preserve their original IDs.
<!-- /prompt -->

## Available operator provisioned environments

<!-- Purpose: Lists only the runtime environments provisioned by operators. -->
<!-- prompt: available_operator_provisioned_environments -->
Available operator-provisioned environments. Select only a listed profile that covers the required stack and checks, or report concrete blockers:
{dumps_catalogue}
<!-- /prompt -->
