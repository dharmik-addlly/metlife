<!-- Purpose: Packages current source, execution evidence, and file ownership for failure diagnosis. -->

# Diagnosis prompts

<!-- Purpose: Includes the latest independently reviewed fixture change when that exact suite ran. -->
<!-- prompt: tested_fixture_revision -->
The executed suite includes the following reviewed change.
{revision}
If the failing assertion comes from this change, compare its expected behavior with the approved requirement, the actual observation and the application's implementation. Identify the requirement or setup evidence that would justify changing the assertion again. A passing earlier test or a reference to a review comment alone cannot establish that the new assertion is wrong.
<!-- /prompt -->

## Current source

<!-- Purpose: Shows the exact failed execution and marks application and verification boundaries before diagnosis. -->
<!-- prompt: current_source -->
Current source:
{prompt_project_project}
Application-owned paths (including developer tests):
{project_files}
Frozen verification:
{else_none}
Latest actual execution:
{check_feedback_result}
All executed failures. Inspect each against the supplied ownership lists before choosing one repair category:
{dumps_failures}
<!-- /prompt -->
