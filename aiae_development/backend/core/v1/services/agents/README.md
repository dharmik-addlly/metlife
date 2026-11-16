# Agent package structure

The agent subsystem has five focused packages.

| Package | Responsibility |
| --- | --- |
| `runtime` | Provider contracts, structured output schemas and checkpoint-safe state |
| `prompts` | Fixed Markdown prompts and safe prompt loading |
| `nodes` | Small specialized functions that call Context and Requirements services |
| `graph` | Graph definition, validation, execution, resume and checkpoint management |
| `workflow` | Application entry point, code commands and streamed events |

## Allowed dependency direction

```text
runtime <- nodes <- graph <- workflow <- API
    ^          ^         ^
    +----------+---------+--- prompts and domain services
```

- `runtime` does not depend on graph, nodes, workflow or database models.
- `nodes` do not depend on graph or workflow.
- `graph` does not depend on workflow.
- External callers use the public interfaces in each package's `__init__.py`.
- Agent Python modules stay at or below 200 lines.

The architecture tests enforce these rules.
