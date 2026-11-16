# Service package rules

Each first-level folder represents one business or platform capability. Package
names use nouns such as `context`, `requirements`, `source` and `workspace`.

## Public interface

- Each domain package documents its purpose in `__init__.py`.
- APIs import domain services through that package interface.
- Internal modules may import the exact implementation they need.
- Module names describe one responsibility. Avoid generic names such as
  `helpers.py` or names that repeat the parent package without adding meaning.

## Dependency direction

```text
API -> service package -> storage, integrations, API models and database models
```

- API modules do not import database models.
- API models and database models do not import each other.
- Services perform mapping between transport models and persistent models.
- Lower-level packages never import API route modules.

These boundaries are checked by `tests/test_architecture_boundaries.py`.
