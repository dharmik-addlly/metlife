<!-- Purpose: Packages current source, execution evidence, and file ownership for failure diagnosis. -->

# Diagnosis prompts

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
