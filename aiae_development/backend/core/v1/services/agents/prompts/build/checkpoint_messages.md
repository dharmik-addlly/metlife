<!-- Purpose: Supplies the instruction used when resumed source needs fresh check results. -->

# Checkpoint prompts

## Rerun checks after instruction change

<!-- Purpose: Requires both developer and acceptance checks to rerun after trusted execution instructions change. -->
<!-- prompt: rerun_checks_after_instruction_change -->

Coding instructions or the trusted executor changed. Keep saved source and
diagnostics, but rerun current developer and frozen acceptance checks under the
current executor before claiming a pass.
<!-- /prompt -->
