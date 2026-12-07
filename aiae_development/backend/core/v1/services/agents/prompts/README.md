# AIAE prompts by lifecycle stage

| Folder | Prompts |
| --- | --- |
| `context/` | Clarification, project chat, Context Package drafting, AI coverage review, repair, and source preparation |
| `requirements/` | Requirements drafting, story expansion, and revisions |
| `data_design/` | Source inventory, field mapping, flow, and entity model |
| `solution_design/` | Architecture |
| `test_cases/` | Acceptance test cases |
| `interactive_prototype/` | Screen inventory, application generation, review retries, and repair |
| `synthetic_test_data/` | Synthetic test data |
| `implementation_plan/` | Work planning, obligations, reviews, and test prerequisites |
| `build/` | Runtime selection, coding, verification, review, diagnosis, and code changes |
| `application_testing/` | Business acceptance testing |
| `shared/` | Evidence rules, general AI reviewer, and reusable request messages |

Put authored model instructions in these Markdown folders, not in application code.
Start each prompt file with a one-line `<!-- Purpose: ... -->` comment that explains
what the file does. Add a separate purpose comment immediately before each named
passage's opening marker to explain its specific job. These notes are for maintainers
and are not sent to the model.

Use `load_agent_prompt(AgentPromptName.X)` for a whole prompt. For a named passage in
a `*_messages.md` file, call `render_prompt("stage/file", "name", ...)`. Put that
passage between `<!-- prompt: name -->` and `<!-- /prompt -->` and use named placeholders
for runtime evidence. Double literal braces in template text. Data inserted into a
placeholder is not interpreted as template syntax.

Keep validation, role checks, schema fields, state changes, and data assembly
in code. The backend tests reject inline prompt prose at model request boundaries
and verify that registered prompts resolve from their stage folder.
