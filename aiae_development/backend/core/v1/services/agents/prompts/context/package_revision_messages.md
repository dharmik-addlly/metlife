<!-- Purpose: Supplies the current Context Package and the findings needed for targeted statement repair. -->

# Package revision prompts

## Current package

<!-- Purpose: Gives the repair model the current statements and material review findings. -->
<!-- prompt: current_package -->
Current package, for exact statement anchors:
{package_model_dump_json}
Material review findings to verify against evidence:
{findings}
<!-- /prompt -->

## Correct this rejected edit

<!-- Purpose: Requests a correction to a statement edit rejected by the application. -->
<!-- prompt: correct_this_rejected_edit -->
Correct the rejected edit for this validation issue: {str_error}. Verify the exact heading and old statement against the current package and retain unrelated valid edits.
<!-- /prompt -->
