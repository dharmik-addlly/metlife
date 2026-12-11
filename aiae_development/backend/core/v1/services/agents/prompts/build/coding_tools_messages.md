<!-- Purpose: Describes truncated coding-tool evidence and how to retrieve relevant details. -->

# Coding tools prompts

## Cropped tool context

<!-- Purpose: Tells the coder to request narrower source ranges when large tool outputs were cropped. -->
<!-- prompt: cropped_tool_context -->
Tool bodies were cropped for this prompt. Treat omitted material as unknown and request narrower source ranges or searches when needed. Complete observations remain in QA.
<!-- /prompt -->

## Recover rejected edits

<!-- Purpose: Switch a stalled coding window to verified line edits on current source. -->
<!-- prompt: recover_edits -->
The previous coding window stopped with no usable edit. Read narrow, current source ranges, then change existing files with line_edits using the returned SHA-256 and line numbers. Use patch only to add new files or update task links. Start with a small coherent edit only when current evidence supports it. Complete the approved task and run its checks, or report the concrete blocker without repeating a rejected edit.
<!-- /prompt -->
