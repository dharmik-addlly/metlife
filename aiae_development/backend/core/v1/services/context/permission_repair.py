"""Correct oversized permission fields in context drafts and revisions.

Keep the original grants and citations locally, accept only the requested
field replacements and revalidate the complete response before review.
"""

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Self

from pydantic import Field, StrictInt, ValidationError

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    reported_total,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPermission,
    PermissionAction,
    PermissionScope,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    schema_digest,
)

_MAX_CORRECTIONS = 8


class PermissionCorrection(StructuredOutput):
    """Shorten the requested parts of one permission without expanding access."""

    index: StrictInt = Field(ge=0)
    action: PermissionAction | None = None
    scope: PermissionScope | None = None


class PermissionCorrections(StructuredOutput):
    """Return one replacement per requested index, omitting unrequested fields."""

    corrections: list[PermissionCorrection] = Field(
        min_length=1, max_length=_MAX_CORRECTIONS
    )


@dataclass
class PermissionRepair:
    """Keep valid statements, grant identities, references and edit anchors local."""

    schema: type[StructuredOutput]
    error: StructuredResponseError
    draft: dict
    rows: list[dict]

    @classmethod
    def from_error(
        cls, schema: type[StructuredOutput], error: StructuredResponseError
    ) -> Self | None:
        """Select only oversized grant fields from the matching response schema."""
        info = error.diagnostics
        if (
            info["category"] != "schema"
            or info["schema_sha256"] != schema_digest(schema)
            or not error.raw_response
            or not 1 <= len(info["issues"]) <= _MAX_CORRECTIONS
            or any(issue.get("issue") != "string_too_long" for issue in info["issues"])
        ):
            return None
        try:
            draft = json.loads(error.raw_response)
        except ValueError, RecursionError:
            return None
        fields = ContextPermission.model_json_schema()["properties"]
        targets = {}
        for issue in info["issues"]:
            path = issue.get("path", [])
            if not path or path[-1] not in {"action", "scope"}:
                return None
            if any(type(part) is int and part < 0 for part in path):
                return None
            try:
                match path[:-1]:
                    case ["sections", int(i), "blocks", int(j), "permissions", int(k)]:
                        row = draft["sections"][i]["blocks"][j]
                        grant = row["permissions"][k]
                    case ["sections", int(i), "statements", int(j), "permission"]:
                        row = draft["sections"][i]["statements"][j]
                        grant = row["permission"]
                    case ["edits", int(i), "statement", "permission"]:
                        row = draft["edits"][i]["statement"]
                        grant = row["permission"]
                    case _:
                        return None
                name = path[-1]
                if (
                    not isinstance(grant[name], str)
                    or len(grant[name]) <= fields[name]["maxLength"]
                ):
                    return None
                if row["classification"] != "supported" or not row["source_references"]:
                    return None
                key = tuple(path[:-1])
                if key not in targets:
                    targets[key] = dict(
                        index=len(targets),
                        permission=grant,
                        source_references=row["source_references"],
                        fields=[],
                    )
                targets[key]["fields"].append(name)
            except KeyError, TypeError, IndexError:
                return None
        return cls(schema, error, draft, list(targets.values()))

    async def apply(
        self,
        provider: AIProvider,
        request: AIRequest,
        *,
        aliases: dict[str, str] | None = None,
    ) -> AIResult:
        """Expand grouped aliases only for the request that owns their mapping."""
        rows = self.rows
        if aliases:
            rows = [
                dict(
                    row,
                    source_references=[
                        aliases.get(ref, ref) for ref in row["source_references"]
                    ],
                )
                for row in rows
            ]
        result = await provider.generate(
            replace(
                request,
                system_instruction=load_agent_prompt(
                    AgentPromptName.SHARED_EVIDENCE_CONTRACT
                )
                + "\n\n"
                + render_prompt(
                    "context/context_package_service_messages",
                    "repair_permission_fields",
                ),
                messages=(
                    *request.messages,
                    AIMessage("user", json.dumps(rows, ensure_ascii=False)),
                ),
                response_schema=PermissionCorrections,
                recovery=True,
                prompt_version=request.prompt_version + "-permission-fields-v1",
            )
        )
        try:
            edits = PermissionCorrections.model_validate(result.output).corrections
            if len(edits) != len(self.rows) or {e.index for e in edits} != set(
                range(len(self.rows))
            ):
                raise self.error
            for edit in edits:
                target = self.rows[edit.index]
                values = edit.model_dump(exclude={"index"}, exclude_none=True)
                if values.keys() != set(target["fields"]):
                    raise self.error
                target["permission"].update(values)
            output = self.schema.model_validate(self.draft, strict=True)
        except ValidationError as exc:
            raise self.error from exc
        return replace(
            result,
            output=output,
            response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
            input_token_count=reported_total(
                (result.input_token_count, self.error.input_token_count)
            ),
            output_token_count=reported_total(
                (result.output_token_count, self.error.output_token_count)
            ),
            cached_input_token_count=reported_total(
                (result.cached_input_token_count, self.error.cached_input_token_count)
            ),
        )
