<!-- Purpose: Turns the selected runtime profile into instructions for application and verification generation. -->

# Prompt context prompts

## Runtime instruction

<!-- Purpose: Supplies the runtime ID, check commands, and actual JUnit output requirements. -->
<!-- prompt: runtime_instruction -->
## Selected runtime contract
{model_dump_json_indent}
Use runtime_id={profile_id}. Native tests must write real JUnit XML to the configured paths. Commands substitute ${{PROJECT}}, ${{WORK}}, ${{VERIFICATION}}, ${{DEVELOPER_REPORT}} and ${{ACCEPTANCE_REPORT}}. Native test processes receive AIAE_PROJECT_DIR (candidate root), AIAE_VERIFICATION_DIR (protected test root), AIAE_DEVELOPER_REPORT and AIAE_ACCEPTANCE_REPORT. PROJECT is a command placeholder, not an environment variable. Resolve candidate files with AIAE_PROJECT_DIR, never verification __file__ parents or filesystem-root aliases. The controller's Python is infrastructure; it does not prescribe the application language.
<!-- /prompt -->
