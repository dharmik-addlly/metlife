"""Review generated artifacts against their evidence before human approval.

Business completeness and semantics remain model judgments. The application only
requires actionable, cited findings and prevents an unresolved review from passing.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections import Counter
from collections.abc import Callable, Set
from contextlib import suppress
from copy import deepcopy
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import batched
from time import perf_counter
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.code_evidence import (
    matches_scoped_quote as _matches_scoped_quote,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    FirstFrameRetry,
    _schema_contract,
    combine_results,
    reported_total,
    request_digest,
    versioned_evidence_request,
)
from core.v1.services.agents.runtime.decision_evidence import (
    answered_question_keys,
    question_key,
)
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review_models import (
    ArchitectureSubjectReview,
    ArtifactQualityReview,
    CoverageCheck,
    IndexedContextReview,
    IndexedReview,
    PassageReview,
    ReviewCoveragePatch,
    ReviewFinding,
    ScopedRepairReview,
    StatementMatch,
    StoryScenarioReview,
    SubjectReview,
    _story_coordinate,
    _story_pointer,
)
from core.v1.services.agents.runtime.review_references import (
    assertion_choices,
    bind_reference_choices,
    normalize_matches,
    normalize_reference,
    reference_choices,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    SourceInventoryItem,
    TestCaseBaselineOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    recover_corrections,
)
from core.v1.services.context.package_passages import project_passages
from core.v1.services.context.source_inventory import (
    CASE_ROW_ID,
    inventory_rows,
    owning_paths,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import DomainError, ProviderUnavailableError

logger = logging.getLogger(__name__)
ARTIFACT_REVIEW_VERSION = "artifact-quality-review-v18"


class InvalidReviewResponseError(ProviderUnavailableError):
    """The reviewer returned no usable verdict, so there is no finding to repair."""

    recoverable_response = True

    def __init__(self, *, diagnostics: dict | None = None) -> None:
        """Keep structural validation diagnostics separate from provider content."""
        self.diagnostics = diagnostics or {}
        self.usage: tuple[AIResult, ...] = ()
        super().__init__(
            "provider_invalid_response",
            message="The automated reviewer could not verify this version.",
        )


class QualityReviewError(ProviderUnavailableError):
    """Carry concrete review findings into the existing bounded repair loop."""

    rejected_candidate_hash: str | None = None

    def __init__(self, review: ArtifactQualityReview) -> None:
        """Expose structured review details to the bounded repair loop."""
        keys = sorted(
            {
                finding.item_key
                for finding in review.findings
                if finding.item_key
                and re.fullmatch(r"(?:REQ|TC)-[0-9]{3,6}", finding.item_key)
            }
        )
        scope = f" for {', '.join(keys[:5])}" if keys else ""
        super().__init__(
            "provider_invalid_response",
            message=f"The generated content did not pass the evidence checks{scope}.",
        )
        self.review = review
        self.usage: tuple[AIResult, ...] = ()
        self.detail = review.model_dump_json()
        self.item_reviews: dict[str, ScopedRepairReview] = {}

    @classmethod
    def raise_for_failures(cls, results: list[ArtifactQualityReview | None]) -> None:
        """Combine all rejected checks into one repair of the shared draft."""
        failed = [result for result in results if result is not None]
        if failed:
            raise cls(
                ArtifactQualityReview(
                    coverage=[row for review in failed for row in review.coverage],
                    decision_checks=[
                        row for review in failed for row in review.decision_checks
                    ],
                    findings=[row for review in failed for row in review.findings],
                )
            )

    @property
    def unresolved(self) -> ScopedRepairReview:
        """Keep only unresolved checks and findings in the repair request."""
        return ScopedRepairReview(
            coverage=[row for row in self.review.coverage if row.status != "covered"],
            decision_checks=[
                row for row in self.review.decision_checks if row.status != "consistent"
            ],
            findings=self.review.findings,
        )

    @property
    def repair_detail(self) -> str:
        """Serialize only the findings the writer can act on."""
        return self.unresolved.model_dump_json()

    @property
    def can_repair_checkpoint(self) -> bool:
        """Require an identified candidate and a concrete blocking correction."""
        return (
            not self.retry_stopped
            and bool(self.rejected_candidate_hash)
            and any(
                _blocks_review(f)
                and f.location.strip()
                and f.issue.strip()
                and f.correction.strip()
                for f in self.review.findings
            )
        )


def _text_values(value: object) -> list[str]:
    """Read field text without inventing evidence from serialized metadata."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _text_values(item)]
    if isinstance(value, list):
        return [text for item in value for text in _text_values(item)]
    return []


def _candidate_locations(value: object) -> dict[str, object]:
    """Index exact JSON pointers and stable item IDs for covered evidence."""
    locations = {}
    aliases = {}

    def index(item: object, path: str) -> None:
        """Record the structural path for a field that supports review findings."""
        locations[path] = item
        if isinstance(item, dict):
            for key in ("case_id", "scenario_id", "requirement_id", "heading", "path"):
                label = item.get(key)
                if isinstance(label, str):
                    aliases.setdefault(label, []).append(item)
            for key, child in item.items():
                escaped = key.replace("~", "~0").replace("/", "~1")
                index(child, f"{path}/{escaped}")
        elif isinstance(item, list):
            for position, child in enumerate(item):
                index(child, f"{path}/{position}")

    index(value, "")
    locations.update(
        {
            key: values[0]
            for key, values in aliases.items()
            if len(values) == 1 and key not in locations
        }
    )
    if isinstance(value, dict):
        locations.update(value)
    return locations


def _check_repeated_open_questions(
    answered: set[str], locations: dict[str, object]
) -> None:
    """Require an existing reply to be applied or narrowed to the unresolved detail."""
    repeated = {}
    for path, value in locations.items():
        if not path.startswith("/"):
            continue
        field = path.rsplit("/", 1)[-1]
        if field in {
            "blockers",
            "open_questions",
            "open_decisions",
            "unresolved_decisions",
            "unresolved_questions",
            "unresolved_inputs",
        } and isinstance(value, list):
            repeated.update(
                (f"{path}/{index}", item)
                for index, item in enumerate(value)
                if isinstance(item, str) and question_key(item) in answered
            )
        elif isinstance(value, dict) and value.get("classification") == "open_item":
            item = value.get("text")
            if isinstance(item, str) and question_key(item) in answered:
                repeated[f"{path}/text"] = item
    if repeated:
        raise QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=f"Recorded project reply to {question}",
                        candidate_location=location,
                        status="conflict",
                        explanation="The candidate repeats the original question.",
                    )
                    for location, question in repeated.items()
                ],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        location=location,
                        evidence=question,
                        issue="A saved reply exists for this repeated question.",
                        correction=(
                            "Apply the supported answer. If a detail is still missing "
                            "or conflicts with evidence, ask for that detail only."
                        ),
                        severity="material",
                        confidence="high",
                    )
                    for location, question in repeated.items()
                ],
            )
        )


_REQUIREMENT_EVIDENCE_PATH = re.compile(
    r"/(?:requirements/\d+/(?:description|implementation_details/\d+/detail|"
    r"acceptance_scenarios/\d+/(?:given|when|then|coverage_rationale)|"
    r"exclusions/\d+|dependencies/\d+)|(?:assumptions|open_questions)/\d+)"
)


_FIXTURE_ROW = r"/tables/ENT-\d+/rows/[1-9]\d*"


def _prototype_screen_pointer(location: str) -> bool:
    """A screen may name controls, but every path must be the same HTML field."""
    if not re.match(r"SCR-\d{3,}\b", location):
        return False
    # A breadcrumb can end with the sole field after one or more screen IDs.
    if re.fullmatch(r"(?:SCR-\d{3,} / )+/html", location):
        return True
    # Some reviews annotate the single HTML document as its own first
    # result. Accept only the redundant pair, never an indexed path alone.
    location = re.sub(r" \(/html -> /html\[0\]\)\Z", " (/html)", location)
    # Accept repeated /html#control, /html @ handler and /html: /html
    # annotations. Never infer the field from a quote or a competing path.
    annotations, count = re.subn(r"(?<=[\s(])/html(?=[#\s:),]|$)", "", location)
    # Slashes also separate two screen names or two words in a UI label.
    # Exclude only those separators, never a leading slash or a subpath.
    annotations = re.sub(r"\s+/\s+(?=SCR-\d+\b)", " ", annotations)
    annotations = re.sub(r"(?<![\w/])[A-Za-z]+/[A-Za-z]+(?![\w/])", "", annotations)
    return count > 0 and not re.search(r"[/\\\r\n]", annotations)


def candidate_pointer(location: str, candidate_type: str) -> str:
    """Accept a JSON fragment qualified by the exact type under review."""
    if candidate_type == "VerificationSuite" and (
        location in {r"\/contract", r"\\/contract"}
        or re.fullmatch(
            r"[A-Za-z][A-Za-z0-9 _-]* \(/contract\)"
            r"(?: [A-Za-z0-9 _-]+(?:\.\.[A-Za-z0-9_-]+)?)?",
            location,
        )
    ):
        # The assembled suite can describe its partitions around one explicit
        # pointer. Evidence still has to match the contract itself.
        return "/contract"
    if location.startswith(candidate_type + "#/"):
        location = location.removeprefix(candidate_type)
    if candidate_type == "RequirementsBaselineOutput" and location.startswith(
        (r"\/", "^/", "//requirements/")
    ):
        # Some reviewers prefix every pointer with a literal root marker.
        # Accept only an exact field path. Never interpret it as a pattern.
        pointer = (
            location[1:]
            if location.startswith("//")
            else location.removeprefix("^").replace(r"\/", "/")
        )
        if _REQUIREMENT_EVIDENCE_PATH.fullmatch(pointer):
            return pointer
    # Some responses wrap a single pointer in a JSON string. Only unwrap
    # recognized paths, without guessing a location from the quoted text.
    wrapped = re.fullmatch(r'\{\s*"pointer"\s*:\s*"([^"]+)"\s*\}', location)
    path = wrapped[1] if wrapped else location
    fixture = "/" + path.replace(r"\/", "/").lstrip("/")
    if re.fullmatch(
        _FIXTURE_ROW + r"(?:/\d+)?|/tables/ENT-\d+/columns/\d+"
        r"|/scenario_coverage/TC-\d+/(?:execution_input|reason|seed_mode|disposition)",
        fixture,
    ):
        return fixture
    if (
        candidate_type == "RequirementsBaselineOutput"
        and wrapped
        and _REQUIREMENT_EVIDENCE_PATH.fullmatch(wrapped[1])
    ):
        return wrapped[1]
    if candidate_type == "PrototypeApplication" and (
        location in {r"\/html", r"\\/html"}
        or _prototype_screen_pointer(location)
        or re.fullmatch(r"/html(?: -> script)? \([^()/\\\r\n]+\)", location)
        or re.fullmatch(r"/?html#[A-Za-z_][A-Za-z0-9_-]*", location)
        or location.endswith(" in /html")
        or re.fullmatch(r"https?://[^/?#]+/html", location)
        or re.fullmatch(r"https?://[^/?#]+/candidate-for-review\.json#/html", location)
    ):
        # A screen, control or function can qualify the prototype's single HTML field.
        # The verdict still needs a verbatim quote from that field.
        return "/html"
    return _candidate_pointer(location)


def _candidate_pointer(location: str) -> str:
    """Normalize unambiguous pointer spellings before verifying the quoted text."""
    if location.startswith("json_pointer:"):
        path = location.removeprefix("json_pointer:").lstrip()
        if path.startswith("/"):
            return path
    if re.fullmatch(r'"[^"]+"', location):
        path = location[1:-1]
        if path.startswith(("/", "#/", "candidate-for-review.json#/")) or (
            "/" in path and re.fullmatch(_DESIGN_POINTER, "/" + path)
        ):
            location = path
    if "/" in location and re.fullmatch(_DESIGN_POINTER, "/" + location):
        location = "/" + location
    if location.startswith("candidate-for-review.json#/"):
        location = location.removeprefix("candidate-for-review.json")
    if location.startswith("#/"):
        return location[1:]
    path = (
        "$." + location
        if "[" in location and re.match(r"^[A-Za-z_]", location)
        else location
    )
    if not re.fullmatch(r"\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*)\])+", path):
        return location
    parts = re.findall(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[([0-9]+)\]", path)
    return "/" + "/".join(field or index for field, index in parts)


_ITEM_SELECTOR = re.compile(
    r"""\$\.(?P<array>cases|stories|requirements)\[\?\(@\.(?P<field>case_id|requirement_id)"""
    r"""\s*==\s*(?P<quote>['"])(?P<item_id>(?:TC|REQ)-[0-9]+)(?P=quote)\)\]"""
    r"(?P<tail>(?:\.[A-Za-z_][A-Za-z0-9_]*|\[(?:0|[1-9][0-9]*)\])*)"
)


def _fixture_row_quote(row: list[object], quote: str) -> bool:
    """Match a verbatim span of complete adjacent cells in the cited row only."""
    fragment = quote.removeprefix("[").removesuffix("]")
    if not fragment:
        return False
    cells = [
        json.dumps(cell, ensure_ascii=False, separators=(",", ":")) for cell in row
    ]
    for start, cell in enumerate(cells):
        if not fragment.startswith(cell) or (quote.startswith("[") and start):
            continue
        span = cell
        end = start + 1
        while len(span) < len(fragment) and end < len(cells):
            span += "," + cells[end]
            end += 1
        if span == fragment and (not quote.endswith("]") or end == len(cells)):
            return True
    return False


def _item_field_pointer(location: str, locations: dict[str, object]) -> str:
    """Resolve an explicitly named field only on a uniquely indexed item."""
    if location not in locations and (
        alias := re.fullmatch(r"((?:REQ|TC)-[0-9]+(?:-SC-[0-9]+)?)([./].+)", location)
    ):
        item = locations.get(alias[1])
        if isinstance(item, dict):
            suffix = alias[2]
            pointer = (
                _candidate_pointer(f"${suffix}") if suffix.startswith(".") else suffix
            )
            root = next(
                (
                    path
                    for path, value in locations.items()
                    if path.startswith("/") and value is item
                ),
                None,
            )
            if root is not None and pointer.startswith("/"):
                return root + pointer
    return location


def _quote_location(
    location: str,
    quote: str,
    locations: dict[str, object],
    context_statements: dict[str, str] | None,
) -> str | None:
    """Bind each quote to its claimed field or an unambiguous Context statement."""
    needle = " ".join(quote.split())
    if not needle or location.startswith("ref:"):
        return None
    if selector := _ITEM_SELECTOR.fullmatch(location):
        array = selector["array"]
        field, prefix = (
            ("case_id", "TC-") if array == "cases" else ("requirement_id", "REQ-")
        )
        if selector["field"] != field or not selector["item_id"].startswith(prefix):
            return None
        items = locations.get(f"/{array}")
        indices = [
            index
            for index, item in enumerate(items if isinstance(items, list) else [])
            if isinstance(item, dict) and item.get(field) == selector["item_id"]
        ]
        if len(indices) != 1:
            return None
        location = _candidate_pointer(f"$.{array}[{indices[0]}]{selector['tail']}")
    location = _item_field_pointer(location, locations)
    claimed = locations.get(location)
    if (
        isinstance(claimed, list)
        and re.fullmatch(_FIXTURE_ROW, location)
        and _fixture_row_quote(claimed, quote.strip())
    ):
        return location
    quoted_at_claim = any(
        needle in " ".join(text.split()) for text in _text_values(claimed)
    )
    if context_statements is None:
        return location if quoted_at_claim else None
    if claimed is not None and not quoted_at_claim:
        return None
    if location in context_statements:
        return location if needle in context_statements[location] else None
    matches = [
        path for path, statement in context_statements.items() if needle in statement
    ]
    return matches[0] if len(matches) == 1 else None


_NEED_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-[0-9]+\b")
COVERAGE_ID = re.compile(r"^\s*(?:\*\*|`)?([\w-]+)(?=[\s:`*]|$)")
_FLOW_CASE_HEADING = re.compile(r"^(REQ-\d+)\s*[:/]\s*(REQ-\d+-SC-\d+)\b")


def _qualified_flow_case(text: str) -> str | None:
    """Read a single parent/child heading. An empty value marks an ambiguous claim."""
    heading = _FLOW_CASE_HEADING.match(text)
    if not heading:
        return None
    parent, case = heading.groups()
    title = text[heading.start(2) :].partition(":")[0]
    if case.partition("-SC-")[0] != parent or set(
        re.findall(r"\bREQ-\d+-SC-\d+\b", title)
    ) != {case}:
        return ""
    return case


_DESIGN_POINTER = r"/[a-z_]+(?:/[a-z_0-9]+)*"
_DESIGN_CITATION = re.compile(rf"([a-z_]+|STEP-[0-9]{{3}}) \(({_DESIGN_POINTER})\)")


def _design_quote_pointer(
    location: str, quote: str, locations: dict[str, object]
) -> str | None:
    """Recover a quote only from the exact field or scopes named by the review."""
    needle = " ".join(quote.split())
    if not needle or location in locations:
        return None
    pointer = "/" + location.lstrip("/")
    if re.fullmatch(_DESIGN_POINTER, pointer):
        value = locations.get(pointer)
        return (
            pointer
            if isinstance(value, str) and needle in " ".join(value.split())
            else None
        )

    paths = set()
    for citation in location.strip().removesuffix(",").split(","):
        wrapped = _DESIGN_CITATION.fullmatch(citation.strip())
        if not wrapped:
            return None
        label, path = wrapped.groups()
        if path not in locations:
            return None
        if label.startswith("STEP-"):
            step = re.match(r"^/steps/[0-9]+(?=/|$)", path)
            node = locations.get(step[0]) if step else None
            if not isinstance(node, dict) or node.get("step_id") != label:
                return None
        elif path.split("/")[1] != label:
            return None
        paths.add(path)
    matches = [
        path
        for path, text in locations.items()
        if isinstance(text, str)
        and any(path == cited or path.startswith(cited + "/") for cited in paths)
        and needle in " ".join(text.split())
    ]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class ReviewEvidenceScope:
    """Constrain citations and select evidence for an item-specific retry."""

    reference_pattern: re.Pattern[str]
    permits: Callable[[str, str], bool]
    patch_sources: Callable[[set[str]], tuple[AISource, ...]]
    patch_guidance: Callable[[set[str]], str]


@dataclass(frozen=True)
class ReviewFieldIndex:
    """Bind stable references to exact candidate fields and eligible coverage IDs."""

    references: dict[str, str]
    eligible: dict[str, set[str]]
    prompt_content: str | None = None
    flow_case_ids: frozenset[str] | None = None
    grouped_case_sources: Callable[[set[str]], tuple[AISource, ...]] | None = None

    def grouped_claims(self, review: ArtifactQualityReview) -> dict[int, set[str]]:
        """Recheck ambiguous global claims without treating them as route proofs."""
        if not self.grouped_case_sources:
            return {}
        # State and permission checks omit runtime paths, but still index each
        # external scenario's own reason. Only the full inventory can bind a
        # group of runtime cases to its parent.
        external = {
            key
            for key, paths in self.eligible.items()
            if (self.flow_case_ids is None or key in self.flow_case_ids)
            and any(path.startswith("/non_flow_scenarios/") for path in paths)
        }
        groups = {}
        for i, row in enumerate(review.coverage):
            if row.status != "covered":
                continue
            heading = row.evidence.partition(":")[0].strip()
            if (parent := _FLOW_CASE_HEADING.match(heading)) and (
                _qualified_flow_case(heading) == ""
            ):
                owner = parent[1]
                cases = set(re.findall(r"\bREQ-\d+-SC-\d+\b", heading))
                if (
                    self.flow_case_ids
                    and cases <= self.flow_case_ids - external
                    and all(key.startswith(owner + "-SC-") for key in cases)
                ):
                    groups[i] = {owner}
                continue
            fields = re.split(r"\s*(?:,|/|\band\b)\s*", heading)
            if len(fields) < 2 or not re.fullmatch(r"REQ-\d+-SC-\d+", fields[0]):
                continue
            owner = fields[0].partition("-SC-")[0]
            keys = {
                f"{owner}-{key}" if key.startswith("SC-") else key for key in fields
            }
            if (
                len(keys) == len(fields)
                and keys <= external
                and all(key.startswith(owner + "-SC-") for key in keys)
            ):
                groups[i] = keys
        return groups

    def scoped_references(self, keys: set[str]) -> dict[str, str]:
        """Expose only the fields eligible for this batch of coverage IDs."""
        allowed = set().union(*(self.eligible.get(key, set()) for key in keys))
        return {key: path for key, path in self.references.items() if path in allowed}

    def batch_bytes(self, output: BaseModel, keys: set[str]) -> int:
        """Count the variable candidate, checklist and citation bytes for a batch."""
        messages, _ = _reference_messages(
            self.scoped_references(keys), output, field_index=self, evidence_scope=None
        )
        return (
            len((self.prompt_content or "").encode())
            + len(json.dumps(sorted(keys)).encode())
            + sum(len(m.text.encode()) + 64 for m in messages)
        )

    def paths(self, check: CoverageCheck) -> set[str] | None:
        """Return the candidate fields eligible to support this coverage claim."""
        match = COVERAGE_ID.match(check.evidence)
        if self.flow_case_ids is not None:
            case = _qualified_flow_case(check.evidence)
            if case is not None:
                if case not in self.flow_case_ids:
                    return set()
                # The parent consistency graph omits runtime case paths. A
                # verified parent/case heading may use that parent's fields.
                parent = case.partition("-SC-")[0]
                return self.eligible.get(case, self.eligible.get(parent, set()))
            if match and "-SC-" in match[1]:
                return (
                    self.eligible.get(match[1], set())
                    if match[1] in self.flow_case_ids
                    else set()
                )
        return self.eligible.get(match[1]) if match else None

    def citation_message(
        self,
        output: BaseModel,
        review: ArtifactQualityReview,
        indices: set[int],
        fields: dict[str, str],
        rows: str,
        *,
        context_rules: bool,
    ) -> tuple[AIMessage, tuple[str, ...]]:
        """Offer each disputed row only the references eligible for its claim."""
        by_path = {path: key for key, path in self.references.items() if path in fields}
        choices = {}
        for i in sorted(indices):
            paths = self.paths(review.coverage[i]) or set()
            choices[i] = sorted(by_path[path] for path in paths)
        field_text = json.dumps(
            {key: fields[path] for path, key in by_path.items()}, ensure_ascii=False
        )
        if context_rules or isinstance(output, RequirementsBaselineOutput):
            text = render_prompt(
                "shared/quality_review_messages",
                "context_citation_patch"
                if context_rules
                else "requirement_citation_patch",
                rows=rows,
                choices=json.dumps(choices),
                fields=field_text,
            )
        elif type(output).__name__ in {"MappingFeasibilityDesign", "PrototypePlan"}:
            text = render_prompt(
                "shared/quality_review_messages",
                "plan_citation_patch"
                if type(output).__name__ == "PrototypePlan"
                else "mapping_citation_patch",
                rows=rows,
                choices=json.dumps(choices),
                fields=field_text,
            )
        else:
            text = render_prompt(
                "shared/quality_review_messages",
                "case_citation_patch"
                if isinstance(output, TestCaseBaselineOutput)
                else "flow_citation_patch",
                rows=rows,
                choices=json.dumps(choices),
                fields=field_text,
            )
        return AIMessage("user", text), tuple(by_path.values())


def _apply_coverage_patch(
    review: ArtifactQualityReview,
    patch: ReviewCoveragePatch,
    indices: set[int],
    missing_ids: set[str],
    scoped_fields: dict[str, str],
    *,
    candidate_type: str,
    repair_quote: bool = False,
    reselect: bool = False,
    allow_partial: bool = False,
) -> ArtifactQualityReview:
    """Preserve valid rows, decision checks and findings across citation retries."""
    counts = Counter(entry.coverage_index for entry in patch.corrections)
    corrections = {
        entry.coverage_index: entry
        for entry in patch.corrections
        if counts[entry.coverage_index] == 1
        and entry.coverage_index in indices
        and entry.evidence == review.coverage[entry.coverage_index].evidence
    }
    added_ids = {
        match[1]
        for entry in patch.missing_coverage
        if (match := COVERAGE_ID.match(entry.evidence))
    }
    if (
        not counts.keys() <= indices
        or not added_ids <= missing_ids
        or (
            not allow_partial
            and (corrections.keys() != indices or added_ids != missing_ids)
        )
        or not (corrections or added_ids)
        or len(added_ids) != len(patch.missing_coverage)
    ):
        raise ProviderUnavailableError(
            "provider_invalid_response",
            message="Return one correction per requested row and one verdict per ID.",
        )
    corrected_fields = (
        {"candidate_location", "candidate_quote", "candidate_reference"}
        if repair_quote or reselect
        else {"candidate_location"}
    )
    invalid = {
        i
        for i, entry in corrections.items()
        if scoped_fields
        and not (
            reselect
            and entry.status != "covered"
            and entry.candidate_reference is None
            and entry.candidate_quote is None
        )
        and (
            candidate_pointer(entry.candidate_location, candidate_type)
            not in scoped_fields
            or (
                repair_quote
                and not reselect
                and candidate_pointer(entry.candidate_location, candidate_type)
                != candidate_pointer(
                    review.coverage[i].candidate_location, candidate_type
                )
            )
            or entry.model_dump(exclude=corrected_fields | {"coverage_index"})
            != review.coverage[i].model_dump(exclude=corrected_fields)
        )
    }
    if invalid and (
        not allow_partial or (invalid == corrections.keys() and not added_ids)
    ):
        raise ProviderUnavailableError(
            "provider_invalid_response",
            message="Use a supplied field and keep the review verdict.",
        )
    coverage = list(review.coverage)
    for i, entry in corrections.items():
        if i in invalid:
            continue
        coverage[i] = CoverageCheck.model_validate(
            entry.model_dump(exclude={"coverage_index"})
        )
    coverage.extend(patch.missing_coverage)
    return review.model_copy(update={"coverage": coverage}, deep=True)


def source_need_inventory(
    sources: tuple[AISource, ...],
    *,
    source_inventory: list[SourceInventoryItem] | None = None,
) -> dict[str, str]:
    """Use verified model inventory for Context and legacy story IDs downstream."""
    if source_inventory is not None:
        return inventory_rows(sources, source_inventory)
    inventory = {}
    for source in sources:
        if not isinstance(source.content, str):
            continue
        table_separator = None
        fence = None
        for line in source.content.splitlines():
            stripped = line.strip()
            if stripped.startswith(("```", "~~~")):
                marker = stripped[:3]
                fence = None if fence == marker else marker if fence is None else fence
                table_separator = None
                continue
            if fence:
                continue
            if source.category.endswith("context_package") and stripped.startswith(
                "- **Supported:**"
            ):
                statement = stripped.removeprefix("- **Supported:**").lstrip()
                match = _NEED_ID.match(statement)
                if match:
                    inventory.setdefault(match.group(), line)
                elif case := CASE_ROW_ID.match(statement):
                    inventory.setdefault(case[1], line)
            cells = [cell.strip().strip("`") for cell in stripped.strip("|").split("|")]
            if len(cells) < 2:
                table_separator = None
                continue
            id_heading, need_heading = (
                " ".join(cell.casefold().split()) for cell in cells[:2]
            )
            if id_heading in {"id", "requirement id", "capability id", "need id"}:
                table_separator = (
                    "|"
                    if any(
                        word in need_heading
                        for word in ("requirement", "capability", "need", "outcome")
                    )
                    else None
                )
            elif table_separator and _NEED_ID.fullmatch(cells[0]):
                inventory.setdefault(cells[0], line)
    return inventory


_CITATION_CANDIDATES = {
    "ContextPackageOutput",
    "DataSourceCatalog",
    "EntityRelationshipDesign",
    "MappingFeasibilityDesign",
}


def _candidate_json(
    output: BaseModel,
    field_index: ReviewFieldIndex | None,
    *,
    scoped: dict | None = None,
    compact_task_plan: bool = False,
) -> str:
    """Share source IDs for transport only. Preserve quote paths and hidden rows."""
    if scoped is None and field_index and field_index.prompt_content:
        return field_index.prompt_content
    if scoped is not None:
        original = json.dumps(scoped, ensure_ascii=False, separators=(",", ":"))
    elif isinstance(output, ContextPackageOutput):
        original = output.statement_json()
    else:
        original = output.model_dump_json()
    if compact_task_plan and type(output).__name__ == "TaskPlan":
        from core.v1.services.planning.schemas import compact_plan_payload

        return json.dumps(
            compact_plan_payload(json.loads(original)),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    if type(output).__name__ not in _CITATION_CANDIDATES:
        return original
    body = json.loads(original)
    aliases: dict[str, str] = {}
    rows = [row for row in body.get("mappings", ()) if row]
    rows.extend(link for link in body.get("relationships", ()) if link)
    for entity in body.get("entities", ()):
        if entity:
            rows.extend(entity["fields"])
    for section in body.get("sections", ()):
        if section:
            rows.extend(section["statements"])
    for source in body.get("sources", ()):
        if source:
            rows.append(source)
            rows.extend(source["fields"])
    for row in rows:
        row["source_references"] = [
            aliases.setdefault(ref, f"S{len(aliases) + 1}")
            for ref in row["source_references"]
        ]
    if not aliases:
        return original
    body["source_ids"] = {key: ref for ref, key in aliases.items()}
    if type(output).__name__ == "MappingFeasibilityDesign" and len(rows) > 64:
        # These lists have a fixed schema. Keep absolute positions (including
        # masked rows) and resolve all quotes against the original objects.
        columns = list(rows[0])
        body["mapping_columns"] = columns
        body["mappings"] = [
            [row[key] for key in columns] if row else None for row in body["mappings"]
        ]
        fields = [
            field
            for entity in body["target_entities"]
            if entity
            for field in entity["fields"]
        ]
        if fields:
            columns = list(fields[0])
            body["target_field_columns"] = columns
            for entity in body["target_entities"]:
                if entity:
                    entity["fields"] = [
                        [field[key] for key in columns] for field in entity["fields"]
                    ]
    compact = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return compact if len(compact) < len(original) else original


_METADATA_PATH = re.compile(
    r"/(?:[^/]+_ids?|title|heading|classification|source_references|html|rows|evidence|kind|status|priority|requirement_type)(?:/|$)"
)


def _field_references(
    candidate: str,
    locations: dict[str, object],
    *,
    field_pattern: re.Pattern[str] | None,
) -> dict[str, str]:
    """Offer short draft-specific handles without sending a second copy of the text."""
    paths: dict[str, int] = {}
    for path, value in locations.items():
        if not path.startswith("/") or not isinstance(value, str) or not value.strip():
            continue
        if field_pattern and not field_pattern.fullmatch(path):
            continue
        # A label, trace ID, source citation or entire HTML file is not proof.
        if (
            len(value) > 4096
            or _NEED_ID.fullmatch(value.strip())
            or _METADATA_PATH.search(path)
        ):
            continue
        paths[path] = len(value)

    # Keep explicit scope boundaries in the index even when their text is short.
    # Prefer substantial fields for the remaining budget.
    encoded = candidate.encode()
    budget = min(24_000, max(1_500, len(encoded) // 5))
    prefix = hashlib.sha256(encoded).hexdigest()[:10]
    # A mostly complete index makes the reviewer switch citation formats for
    # just the shortest grants. Finish the index when the entire remainder fits
    # within a quarter more space. Keep the original budget for large drafts.
    if budget < 24_000:
        complete = 1
        ceiling = min(24_000, budget * 5 // 4)
        for i, path in enumerate(paths, 1):
            complete += len(json.dumps(path).encode()) + len(f"R{prefix}-{i}") + 4
            if complete > ceiling:
                break
        else:
            budget = complete
    budget -= 1  # Braces in place of the trailing comma.
    references = {}
    for path in sorted(
        paths, key=lambda path: ("/exclusions/" not in path, -paths[path])
    ):
        key = f"R{prefix}-{len(references) + 1}"
        size = len(json.dumps(path).encode()) + len(key) + 4
        if size > budget:
            continue
        references[key] = path
        budget -= size
    return references


def requirement_references(output: RequirementsBaselineOutput) -> dict[str, str]:
    """Rebuild the exact field handles of a full prior requirements review."""
    return _field_references(
        _candidate_json(output, None),
        _candidate_locations(output.model_dump()),
        field_pattern=_REQUIREMENT_EVIDENCE_PATH,
    )


def _field_owners(locations: dict[str, object]) -> dict[str, set[str]]:
    """Index explicit item links. Shared fields without links need reviewer judgment."""
    owners: dict[str, set[str]] = {}
    for path, item in locations.items():
        if not isinstance(item, dict) or not re.fullmatch(
            r"/(?:cases|requirements|stories|scenario_coverage|mappings|"
            r"feature_feasibility|steps)/\d+(?:/acceptance_scenarios/\d+)?",
            path,
        ):
            continue
        for name in (
            "case_id",
            "test_id",
            "requirement_id",
            "scenario_id",
            "requirement_ids",
            "scenario_ids",
        ):
            value = item.get(name)
            for key in value if isinstance(value, list) else (value,):
                if isinstance(key, str):
                    owners.setdefault(key, set()).add(path)
    return owners


def _case_step_quote_path(
    check: CoverageCheck, locations: dict[str, object], required_ids: set[str]
) -> str | None:
    """Recover a stale list index only within its uniquely identified test case."""
    claimed = re.fullmatch(
        r"(/cases/\d+)/(steps|preconditions)/\d+", check.candidate_location
    )
    subject = COVERAGE_ID.match(check.evidence)
    if (
        not claimed
        or check.candidate_reference
        or not subject
        or subject[1] not in required_ids
    ):
        return None
    root, field = claimed.groups()
    scenario = subject[1]
    if not re.fullmatch(r"REQ-\d+-SC-\d+", scenario):
        return None
    owners = [
        path
        for path, value in locations.items()
        if re.fullmatch(r"/cases/\d+", path)
        and isinstance(value, dict)
        and scenario in value.get("scenario_ids", ())
    ]
    if owners != [root] or not check.candidate_quote:
        return None
    # Only a verbatim, complete entry can move. Keep ambiguous or partial
    # quotes in the normal row-repair path with their original diagnostic.
    values = locations.get(f"{root}/{field}")
    if not isinstance(values, list) or values.count(check.candidate_quote) != 1:
        return None
    return f"{root}/{field}/{values.index(check.candidate_quote)}"


def _requirement_quote_path(
    check: CoverageCheck, locations: dict[str, object], owners: dict[str, set[str]]
) -> str | None:
    """Recover a bare or prefixed ref only when its quote identifies one field."""
    location, reference = check.candidate_location, check.candidate_reference
    if reference and not reference.startswith("/ref/requirements/"):
        return None
    if (
        location != "ref"
        and not location.startswith("/ref/requirements/")
        and reference != "/ref" + location
    ):
        return None
    quote = " ".join((check.candidate_quote or "").split())
    if not quote:
        return None
    matches = [
        path
        for path, value in locations.items()
        if isinstance(value, str) and quote in " ".join(value.split())
    ]
    if (
        len(matches) != 1
        or not matches[0].startswith("/requirements/")
        or not _REQUIREMENT_EVIDENCE_PATH.fullmatch(matches[0])
    ):
        return None
    path = matches[0]
    if location not in {"ref", path, "/ref" + path}:
        return None
    if reference and reference != "/ref" + path:
        return None
    subject = COVERAGE_ID.match(check.evidence)
    if subject and subject[1].startswith("REQ-"):
        roots = owners.get(subject[1], set())
        if not any(path.startswith(root + "/") for root in roots):
            return None
    if reference:
        check.candidate_reference = path
    return path


def _mapping_owns_citation(
    key: str, location: str, owners: dict[str, set[str]], required: set[str]
) -> bool:
    """Bind a mapping quote to its declared requirement, including shared rows."""
    if key not in owners and key not in required:
        return True
    if location in owners:
        # An exact requirement ID is an alias for its feasibility row.
        return location == key
    path = "/" + location.lstrip("/")
    if path == "/design_rationale":
        return key not in required or path in owners.get(key, ())
    if path.split("/", 2)[1] not in {"feature_feasibility", "mappings"}:
        # Target fields and derivations may legitimately be shared.
        return True
    return any(
        path == root or path.startswith(root + "/") for root in owners.get(key, ())
    )


def _parent_rule_bindings(
    statements: dict[str, str] | None, missing: set[str]
) -> dict[str, dict[str, list[str]]]:
    """Offer only the current draft's labelled rows for missing parent checks."""
    paths: dict[str, list[str]] = {}
    if statements and missing:
        for path, text in statements.items():
            if (label := _NEED_ID.match(text)) and label[0] in missing:
                paths.setdefault(label[0], []).append(path)
    return {key: {"parent_rule_locations": rows} for key, rows in paths.items()}


def _indexed_field_path(ref: str, references: dict[str, str]) -> str | None:
    """Accept an exact pointer in the reference slot only if this draft indexed it."""
    if ref.startswith("/") and ref in references.values():
        return ref
    return references.get(ref)


def _review_owners(
    rows: list[CoverageCheck],
    owners: dict[str, set[str]],
    references: dict[str, str],
    statements: dict[str, str] | None,
    *,
    mapping_locations: dict[str, object] | None = None,
    repair_review_citations: bool = False,
    missing_anchors: set[str] | None = None,
) -> dict[str, set[str]]:
    """Allow extra detail only alongside a citation of the labelled need."""
    if mapping_locations is not None:
        # The short reference index is byte-limited. Quoted fields outside it
        # still need ownership checks against the visible draft.
        owners = owners or _field_owners(mapping_locations)
    elif not statements:
        return owners
    anchored = set()
    details: dict[str, set[str]] = {}
    for row in rows:
        subject = COVERAGE_ID.match(row.evidence)
        if row.status != "covered" or not subject or subject[1] not in owners:
            continue
        key = subject[1]
        if mapping_locations is not None:
            path = row.candidate_location
            if row.candidate_reference:
                path = references.get(row.candidate_reference) or _candidate_pointer(
                    row.candidate_reference
                )
            elif repair_review_citations and row.candidate_quote:
                if path == "ref":
                    matches = [
                        field
                        for field in references.values()
                        if mapping_locations.get(field) == row.candidate_quote
                        and any(field.startswith(root + "/") for root in owners[key])
                    ]
                    if len(matches) == 1:
                        path = matches[0]
                elif path not in mapping_locations:
                    path = (
                        _design_quote_pointer(
                            path, row.candidate_quote, mapping_locations
                        )
                        or path
                    )
                row.candidate_location = path
            # Shared rationale can supplement an owned feasibility or mapping
            # field. Every supporting quote still has to pass check_field.
            if (
                any(path.startswith(root + "/") for root in owners[key])
                and isinstance(mapping_locations.get(path), str)
                and not re.search(r"/(?:[^/]+_ids?|source_references|status)\b", path)
            ):
                details[key] = {"/design_rationale"}
            continue
        assert statements is not None
        ref = row.candidate_reference
        path = _indexed_field_path(ref, references) if ref else row.candidate_location
        if not path:
            continue
        statement = statements.get(path)
        if not statement:
            continue
        if label := _NEED_ID.match(statement):
            if label[0] == key:
                anchored.add(key)
        elif not set(_NEED_ID.findall(statement)) - {key}:
            details.setdefault(key, set()).add(path)
    if mapping_locations is not None:
        return owners | {key: owners[key] | extra for key, extra in details.items()}
    if missing_anchors is not None:
        # A patch limited to the rejected detail cannot supply its missing
        # parent citation. Ask for one additional verdict per absent anchor.
        for key in details.keys() - anchored:
            if any(
                path.split("/statements/")[0] not in owners[key]
                for path in details[key]
            ):
                missing_anchors.add(key)
    # All cited rows still undergo full reference, location and quote validation.
    return owners | {
        key: owners[key] | details[key] for key in anchored & details.keys()
    }


def _flow_quote_reference(
    check: CoverageCheck,
    references: dict[str, str],
    locations: dict[str, object],
    index: ReviewFieldIndex,
    required_ids: set[str],
) -> str | None:
    """Recover a missing field coordinate only from one complete, eligible quote."""
    subject = COVERAGE_ID.match(check.evidence)
    quote = check.candidate_quote
    if not quote or check.candidate_location != "ref" or not subject:
        return None
    case = _qualified_flow_case(check.evidence)
    owner = case if case is not None else subject[1]
    if owner not in required_ids or not (allowed := index.eligible.get(owner)):
        return None
    # A supplied digest must still match the active step. A real but different
    # field is a conflicting citation and must go back to the reviewer.
    ref = check.candidate_reference
    if ref and _indexed_field_path(ref, references):
        return None
    matches = [
        key
        for key, path in references.items()
        if path in allowed
        and path.startswith("/steps/")
        and locations.get(path) == quote
    ]
    if len(matches) != 1:
        return None
    key = matches[0]
    if not ref or ref == key.partition("@")[0]:
        return key
    # A lost list index may be restored only within the named array on the
    # same current step. Never substitute another branch or another step.
    field, _, digest = key.partition("@")
    if (
        re.fullmatch(r"STEP-\d{3}/(?:rules|failure_handling)/\d+", field)
        and ref == f"{field.rpartition('/')[0]}@{digest}"
    ):
        return key
    return None


def _resolve_field_reference(
    check: CoverageCheck,
    references: dict[str, str],
    locations: dict[str, object],
    owners: dict[str, set[str]],
    *,
    requirements: bool = False,
) -> bool:
    """Resolve a citation when only its success or failure is needed."""
    return (
        _resolve_or_explain_reference(
            check, references, locations, owners, requirements=requirements
        )
        is None
    )


def _resolve_or_explain_reference(
    check: CoverageCheck,
    references: dict[str, str],
    locations: dict[str, object],
    owners: dict[str, set[str]],
    *,
    requirements: bool = False,
) -> str | None:
    """Bind verified evidence or return a reason without copying model text."""
    ref = check.candidate_reference
    if (
        ref
        and ref not in references
        and re.fullmatch(r"STEP-\d{3}/transitions/\d+@[0-9a-f]{10}", ref)
    ):
        # The only citable field of a transition is its condition. Keep
        # the step, branch number and content digest exactly as supplied.
        ref = ref.replace("@", "/condition@")
    if not ref:
        return "unknown_reference"
    path = _indexed_field_path(ref, references)
    if (
        path is None
        and "/feature_feasibility" in locations
        and "/mappings" in locations
    ):
        # Some mapping reviews echo the offered JSON pointer instead of its
        # short handle. Only the current draft's indexed fields qualify.
        pointer = _candidate_pointer(ref)
        if pointer in references.values() and pointer.startswith(
            ("/mappings/", "/feature_feasibility/")
        ):
            path = pointer
    if path is None and requirements:
        # The provider can put a qualified field pointer in either citation
        # slot. Normalize its spelling, never a stale digest or an owner ID.
        normalized = _item_field_pointer(
            candidate_pointer(ref, "RequirementsBaselineOutput"), locations
        )
        if _REQUIREMENT_EVIDENCE_PATH.fullmatch(normalized):
            path = ref = normalized
    if path is None:
        return "owner_only" if ref in owners else "unknown_reference"
    value = locations.get(path)
    if check.candidate_location not in {"ref", ref, check.candidate_reference, path}:
        return "conflicting_location"
    if (
        not isinstance(value, str)
        or not value.strip()
        or (
            requirements
            and (
                _NEED_ID.fullmatch(value.strip())
                or re.fullmatch(r"REQ-\d+-SC-\d+", value.strip())
            )
        )
    ):
        return "ineligible_field"
    if check.candidate_quote is not None and check.candidate_quote not in value:
        return "conflicting_quote"
    if not _owns_field(check, path, value, owners):
        return "owner_mismatch"
    check.candidate_reference = ref
    check.candidate_location, check.candidate_quote = path, value
    return None


def _owns_field(
    check: CoverageCheck, path: str, value: str, owners: dict[str, set[str]]
) -> bool:
    """Apply identical owner checks to indexed references and direct quotations."""
    subject = COVERAGE_ID.match(check.evidence)
    if not subject:
        return True
    key = subject[1]
    roots = owners.get(key)
    if (
        roots
        and path.startswith("/sections/")
        and _NEED_ID.match(value.lstrip())
        and key not in _NEED_ID.findall(value)
    ):
        return False
    if not roots and path.startswith(("/steps/", "/mappings/")):
        roots = owners.get(key.partition("-SC-")[0])
    return not roots or any(
        path == root or path.startswith(root + "/") for root in roots
    )


def _proof_path(
    output: BaseModel,
    check: CoverageCheck,
    path: str,
    locations: dict[str, object],
    owners: dict[str, set[str]],
) -> str | None:
    """Follow stable aliases to actual proof without borrowing a sibling row."""
    value = locations.get(path)
    if isinstance(output, ContextPackageOutput):
        return (
            path
            if isinstance(value, str) and _owns_field(check, path, value, owners)
            else None
        )
    story = isinstance(output, RequirementsBaselineOutput)
    cases = isinstance(output, TestCaseBaselineOutput)
    if not (story or cases or type(output).__name__ == "PrototypePlan"):
        return path
    if (
        cases
        and (subject := COVERAGE_ID.match(check.evidence))
        and re.fullmatch(r"(?:TC-\d+|REQ-\d+(?:-SC-\d+)?)", subject[1])
        and subject[1] not in owners
    ):
        return None
    quote = " ".join((check.candidate_quote or "").split())
    if _NEED_ID.fullmatch(quote) or re.fullmatch(r"REQ-\d+-SC-\d+", quote):
        return None
    if not path.startswith("/"):
        path = next(
            (k for k, v in locations.items() if k.startswith("/") and v is value), ""
        )
    if not path or path in {
        "/cases",
        "/requirements",
        "/coverage",
        "/criterion_coverage",
        "/screens",
    }:
        return None

    def eligible(field: str, text: object) -> bool:
        """Accept only visible proof fields bound to the cited item."""
        if not isinstance(text, str) or _METADATA_PATH.search(field):
            return False
        if story and not _story_evidence_field(field, text):
            return False
        return not cases or _owns_field(check, field, text, owners)

    if isinstance(value, str):
        return path if eligible(path, value) else None
    return next(
        (
            path if story else field
            for field, text in locations.items()
            if field.startswith(path + "/")
            and eligible(field, text)
            and quote in " ".join(text.split())
        ),
        None,
    )


def _html_citation_context(html: str, rows: list[CoverageCheck]) -> str:
    """Limit a quote correction to original text around unique anchors."""
    anchor_size, padding = 24, 1024
    windows = []
    for row in rows:
        quote = (row.candidate_quote or "").strip()
        positions = [
            html.index(anchor)
            for anchor in (quote[:anchor_size], quote[-anchor_size:])
            if len(anchor) == anchor_size and html.count(anchor) == 1
        ]
        if not positions:
            # Without a unique anchor the reviewer needs the complete field.
            return html
        start = max(0, min(positions) - padding)
        windows.append((start, max(positions) + anchor_size + padding))
    # Adjacent findings often cite the same handler. Preserve one exact span.
    merged: list[tuple[int, int]] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    text = "\n…\n".join(html[start:end] for start, end in merged)
    return text if len(text) < len(html) else html


@lru_cache(maxsize=128)
def _candidate_contract(schema: type[BaseModel]) -> str:
    """Serialize only immutable schema metadata once, never a draft or review."""
    contract = _schema_contract(schema)
    if schema.__name__ in {
        "RequirementsBaselineOutput",
        "DataSourceCatalog",
        "MappingFeasibilityDesign",
        "EntityRelationshipDesign",
        "ArchitectureDesign",
    }:
        # The field name already conveys its generated display title. Preserve
        # custom labels, descriptions, all constraints and the host's schema.
        contract = deepcopy(contract)
        for definition in (contract, *contract.get("$defs", {}).values()):
            for name, metadata in definition.get("properties", {}).items():
                if metadata.get("title") == name.replace("_", " ").title():
                    del metadata["title"]
    return json.dumps(
        {"candidate_type": schema.__name__, "schema": contract},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def candidate_contract_id(schema: type[BaseModel]) -> UUID:
    """Identify the schema supplied by the host, distinct from project evidence."""
    return uuid5(NAMESPACE_URL, schema.__name__)


def _preflight_coverage(
    review: ArtifactQualityReview,
    bound: set[str],
) -> ArtifactQualityReview:
    """Re-request ambiguous positive verdicts while retaining independent rows."""
    groups: dict[str, list[int]] = {}
    for i, row in enumerate(review.coverage):
        if (match := COVERAGE_ID.match(row.evidence)) and match[1] in bound:
            groups.setdefault(match[1], []).append(i)
    # Never erase a negative verdict, a finding or a decision. If no valid
    # row would remain, the ordinary full review recovery still applies.
    retry = {
        i
        for indices in groups.values()
        if len(indices) > 1
        and all(review.coverage[j].status == "covered" for j in indices)
        for i in indices
    }
    if not retry or len(retry) == len(review.coverage):
        return review
    return review.model_copy(
        update={
            "coverage": [row for i, row in enumerate(review.coverage) if i not in retry]
        }
    )


@dataclass
class _CoverageValidation:
    """Keep rejection details and patch indices together for one review attempt."""

    by_subject: dict[str, list[int]] = field(default_factory=dict)
    bound_checks: set[int] = field(default_factory=set)
    invalid: list[str] = field(default_factory=list)
    invalid_indices: set[int] = field(default_factory=set)
    issues: list[dict[str, object]] = field(default_factory=list)
    citation_repairs: dict[str, dict[str, object]] = field(default_factory=dict)
    duplicate_bound_subject: bool = False

    def bind_rows(
        self,
        review: ArtifactQualityReview,
        candidate_type: str,
        field_refs: dict[str, str],
        *,
        subjects: dict[str, tuple[str, str]],
        citations: dict[str, tuple[str, str]],
        references: dict[str, dict[str, tuple[str, str]]],
        case_names: dict[str, str],
    ) -> None:
        """Resolve each subject and executable proof against the current candidate."""
        # An external case may be discussed alongside its parent in the graph
        # review. Its classification cannot prove the parent's runtime behavior.
        excluded_cases = (
            {
                ref.partition("/")[0]
                for ref, path in field_refs.items()
                if path.startswith("/non_flow_scenarios/")
            }
            if candidate_type == "DataFlowDesign"
            else set()
        )
        for index, check in enumerate(review.coverage):
            if (
                excluded_cases
                and (case := _qualified_flow_case(check.evidence)) in excluded_cases
            ):
                check.evidence = check.evidence[check.evidence.index(case) :]
            if candidate_type == "DataFlowDesign" and check.candidate_reference:
                # Rejoin the exact two pieces from the compact flow index before
                # the usual quote, owner and selected-branch checks.
                # Discard a single redundant marker only if the two pieces
                # reconstruct a complete key in this review's visible index.
                header = check.candidate_location.removeprefix("ref:").strip()
                field_text = check.candidate_reference.removeprefix("ref:").strip()
                if (
                    "@" not in header
                    and "@" in field_text
                    and "/" not in field_text.partition("@")[0]
                ):
                    header, field_text = field_text, header
                key, sep, digest = header.partition("@")
                if sep and "/" not in key:
                    # Some reviewers return the complete key in addition to
                    # the grouped header. Both halves must name the same step.
                    field = (
                        field_text.lstrip("/")
                        .removeprefix(key + "/")
                        .removesuffix("@" + digest)
                    )
                    full = f"{key}/{field}@{digest}"
                    if full not in field_refs and re.fullmatch(
                        r"transitions/\d+", field
                    ):
                        full = f"{key}/{field}/condition@{digest}"
                    if full in field_refs:
                        check.candidate_location = "ref"
                        check.candidate_reference = full
            normalize_reference(check, field_refs)
            check.candidate_location = candidate_pointer(
                check.candidate_location, candidate_type
            )
            if match := COVERAGE_ID.match(check.evidence):
                self.by_subject.setdefault(match[1], []).append(index)
        for key, (location, claim) in subjects.items():
            if (index := self.bind(key)) is not None:
                entry = review.coverage[index]
                entry.candidate_location = location
                entry.candidate_quote = claim if entry.status == "covered" else None
        for key, (path, source) in citations.items():
            if (index := self.bind(key)) is not None:
                self.check_case(
                    review.coverage[index],
                    index,
                    key,
                    path,
                    source,
                    references.get(key, {}),
                    case_names.get(key),
                )

    def blocking_review(
        self,
        review: ArtifactQualityReview,
        *,
        html_review: bool,
        missing_ids: list[str],
    ) -> ArtifactQualityReview | None:
        """Surface verified blockers first. Never checkpoint a partial pass."""
        if not self.invalid_indices:
            return None
        if not html_review and (
            self.duplicate_bound_subject
            or missing_ids
            or any(review.coverage[i].status != "covered" for i in self.invalid_indices)
        ):
            return None
        conflicts = [
            row
            for i, row in enumerate(review.coverage)
            if row.status != "covered" and i not in self.invalid_indices
        ]
        if conflicts and any(_blocks_review(f) for f in review.findings):
            return review.model_copy(update={"coverage": conflicts}, deep=True)
        return None

    def missing_statements(
        self, review: ArtifactQualityReview, field_refs: dict[str, str]
    ) -> bool:
        """Check canonical paths after binding cached or newly corrected citations."""
        if self.invalid or any(
            row.status not in {"covered", "missing"} for row in review.coverage
        ):
            return False
        paths = [
            row.candidate_location for row in review.coverage if row.status == "covered"
        ]
        if len(paths) == len(field_refs) and set(paths) == set(field_refs.values()):
            return False
        self.invalid.append(
            "Verify every indexed statement exactly once, including when "
            "reporting missing source facts."
        )
        self.issues.append({"code": "incomplete_statement_coverage"})
        return True

    def check_catalog(
        self,
        review: ArtifactQualityReview,
        required_ids: set[str],
        locations: dict[str, object],
    ) -> None:
        """Require a repair target for gaps and keep non-data proof with its owner."""
        non_data = {
            row["requirement_id"]: f"/non_data_requirements/{i}/reason"
            for i, row in enumerate(locations["/non_data_requirements"])
            if row
        }
        for index, check in enumerate(review.coverage):
            if index in self.invalid_indices:
                continue
            path = check.candidate_location
            if (
                check.status == "missing"
                and path.strip("/").casefold() in {"", "$", "global", "catalog"}
                and not _has_finding(
                    review.findings, path, check.explanation, check.evidence
                )
            ):
                # Ask the independent reviewer to locate or substantiate this
                # exact verdict. The writer cannot repair an unlocated absence.
                code = "unlocated_catalog_gap"
            elif (
                check.status == "covered"
                and (subject := COVERAGE_ID.match(check.evidence))
                and subject[1] in required_ids
                and (
                    path in non_data
                    or path.lstrip("/").split("/", 1)[0] == "non_data_requirements"
                )
            ):
                reason = non_data.get(subject[1])
                if (
                    reason
                    and path in {subject[1], reason, reason.removesuffix("/reason")}
                    and _quote_location(
                        reason, check.candidate_quote or "", locations, None
                    )
                ):
                    continue
                code = "non_data_requirement_mismatch"
            else:
                continue
            self.invalid.append(check.evidence)
            self.invalid_indices.add(index)
            self.issues.append({"code": code, "coverage_index": index})

    def bind(self, key: str) -> int | None:
        """A supplied subject or executable case needs exactly one coverage row."""
        entries = self.by_subject.get(key, [])
        if len(entries) != 1:
            self.duplicate_bound_subject |= len(entries) > 1
            self.invalid.append(key)
            self.issues.append(
                {
                    "code": "coverage_entry_count",
                    "subject_id": key[:160],
                    "count": len(entries),
                }
            )
            return None
        self.bound_checks.add(entries[0])
        return entries[0]

    def check_case(
        self,
        entry: CoverageCheck,
        index: int,
        key: str,
        path: str,
        source: str,
        references: dict[str, tuple[str, str]],
        case_name: str | None,
    ) -> None:
        """Accept only executable evidence belonging to this case and file."""
        if entry.status != "covered":
            return
        normalize_reference(entry, references)
        if entry.candidate_reference is not None:
            reference = references.get(entry.candidate_reference)
            if (
                reference
                and reference[0] == path
                and (
                    entry.candidate_location in {path, "ref"}
                    or (case_name and entry.candidate_location == f"{path}:{case_name}")
                )
                and (
                    entry.candidate_quote is None
                    or _matches_scoped_quote(path, entry.candidate_quote, reference[1])
                )
                and _matches_scoped_quote(path, reference[1], source)
            ):
                entry.candidate_location, entry.candidate_quote = reference
                return
            self.invalid.append(
                f"{key}: select a source reference supplied for this exact case"
            )
            self.issues.append({"code": "scoped_reference_mismatch", "subject_id": key})
        else:
            quote = entry.candidate_quote or ""
            quote_matches = _matches_scoped_quote(path, quote, source)
            if (
                quote_matches
                and case_name
                and entry.candidate_location == f"{path}:{case_name}"
            ):
                entry.candidate_location = path
            if quote_matches and entry.candidate_location == path:
                return
            self.invalid.append(
                f"{key}: cite executable evidence from its own case in {path}"
            )
            self.issues.append(
                {
                    "code": "scoped_citation_mismatch",
                    "subject_id": key,
                    "coverage_index": index,
                    "candidate_location": entry.candidate_location[:160],
                    "expected_location": path[:160],
                    "quote_present": bool(quote.strip()),
                    "quote_matches_case": quote_matches,
                }
            )
        self.invalid_indices.add(index)
        self.citation_repairs[key] = {
            "path": path,
            "case_body": source,
            "references": references,
        }

    def check_field(
        self,
        check: CoverageCheck,
        index: int,
        *,
        output: BaseModel,
        required_ids: set[str],
        field_refs: dict[str, str],
        locations: dict[str, object],
        owners: dict[str, set[str]],
        context_statements: dict[str, str] | None,
        repair_review_citations: bool,
        field_index: ReviewFieldIndex | None,
        evidence_scope: ReviewEvidenceScope | None,
        source_ids: Set[str] | None = None,
        local_story: bool = False,
    ) -> None:
        """Resolve fields for rows without a host-bound subject or native case."""
        if index in self.bound_checks:
            return
        if check.status != "covered":
            # A conflict still blocks approval. Resolve verified references
            # so the repair can use the owning row instead of a bare "ref".
            if (
                check.candidate_location == "ref"
                and (subject := COVERAGE_ID.match(check.evidence))
                and subject[1] in required_ids
                and owners.get(subject[1])
            ):
                _resolve_field_reference(check, field_refs, locations, owners)
            return
        requirements = isinstance(output, RequirementsBaselineOutput)
        if requirements and (path := _requirement_quote_path(check, locations, owners)):
            # Recovered fields still need the normal owner and scope checks.
            check.candidate_location = path
        if (
            repair_review_citations
            and type(output).__name__ == "DataFlowDesign"
            and field_index
            and (
                ref := _flow_quote_reference(
                    check, field_refs, locations, field_index, required_ids
                )
            )
        ):
            check.candidate_reference = ref
        if check.candidate_reference is not None and (
            reason := _resolve_or_explain_reference(
                check, field_refs, locations, owners, requirements=requirements
            )
        ):
            self.invalid_indices.add(index)
            self.invalid.append(
                f"{check.evidence}: select a current reference for this item "
                "or use an exact quote with a null reference"
            )
            self.issues.append(
                {
                    "code": "candidate_reference_mismatch",
                    "coverage_index": index,
                    "reason": reason,
                }
            )
            return
        location = _quote_location(
            check.candidate_location,
            check.candidate_quote or "",
            locations,
            context_statements,
        )
        if location is None and isinstance(output, TestCaseBaselineOutput):
            location = _case_step_quote_path(check, locations, required_ids)
        if location is None and repair_review_citations:
            location = _design_quote_pointer(
                check.candidate_location, check.candidate_quote or "", locations
            )
        if location is not None:
            location = _proof_path(output, check, location, locations, owners)
        if (
            type(output).__name__ == "ArchitectureDesign"
            and (subject := COVERAGE_ID.match(check.evidence))
            and subject[1].startswith("ARCH-QUESTION-")
            and subject[1] in required_ids
            and not re.fullmatch(
                r"/(?:decisions|unresolved_inputs)/\d+", location or ""
            )
        ):
            self.invalid_indices.add(index)
            self.invalid.append(
                f"{subject[1]}: quote the corresponding decision or open question"
            )
            self.issues.append(
                {"code": "candidate_scope_mismatch", "coverage_index": index}
            )
            return
        mapping = type(output).__name__ == "MappingFeasibilityDesign"
        prototype = type(output).__name__ == "PrototypePlan"
        if (
            location is not None
            and (requirements or mapping or prototype)
            and (subject := COVERAGE_ID.match(check.evidence))
        ):
            roots = owners.get(subject[1])
            if prototype:
                declared = _plan_owners(location, locations)
                mismatch = (
                    declared is not None
                    and subject[1].startswith("REQ-")
                    and subject[1].partition("-SC-")[0] not in declared
                )
            elif mapping:
                mismatch = not _mapping_owns_citation(
                    subject[1], location, owners, required_ids
                )
            elif (
                local_story
                and subject[1] in required_ids
                and (rule := re.fullmatch(r"RULE_(\d+)", subject[1]))
            ):
                mismatch = (
                    location
                    != f"/requirements/0/implementation_details/{rule[1]}/detail"
                )
            elif (
                local_story
                and subject[1] in required_ids
                and re.fullmatch(r"TEST_\d+", subject[1])
            ):
                mismatch = not re.fullmatch(
                    r"/requirements/0/acceptance_scenarios/\d+/then", location
                )
            elif (
                local_story
                and subject[1] in required_ids
                and re.fullmatch(r"REQ-\d{3,}-SC-\d{2,}", subject[1])
            ):
                mismatch = (
                    not roots
                    or location.removesuffix("/then") not in roots
                    or not location.endswith("/then")
                )
            elif (
                not roots
                and subject[1] not in (source_ids or ())
                and re.fullmatch(r"REQ-\d{3,}(?:-SC-\d{2,})?", subject[1])
            ):
                # A requirement named by the source may have a different
                # delivery ID. A claimed candidate owner must actually exist.
                mismatch = True
            else:
                mismatch = roots and not any(
                    location.startswith(root + "/") for root in roots
                )
            if mismatch:
                self.invalid_indices.add(index)
                self.invalid.append(
                    f"{check.evidence}: cite a field from the named "
                    "requirement or scenario"
                )
                self.issues.append(
                    {
                        "code": "candidate_reference_mismatch",
                        "coverage_index": index,
                        "reason": "owner_mismatch",
                    }
                )
                return
        if location is not None and evidence_scope:
            subject = COVERAGE_ID.match(check.evidence)
            if (
                subject
                and subject[1] in required_ids
                and not evidence_scope.permits(subject[1], location)
            ):
                self.invalid_indices.add(index)
                self.invalid.append(f"{subject[1]}: cite evidence loaded by this case")
                self.issues.append(
                    {"code": "candidate_scope_mismatch", "coverage_index": index}
                )
                return
        if location is not None and field_index:
            allowed = field_index.paths(check)
            # A reason proves only the named external classification. An unknown
            # subject has no eligible route and cannot claim another case's reason.
            if (allowed is not None and location not in allowed) or (
                type(output).__name__ == "DataFlowDesign"
                and location.startswith("/non_flow_scenarios/")
                and not allowed
            ):
                self.invalid_indices.add(index)
                self.invalid.append(
                    f"{check.evidence}: cite a field on the selected route"
                )
                self.issues.append(
                    {"code": "candidate_route_mismatch", "coverage_index": index}
                )
                return
        if location is not None:
            check.candidate_location = location
            return
        quote = " ".join((check.candidate_quote or "").split())
        matches = (
            [
                path
                for path, value in locations.items()
                if isinstance(value, str) and quote in " ".join(value.split())
            ]
            if quote
            else []
        )
        self.invalid_indices.add(index)
        self.invalid.append(
            f"{check.evidence}: cite an exact quote from its candidate location"
        )
        self.issues.append(
            {
                "code": "candidate_quote_mismatch",
                "coverage_index": index,
                "candidate_location": check.candidate_location[:160],
                "location_exists": check.candidate_location in locations,
                "quote_length": len(quote),
                "matching_locations": [path[:160] for path in matches[:5]],
            }
        )


@dataclass(frozen=True)
class _CitationScope:
    """Keep citation repairs bound to the fields visible in this review."""

    candidate_type: str
    locations: dict[str, object]
    field_refs: dict[str, str]
    owners: dict[str, set[str]]
    patch_index: ReviewFieldIndex | None
    repair_quote: bool
    context_statements: dict[str, str] | None
    coverage_citations: dict[str, tuple[str, str]] | None

    def _matches(self, row: CoverageCheck) -> dict[str, str]:
        """Look for a unique or small set of matches inside the claimed item."""
        parts = row.candidate_location.strip("/").split("/")
        prefix = "/" + "/".join(parts[:2])
        quote = " ".join((row.candidate_quote or "").split())
        if not quote or len(parts) < 3 or prefix not in self.locations:
            return {}
        matches = {}
        for path, value in self.locations.items():
            if not path.startswith(prefix + "/") or not isinstance(value, str):
                continue
            if quote in " ".join(value.split()):
                matches[path] = value
                if len(matches) > 5:
                    return {}
        return matches

    def _fields_for_row(self, row: CoverageCheck) -> dict[str, str]:
        """Resolve a single route or field, declining ambiguous reference repairs."""
        if self.patch_index:
            allowed = self.patch_index.paths(row) or set()
            return {path: self.locations[path] for path in sorted(allowed)}
        if row.candidate_reference is not None:
            return {}
        subject = COVERAGE_ID.match(row.evidence)
        if subject and subject[1] in (self.coverage_citations or {}):
            return {}
        if not self.repair_quote:
            return self._matches(row)
        path = candidate_pointer(row.candidate_location, self.candidate_type)
        if self.context_statements is not None and path not in self.context_statements:
            return {}
        value = self.locations.get(path)
        if not path.startswith("/") or not isinstance(value, str):
            return {}
        return {path: value}

    def fields(
        self, review: ArtifactQualityReview | None, indices: set[int], missing: set[str]
    ) -> dict[str, str]:
        """Limit evidence only when every failed row has a supported repair."""
        if missing or not indices or review is None:
            return {}
        fields: dict[str, str] = {}
        for index in indices:
            selected = self._fields_for_row(review.coverage[index])
            if not selected:
                return {}
            fields.update(selected)
        if self.candidate_type == "PrototypeApplication" and fields.keys() == {"/html"}:
            rows = [review.coverage[i] for i in sorted(indices)]
            return {"/html": _html_citation_context(fields["/html"], rows)}
        if not self.patch_index and sum(map(len, fields.values())) > 12_000:
            return {}
        return fields

    def read_patch(
        self, raw: object, fields: dict[str, str], indices: set[int]
    ) -> ReviewCoveragePatch:
        """Validate a returned citation patch and resolve its candidate references."""
        patch = ReviewCoveragePatch.model_validate(raw)
        if fields and (self.repair_quote or self.patch_index):
            # Resolve before the merge verifies the original pointer and verdict.
            patch = patch.model_copy(deep=True)
            rejected = set()
            for row in patch.corrections:
                if self.patch_index and row.status != "covered":
                    continue
                offered = (
                    self.patch_index.references if self.patch_index else self.field_refs
                )
                normalize_reference(row, offered)
                if self.candidate_type == "RequirementsBaselineOutput" and (
                    path := _requirement_quote_path(row, self.locations, self.owners)
                ):
                    row.candidate_location = path
                if (
                    self.candidate_type == "RequirementsBaselineOutput"
                    and row.candidate_reference
                ):
                    row.candidate_reference = _story_pointer(row.candidate_reference)
                if row.candidate_reference is not None and not _resolve_field_reference(
                    row,
                    offered,
                    self.locations,
                    self.owners,
                    requirements=self.candidate_type == "RequirementsBaselineOutput",
                ):
                    rejected.add(row.coverage_index)
                    continue
                if self.patch_index and row.candidate_location not in (
                    self.patch_index.paths(row) or set()
                ):
                    rejected.add(row.coverage_index)
            if rejected:
                if not rejected < indices:
                    raise ProviderUnavailableError(
                        "provider_invalid_response",
                        message="Use the supplied reference for the original field.",
                    )
                # Remove every occurrence of a disputed target. Keep its original
                # verdict pending, even if another occurrence would be valid.
                patch.corrections = [
                    row
                    for row in patch.corrections
                    if row.coverage_index not in rejected
                ]
        return patch


def _story_evidence_field(path: str, value: object) -> bool:
    """Offer visible, nonempty proof fields and exclude bare identifiers."""
    return bool(
        _REQUIREMENT_EVIDENCE_PATH.fullmatch(path)
        and isinstance(value, str)
        and value.strip()
        and not _NEED_ID.fullmatch(value.strip())
        and not re.fullmatch(r"REQ-\d+-SC-\d+", value.strip())
    )


def _requirement_patch_index(
    locations: dict[str, object], owners: dict[str, set[str]]
) -> ReviewFieldIndex:
    """Offer only visible proof from a named story or acceptance scenario.

    The initial index has a byte limit. A retry can use exact pointers for
    every eligible field in the item, including those without a short key.
    """
    by_root = {
        next(iter(paths)): key for key, paths in owners.items() if len(paths) == 1
    }
    eligible: dict[str, set[str]] = {}
    references: dict[str, str] = {}
    for path, text in locations.items():
        if not _story_evidence_field(path, text):
            continue
        root = path.rsplit("/", 1)[0]
        while root:
            if key := by_root.get(root):
                eligible.setdefault(key, set()).add(path)
                references[path] = path
            root = root.rsplit("/", 1)[0]
    return ReviewFieldIndex(references, eligible)


def _partition_patch_index(
    locations: dict[str, object],
    owners: dict[str, set[str]],
    failed: list[CoverageCheck],
) -> ReviewFieldIndex | None:
    """Recheck unbound claims against visible fields without guessing a list item."""
    available = {
        path for path, value in locations.items() if _story_evidence_field(path, value)
    }
    eligible = {}
    for row in failed:
        subject = COVERAGE_ID.match(row.evidence)
        if not subject or subject[1] in eligible:
            return None
        key = subject[1]
        roots = owners.get(key)
        choices = (
            {
                path
                for path in available
                if any(path.startswith(root + "/") for root in roots)
            }
            if roots
            else available
        )
        # A collection citation identifies the intended list but does not
        # identify its supporting entry. Ask the reviewer to select one.
        ref = row.candidate_reference or row.candidate_location
        owner, dot, field = ref.partition(".")
        if (
            dot
            and field in {"exclusions", "dependencies"}
            and len(owners.get(owner, ())) == 1
        ):
            ref = f"{next(iter(owners[owner]))}/{field}"
        if isinstance(locations.get(ref), list):
            entries = {path for path in choices if path.startswith(ref + "/")}
            if entries:
                choices = entries
        if not choices:
            return None
        eligible[key] = choices
    paths = set().union(*eligible.values())
    return ReviewFieldIndex({path: path for path in sorted(paths)}, eligible)


def _context_patch_index(
    statements: dict[str, str],
    field_refs: dict[str, str],
    locations: dict[str, object],
    failed: list[CoverageCheck],
) -> ReviewFieldIndex | None:
    """Offer a labelled rule only for an unambiguous wrong-rule citation."""
    keys = set()
    for row in failed:
        subject = COVERAGE_ID.match(row.evidence)
        ref = row.candidate_reference
        if (
            row.status != "covered"
            or not ref
            or row.candidate_quote is not None
            or not subject
            or set(_NEED_ID.findall(row.evidence)) != {subject[1]}
        ):
            return None
        # A supporting detail is not interchangeable with its parent rule.
        path = _indexed_field_path(ref, field_refs)
        cited = _NEED_ID.match(statements.get(path or "", ""))
        if not cited or cited[0] == subject[1]:
            return None
        keys.add(subject[1])

    bindings = _parent_rule_bindings(statements, keys)
    indexed = set(field_refs.values())
    eligible = {}
    for key in keys:
        paths = bindings.get(key, {}).get("parent_rule_locations", [])
        if len(paths) != 1 or paths[0] not in indexed:
            return None
        path = paths[0]
        if locations.get(path.removesuffix("text") + "classification") != "supported":
            return None
        eligible[key] = {path}
    return ReviewFieldIndex(field_refs, eligible) if eligible else None


def _story_test_index(
    locations: dict[str, object],
    required_ids: set[str],
    failed: list[CoverageCheck],
) -> ReviewFieldIndex | None:
    """Offer scenario outcomes for failed executable proofs, never the rule itself."""
    tests = set()
    for row in failed:
        subject = COVERAGE_ID.match(row.evidence)
        if (
            not subject
            or subject[1] not in required_ids
            or not re.fullmatch(r"TEST_\d+", subject[1])
        ):
            return None
        tests.add(subject[1])
    outcomes = {
        path
        for path, value in locations.items()
        if re.fullmatch(r"/requirements/0/acceptance_scenarios/\d+/then", path)
        and isinstance(value, str)
        and value.strip()
    }
    if not tests or not outcomes:
        return None
    return ReviewFieldIndex(
        {path: path for path in sorted(outcomes)}, {key: outcomes for key in tests}
    )


def _plan_owners(path: str, locations: dict[str, object]) -> set[str] | None:
    """Shared journeys remain available. Screens and coverage declare owners."""
    row = re.match(r"^(/(screens|(?:criterion_)?coverage)/\d+)/", path)
    if not row:
        return None
    if row[2] == "screens":
        return set(locations.get(row[1] + "/requirement_ids", ()))
    return {locations[row[1] + "/requirement_id"]}


def _case_patch_index(
    output: BaseModel,
    field_index: ReviewFieldIndex | None,
    field_refs: dict[str, str],
    required_ids: set[str],
    locations: dict[str, object],
    owners: dict[str, set[str]],
    failed: list[CoverageCheck],
    context_statements: dict[str, str] | None,
    inventory_fields: ReviewFieldIndex | None = None,
    *,
    local_story: bool = False,
) -> ReviewFieldIndex | None:
    """Bind corrections to their original, visible evidence routes."""
    if type(output).__name__ == "PrototypePlan" and field_refs and not field_index:
        plan_fields: dict[str, set[str]] = {}
        for path in field_refs.values():
            for owner in _plan_owners(path, locations) or ():
                plan_fields.setdefault(owner, set()).add(path)
        return ReviewFieldIndex(field_refs, plan_fields)
    if context_statements is not None and field_index is None:
        if inventory_fields and any(inventory_fields.paths(row) for row in failed):
            # Reuse the exact owners that rejected the citation, including aliases.
            # An incomplete index makes fields() reopen the full evidence.
            indexed = set(field_refs.values())
            return ReviewFieldIndex(
                field_refs,
                {
                    key: paths
                    for key, paths in inventory_fields.eligible.items()
                    if paths <= indexed
                },
            )
        return _context_patch_index(context_statements, field_refs, locations, failed)
    if isinstance(output, RequirementsBaselineOutput) and not field_index:
        if local_story and (
            tests := _story_test_index(locations, required_ids, failed)
        ):
            return tests
        selected = {}
        for row in failed:
            match = COVERAGE_ID.match(row.evidence)
            if not match or len(owners.get(match[1], ())) != 1:
                # For an unbound source claim keep ordinary quote recovery.
                return None
            selected[match[1]] = owners[match[1]]
        return _requirement_patch_index(locations, selected) if selected else None
    if type(output).__name__ == "MappingFeasibilityDesign" and field_refs:
        eligible = {
            key: {
                path
                for path in field_refs.values()
                if any(path.startswith(root + "/") for root in roots)
            }
            for key, roots in owners.items()
            if key in required_ids
        }
        return ReviewFieldIndex(field_refs, eligible)
    if (
        not isinstance(output, TestCaseBaselineOutput)
        or not field_refs
        or not required_ids
    ):
        return field_index
    eligible: dict[str, set[str]] = {}
    for path in field_refs.values():
        if match := re.match(
            r"/cases/(\d+)/(?:steps/|expected_result$|preconditions/|business_uat/)",
            path,
        ):
            case = output.cases[int(match[1])]
            for scenario in case.scenario_ids:
                eligible.setdefault(scenario, set()).add(path)
    return ReviewFieldIndex(field_refs, eligible)


def _context_anchors(
    output: BaseModel, owners: dict[str, set[str]]
) -> dict[str, str] | None:
    """Index statement text once and register the section for each labelled need."""
    if not isinstance(output, ContextPackageOutput):
        return None
    statements = {}
    for i, section in enumerate(output.sections):
        for j, row in enumerate(section.statements):
            statement = " ".join(row.text.split())
            statements[f"/sections/{i}/statements/{j}/text"] = statement
            if row.permission and row.permission.rule_id:
                owners.setdefault(row.permission.rule_id, set()).add(f"/sections/{i}")
            elif match := _NEED_ID.match(statement):
                owners.setdefault(match[0], set()).add(f"/sections/{i}")
    return statements


def _review_prompt(
    output: BaseModel, instruction: str | None, quotes: bool, focus: str | None
) -> str:
    """Keep citation instructions static so provider prefix caching stays hot."""
    _ = focus
    name = type(output).__name__
    prompt = instruction or artifact_review_prompt(name)
    if name in _CITATION_CANDIDATES:
        prompt += "\n\n" + render_prompt(
            "shared/quality_review_messages", "resolve_candidate_sources"
        )
    if quotes and isinstance(output, ContextPackageOutput):
        prompt += "\n\n" + render_prompt(
            "shared/quality_review_messages", "context_candidate_locations"
        )
    elif quotes:
        prompt += "\n\n" + render_prompt(
            "shared/quality_review_messages",
            "requirement_candidate_locations"
            if isinstance(output, RequirementsBaselineOutput)
            else "candidate_locations",
        )
    return prompt


def _partition_candidate(visible: dict, *, keep_rationale: bool = False) -> str:
    """Keep the original row coordinates and remove only repeated metadata."""
    stories = [row for row in visible["requirements"] if row is not None]
    if not stories:
        return json.dumps(visible, ensure_ascii=False, separators=(",", ":"))
    refs = stories[0]["source_references"]
    if all(row["source_references"] == refs for row in stories):
        visible["source_references_for_all_requirements"] = refs
        for row in stories:
            del row["source_references"]
    for row in stories:
        for detail in row["implementation_details"]:
            if detail["status"] == "specified":
                del detail["status"]
        for scenario in row["acceptance_scenarios"]:
            if scenario["coverage_status"] == "specified":
                del scenario["coverage_status"]
                if not keep_rationale:
                    del scenario["coverage_rationale"]
    return json.dumps(visible, ensure_ascii=False, separators=(",", ":"))


def _review_candidate(
    request: AIRequest,
    output: BaseModel,
    field_index: ReviewFieldIndex | None,
    review_rows: dict[str, set[int]] | None,
    require_candidate_quotes: bool,
    story_case_keys: dict[str, str] | None = None,
    story_partition: bool = False,
    *,
    compact_story: bool = False,
) -> tuple[str, dict[str, object]]:
    """Index complete evidence once unless a restricted view needs its own index."""
    # Context independently reviews each answer in scope. Matching question
    # text alone cannot settle an incomplete or contradictory reply.
    answered = (
        set()
        if isinstance(output, ContextPackageOutput)
        else answered_question_keys(request.messages)
    )
    # Preserve original pointers on a partial review. Hidden rows cannot
    # supply a quote, a reference or an ownership match for a changed item.
    visible = (
        output.model_dump()
        if answered or require_candidate_quotes or review_rows
        else {}
    )
    locations = {}
    if answered:
        locations = _candidate_locations(visible)
        _check_repeated_open_questions(answered, locations)
    # Scope only after checking all rows for previously answered questions.
    if review_rows or not require_candidate_quotes:
        locations = {}
    if review_rows:
        for name, positions in review_rows.items():
            rows = visible[name]
            if (type(output).__name__, name) in {
                ("TaskPlan", "tasks"),
                ("TaskPlan", "coverage"),
                ("PrototypePlan", "screens"),
            }:
                # Preserve every cited index. A later unrelated item must not
                # change an earlier group's exact review input with trailing nulls.
                rows = rows[: max(positions, default=-1) + 1]
            visible[name] = [
                item if i in positions else None for i, item in enumerate(rows)
            ]
    if (
        story_case_keys
        and isinstance(output, RequirementsBaselineOutput)
        and review_rows
    ):
        return _worksheet_candidate(visible, set(story_case_keys.values()))
    if (
        (
            story_partition
            or compact_story
            or request.recovery_task == "story-corrections"
        )
        and isinstance(output, RequirementsBaselineOutput)
        and require_candidate_quotes
    ):
        # Index the fields actually shown to this reviewer, including when
        # some stories are omitted. Metadata cannot authorize a hidden edit.
        candidate = _partition_candidate(visible, keep_rationale=not story_partition)
        return candidate, _candidate_locations(visible)
    scoped = visible if review_rows else None
    if review_rows and type(output).__name__ == "ArchitectureView":
        # Null nodes look like broken graph links. Label omissions only on
        # the wire, keeping both their content and the label out of citations.
        scoped = visible.copy()
        for name in review_rows:
            scoped[name] = [
                {"out_of_scope": True} if item is None else item
                for item in visible[name]
            ]
    candidate = _candidate_json(
        output,
        field_index,
        scoped=scoped,
        compact_task_plan=not require_candidate_quotes,
    )
    if require_candidate_quotes and not locations:
        locations = _candidate_locations(visible)
    return candidate, locations


def _worksheet_candidate(
    visible: dict, case_ids: set[str]
) -> tuple[str, dict[str, object]]:
    """Print references beside executable fields, preserving original coordinates."""
    named = re.compile(
        r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(case_ids))) + r")(?![\w-])"
    )
    examples = []
    for i, story in enumerate(visible["requirements"]):
        if story is None:
            continue
        for j, row in enumerate(story["acceptance_scenarios"]):
            cases = sorted(set(named.findall(json.dumps(row, ensure_ascii=False))))
            if not cases:
                story["acceptance_scenarios"][j] = None
                continue
            examples.append(
                {
                    "cases": cases,
                    "owner": story["requirement_id"],
                    f"G{i}.{j}": row["given"],
                    f"W{i}.{j}": row["when"],
                    f"T{i}.{j}": row["then"],
                }
            )
        for name in ("implementation_details", "dependencies", "exclusions"):
            del story[name]
    return json.dumps(
        examples, ensure_ascii=False, separators=(",", ":")
    ), _candidate_locations(visible)


def _worksheet_index(candidate: str, case_keys: dict[str, str]) -> ReviewFieldIndex:
    """Limit both initial citations and repair choices to the named scenario."""
    paths: dict[str, set[str]] = {case: set() for case in case_keys.values()}
    references = {}
    for row in json.loads(candidate):
        for alias in row:
            if alias in {"cases", "owner"}:
                continue
            path = _story_pointer(alias)
            references[alias] = path
            for case in row["cases"]:
                paths[case].add(path)
    return ReviewFieldIndex(
        references, {key: paths[case] for key, case in case_keys.items()}
    )


def _normalize_story_gaps(
    review: ArtifactQualityReview,
    output: RequirementsBaselineOutput,
    locations: dict[str, object] | None = None,
) -> None:
    """Expand only exact coordinates of existing fields on the rejected draft."""

    def resolve(location: str) -> str:
        """Preserve unknown or hidden aliases for the broader repair path."""
        nonlocal locations
        path = _story_pointer(location)
        if path == location:
            return location
        if locations is None:
            locations = _candidate_locations(output.model_dump())
        return path if path in locations else location

    for finding in review.findings:
        finding.location = resolve(finding.location)
        # A counterexample can name the scenario instead of its parent.
        # Only the exact ID at the stated row can establish ownership.
        if finding.item_key and (
            match := re.fullmatch(
                r"/requirements/(\d{1,6})/acceptance_scenarios/(\d{1,6})/(?:given|when|then|coverage_rationale)",
                finding.location,
            )
        ):
            story_index, row_index = map(int, match.groups())
            if story_index < len(output.requirements):
                story = output.requirements[story_index]
                if (
                    row_index < len(story.acceptance_scenarios)
                    and story.acceptance_scenarios[row_index].scenario_id
                    == finding.item_key
                    and finding.item_key.startswith(story.requirement_id + "-SC-")
                ):
                    finding.item_key = story.requirement_id
    for check in review.coverage:
        if check.status != "covered":
            check.candidate_location = resolve(check.candidate_location)
    # A synthesized checklist finding can carry the source ID in item_key.
    # Keep the ID as evidence and route only a matching rejected check whose
    # exact field belongs to a known story. Never infer ownership from prose.
    checks = {
        (row.evidence, row.candidate_location, row.explanation, row.coverage_correction)
        for row in review.coverage
        if row.status != "covered"
    }
    for finding in review.findings:
        if not re.fullmatch(r"CHECK_\d+(?:_\d+)?", finding.item_key or ""):
            continue
        if (
            finding.item_key != finding.evidence
            or (finding.evidence, finding.location, finding.issue, finding.correction)
            not in checks
        ):
            continue
        if locations is None:
            locations = _candidate_locations(output.model_dump())
        if isinstance(locations.get(finding.location), str) and (
            owner := _item_key(finding.location, output)
        ):
            finding.item_key = owner


def merge_group_reviews(
    results: list[AIResult | QualityReviewError],
    output: BaseModel,
    started: float,
    *,
    include_first_coverage: bool,
) -> AIResult:
    """Keep all blocking findings and charge each independent call once."""
    reviews = [
        r.review if isinstance(r, QualityReviewError) else r.output for r in results
    ]
    combined = ArtifactQualityReview(
        coverage=[
            row
            for review in (reviews if include_first_coverage else reviews[1:])
            for row in review.coverage
        ],
        decision_checks=list(
            {
                check.model_dump_json(): check
                for review in reviews
                for check in review.decision_checks
            }.values()
        ),
        findings=list(
            {
                finding.model_dump_json(): finding
                for review in reviews
                for finding in review.findings
            }.values()
        ),
    )
    failures = [r for r in results if isinstance(r, QualityReviewError)]
    if failures:
        if isinstance(output, RequirementsBaselineOutput):
            _normalize_story_gaps(combined, output)
        error = QualityReviewError(combined)
        # Parallel checks can each see a different slice of the same draft.
        error.rejected_candidate_hash = hashlib.sha256(
            output.model_dump_json().encode()
        ).hexdigest()
        error.retry_stopped = any(failure.retry_stopped for failure in failures)
        error.usage = tuple(
            item
            for r in results
            for item in (r.usage if isinstance(r, QualityReviewError) else (r,))
        )
        error.item_reviews = _group_item_findings(combined, output, [])
        raise error
    return combine_results(results, combined, started)


def _missing_source_needs(
    output: BaseModel, candidate: str, inventory: dict[str, str]
) -> list[ReviewFinding]:
    """A missing mandatory ID cannot be repaired by a reviewer verdict."""
    if not inventory:
        return []
    candidate_ids = (
        set(owning_paths(output, inventory))
        if isinstance(output, ContextPackageOutput)
        else set(_NEED_ID.findall(candidate))
    )
    if not isinstance(output, ContextPackageOutput):
        candidate_ids.update(re.findall(r"\b[A-Z]+[0-9]+\b", candidate))
    return [
        ReviewFinding(
            item_key=identifier,
            location=type(output).__name__,
            issue=f"Source need {identifier} is absent from candidate traceability",
            evidence=inventory[identifier],
            correction="Prefix an owning Context statement with its source need "
            "ID (or retain it in a planned story outcome) "
            "and preserve its required operations, conditions and exceptions.",
            severity="material",
            confidence="high",
        )
        for identifier in sorted(inventory.keys() - candidate_ids)
    ]


def check_source_inventory(
    output: BaseModel, candidate: str, inventory: dict[str, str]
) -> None:
    """Report missing source needs against the exact candidate under review."""
    findings = _missing_source_needs(output, candidate, inventory)
    if not findings:
        return
    review = ArtifactQualityReview(
        coverage=[
            CoverageCheck(
                evidence=f.evidence,
                candidate_location=f.location,
                status="missing",
                explanation=f.issue,
            )
            for f in findings
        ],
        decision_checks=[],
        findings=findings,
    )
    error = QualityReviewError(review)
    error.rejected_candidate_hash = hashlib.sha256(
        output.model_dump_json().encode()
    ).hexdigest()
    error.item_reviews = _group_item_findings(review, output, [])
    raise error


def _subject_inventory(
    output: BaseModel,
    subjects: dict[str, tuple[str, str]],
    locations: dict[str, object],
    *,
    compact: bool,
) -> str:
    """Point to exact claims already present in the complete candidate."""
    original = json.dumps(subjects, ensure_ascii=False)
    local = type(output).__name__ == "ArchitectureView"
    if not local and type(output).__name__ != "ArchitectureDesign":
        return original
    views = (
        {output.kind: ""}
        if local
        else {view.kind: f"/views/{i}" for i, view in enumerate(output.views)}
    )
    pointers = {}
    for key, (location, claim) in subjects.items():
        # Host-bound controls already use JSON pointers. Keep the full claim
        # for any unverified path or a reviewer that must quote it directly.
        if (
            compact
            and location.startswith("/views/")
            and locations.get(location) == claim
        ):
            pointers[key] = location
            continue
        kind, _, path = location.partition(".")
        if kind not in views:
            return original
        if local:
            # A repeated label can match the wrong row. Check the assigned
            # subject number and field as well as the visible candidate text.
            match = re.fullmatch(rf"ARCH-{kind.upper()}-(NODE|EDGE)-(\d{{3,}})", key)
            if not match:
                return original
            index = int(match[2]) - 1
            expected = (
                f"nodes[{index}].responsibility"
                if match[1] == "NODE"
                else f"edges[{index}].label"
            )
            if path != expected:
                return original
        path = re.sub(r"\[(\d+)\]", r"/\1", path).replace(".", "/")
        pointer = f"{views[kind]}/{path}"
        if locations.get(pointer) != claim:
            return original
        pointers[key] = pointer
    indexed = json.dumps(pointers, ensure_ascii=False, separators=(",", ":"))
    return indexed if len(indexed.encode()) < len(original.encode()) else original


def _coverage_request(
    review_request: AIRequest,
    output: BaseModel,
    locations: dict[str, object],
    owners: dict[str, set[str]],
    required_ids: set[str],
    *,
    require_candidate_quotes: bool,
    review_rows: dict[str, set[int]] | None,
    coverage_subjects: dict[str, tuple[str, str]] | None,
    compact: bool,
    repair_quote_at_claimed_field: bool,
) -> AIRequest:
    """Add the exact obligations and navigation hints for the visible draft."""
    if require_candidate_quotes and isinstance(output, TestCaseBaselineOutput):
        index_scope = review_rows.get("cases") if review_rows else None
        case_index = {
            case.case_id: case.scenario_ids
            for index, case in enumerate(output.cases)
            if index_scope is None or index in index_scope
        }
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "test_case_locations",
                        case_index=json.dumps(case_index),
                    ),
                ),
            ),
        )
    if coverage_subjects:
        # Local architecture checks do not require candidate quotes. Index
        # the actual transmitted view, including its masked row positions.
        if type(output).__name__ == "ArchitectureView" and not locations:
            locations = _candidate_locations(
                json.loads(review_request.sources[-1].content)
            )
        inventory = _subject_inventory(
            output, coverage_subjects, locations, compact=compact
        )
        if (
            type(output).__name__ == "ArchitectureDesign"
            and require_candidate_quotes
            and required_ids
            and len(coverage_subjects) >= 16
            and all(key.startswith("ARCH-") for key in coverage_subjects)
        ):
            # Only the component locations are host-bound. Every requirement
            # still needs independent proof from an actual candidate field.
            schema = ArchitectureSubjectReview
            message = render_prompt(
                "shared/quality_review_messages",
                "architecture_subjects",
                ensure_ascii_false=inventory,
            )
        else:
            schema = SubjectReview if compact else ArtifactQualityReview
            message = render_prompt(
                "shared/quality_review_messages",
                "compact_subjects"
                if compact
                else "for_each_subject_independently_judge_whether_its",
                ensure_ascii_false=inventory,
            )
        review_request = replace(
            review_request,
            response_schema=schema,
            # Constrain short, host-defined claim lists on the wire. Large
            # ledgers keep the existing grammar and the same strict local checks.
            coverage_subject_ids=(
                tuple(coverage_subjects)
                if schema is not ArtifactQualityReview
                and len(coverage_subjects) <= 128
                and all(re.fullmatch(r"[\w-]{1,80}", k) for k in coverage_subjects)
                else ()
            ),
            messages=(*review_request.messages, AIMessage(role="user", text=message)),
        )
    if required_ids:
        checklist: list[str] | dict[str, list[str]] = sorted(required_ids)
        if repair_quote_at_claimed_field:
            # Paths are navigation hints only. Missing and ambiguous IDs remain
            # mandatory and all verdicts still need independent validation.
            paths: dict[str, list[str]] = {key: [] for key in checklist}
            for path, value in locations.items():
                if path.startswith("/") and isinstance(value, str):
                    for key in set(_NEED_ID.findall(value)) & required_ids:
                        paths[key].append(path)
                        # A story can record a need in its outcome and separately
                        # name it in an open decision. Bind only the cited field.
                        if re.fullmatch(
                            r"/stories/\d+/(?:outcome|unresolved_decisions/\d+)", path
                        ):
                            owners.setdefault(key, set()).add(path)
            checklist = paths
        checklist_json = json.dumps(checklist)
        if review_request.response_schema is ArchitectureSubjectReview:
            checklist_text = render_prompt(
                "shared/quality_review_messages",
                "architecture_requirements",
                sorted_required_ids=checklist_json,
            )
        elif review_request.response_schema in (IndexedReview, StoryScenarioReview):
            checklist_text = render_prompt(
                "shared/quality_review_messages",
                "indexed_coverage_requirements",
                sorted_required_ids=checklist_json,
            )
        else:
            checklist_text = render_prompt(
                "shared/quality_review_messages",
                "provide_a_distinct_coverage_evidence_entry_for",
                sorted_required_ids=checklist_json,
            )
        review_request = replace(
            review_request,
            messages=(
                *review_request.messages,
                AIMessage(role="user", text=checklist_text),
            ),
        )
    return review_request


def _context_inventory_references(
    request: AIRequest,
    output: ContextPackageOutput,
    inventory: dict[str, str],
    required_ids: set[str],
) -> tuple[AIRequest, ReviewFieldIndex]:
    """Bind checklist names to statement owners and update required IDs."""
    # The shared reviewer protocol needs a single token per checklist entry.
    # Keep the original identifier in the document and in the package.
    aliases = {}
    paths = owning_paths(output, inventory)
    for key in sorted(inventory):
        if re.fullmatch(r"[\w-]+", key):
            continue
        alias = f"SOURCE{len(aliases) + 1}"
        while alias in required_ids:
            alias += "_"
        required_ids.discard(key)
        required_ids.add(alias)
        aliases[alias] = key
        paths[alias] = paths.pop(key)
    # Check both field references and direct quotes against the same owner.
    # Preserve the general citation index for all supplemental review rows.
    inventory_fields = ReviewFieldIndex({}, paths)
    if aliases:
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "context/package_revision_messages",
                        "inventory_coverage_aliases",
                        aliases=json.dumps(aliases, ensure_ascii=False),
                    ),
                ),
            ),
        )
    return request, inventory_fields


def _review_fields(
    output: BaseModel,
    candidate: str,
    locations: dict[str, object],
    field_index: ReviewFieldIndex | None,
    evidence_scope: ReviewEvidenceScope | None,
    required_coverage_ids: set[str] | None,
    *,
    automatic: bool,
) -> dict[str, str]:
    """Filter the field index to eligible routes before offering any references."""
    # Build uses executable statements scoped to individual verification cases.
    field_refs = {}
    if field_index:
        field_refs = field_index.references
    elif locations and automatic:
        pattern = None
        if evidence_scope:
            pattern = evidence_scope.reference_pattern
        elif isinstance(output, RequirementsBaselineOutput):
            pattern = _REQUIREMENT_EVIDENCE_PATH
        elif isinstance(output, ContextPackageOutput):
            pattern = re.compile(r"/sections/\d+/statements/\d+/text")
        field_refs = _field_references(candidate, locations, field_pattern=pattern)

    if field_index and required_coverage_ids:
        # Each pass may cite only its own steps, selected branches and exclusions.
        keys = required_coverage_ids
        if type(output).__name__ == "DataFlowDesign" and output.non_flow_scenarios:
            # Offer external-case reasons alongside the requested parent. The
            # validator still binds each reason solely to the exact scenario ID.
            keys = keys | {
                row.scenario_id
                for row in output.non_flow_scenarios
                if row.scenario_id.partition("-SC-")[0] in keys
            }
        return field_index.scoped_references(keys)
    return field_refs


def _story_references(
    locations: dict[str, object],
    worksheet: ReviewFieldIndex | None,
) -> tuple[tuple[AIMessage, ...], tuple[str, ...]]:
    """Publish exact coordinates from this projection without repeating the draft."""
    if worksheet:
        return (), tuple(worksheet.references)
    coordinates = []
    descriptions = []
    for path, value in locations.items():
        if not _story_evidence_field(path, value):
            continue
        key = _story_coordinate(path)
        coordinates.append(key)
        if path.endswith("/description"):
            owner = locations[path.removesuffix("description") + "requirement_id"]
            descriptions.append(f"{owner}={key}")
    messages = ()
    if descriptions:
        text = render_prompt(
            "requirements/story_generation_messages",
            "story_coordinates",
            descriptions=", ".join(descriptions),
        )
        messages = (AIMessage("user", text),)
    return messages, tuple(coordinates)


def _group_flow_references(refs: dict[str, str]) -> tuple[str, tuple[str, ...]] | None:
    """Send repeated step IDs and digests once, preserving every offered field."""
    groups: dict[str, list[str]] = {}
    for ref in refs:
        owner, _, path = ref.partition("/")
        field, _, digest = path.rpartition("@")
        if not owner or not field or not digest or "@" in owner:
            return None
        groups.setdefault(f"{owner}@{digest}", []).append(field)
    packed = json.dumps(groups, separators=(",", ":"))
    if len(packed) >= sum(map(len, refs)):
        return None
    fields = dict.fromkeys(name for names in groups.values() for name in names)
    return packed, tuple(fields)


def _reference_messages(
    refs: dict[str, str],
    output: BaseModel,
    *,
    field_index: ReviewFieldIndex | None,
    evidence_scope: ReviewEvidenceScope | None,
) -> tuple[tuple[AIMessage, ...], tuple[str, ...]]:
    """Keep the prompt and candidate_reference enum in the same citation format."""
    if not refs:
        return (), ()
    if (
        field_index
        and not evidence_scope
        and type(output).__name__ == "DataFlowDesign"
        and len(refs) >= 16
        and (grouped := _group_flow_references(refs))
    ):
        packed, fields = grouped
        text = render_prompt(
            "shared/quality_review_messages",
            "grouped_flow_references",
            references=packed,
        )
        return (AIMessage(role="user", text=text),), fields
    references = json.dumps(list(refs) if field_index else refs, separators=(",", ":"))
    if evidence_scope:
        text = render_prompt(
            "synthetic_test_data/fixture_messages",
            "fixture_field_references",
            references=references,
        )
    elif isinstance(output, RequirementsBaselineOutput):
        text = render_prompt(
            "shared/quality_review_messages",
            "requirement_field_references",
            references=references,
        )
    elif isinstance(output, ContextPackageOutput):
        text = render_prompt(
            "context/context_package_service_messages",
            "statement_references",
            references=references,
        )
    else:
        text = render_prompt(
            "shared/quality_review_messages",
            "flow_references" if field_index else "field_references",
            references=references,
        )
    # Ordinary reviews can also use pointers outside their budgeted short index.
    ids = (
        ()
        if isinstance(output, RequirementsBaselineOutput) and not field_index
        else tuple(refs)
    )
    return (AIMessage(role="user", text=text),), ids


def _expand_partition_matches(
    review: IndexedReview, required: set[str]
) -> IndexedReview:
    """Expand shared field citations before the ordinary per-key proof checks."""
    if not any("," in match.evidence for match in review.matches):
        return review
    expanded = []
    for match in review.matches:
        if "," not in match.evidence:
            expanded.append(match)
            continue
        keys = [key.strip() for key in match.evidence.split(",")]
        empty = sum(1 for key in keys if not key)
        unknown = sum(1 for key in keys if key and key not in required)
        duplicates = len(keys) - len(set(keys))
        if empty or unknown or duplicates:
            raise InvalidReviewResponseError(
                diagnostics={
                    "code": "invalid_grouped_coverage",
                    "count": len(keys),
                    "empty": empty,
                    "unknown": unknown,
                    "duplicates": duplicates,
                }
            )
        expanded.extend(match.model_copy(update={"evidence": key}) for key in keys)
    return review.model_copy(update={"matches": expanded})


def _expand_review(
    result: AIResult,
    line_matches: dict[int, StatementMatch],
    visible_refs: dict[str, str],
    coverage_subjects: dict[str, tuple[str, str]] | None,
    *,
    story_keys: tuple[str, ...] | None,
    partition_ids: set[str] | None = None,
) -> ArtifactQualityReview:
    """Validate compact references and expand each response to the same review shape."""
    output = result.output
    if isinstance(output, IndexedReview):
        output = normalize_matches(
            output, story_keys if story_keys is not None else visible_refs
        )
    if isinstance(output, PassageReview):
        confirmed = set(output.confirmed_lines)
        if (
            len(confirmed) != len(output.confirmed_lines)
            or not confirmed <= line_matches.keys()
            or any(row.ref not in visible_refs for row in output.matches)
        ):
            raise InvalidReviewResponseError(
                diagnostics={"code": "invalid_passage_coverage"}
            )
        return output.model_copy(
            update={
                "matches": [
                    *output.matches,
                    *(line_matches[n] for n in output.confirmed_lines),
                ]
            }
        ).expand()
    elif isinstance(output, IndexedContextReview):
        return output.expand()
    elif story_keys is not None and isinstance(output, IndexedReview):
        if partition_ids is not None:
            output = _expand_partition_matches(output, partition_ids)
        return output.expand(pointers=True)
    elif isinstance(output, SubjectReview):
        keys = {row.evidence for row in output.coverage}
        # Known duplicates go through the same preflight as full
        # reviews. Only unambiguous, independently bound rows survive.
        unknown = keys.difference(coverage_subjects or ())
        if unknown:
            raise InvalidReviewResponseError(
                diagnostics={
                    "code": "unknown_review_subject",
                    "count": len(unknown),
                }
            )
        return output.expand()
    else:
        return ArtifactQualityReview.model_validate(output).model_copy(deep=True)


def _can_retry_review(
    error: ProviderUnavailableError | ValidationError, *, split_on_truncation: bool
) -> bool:
    """Let the caller reduce a wide batch instead of repeating a truncated request."""
    if isinstance(error, ProviderUnavailableError) and error.retry_stopped:
        return False
    if (
        isinstance(error, ValidationError)
        or error.error_code == "provider_invalid_response"
    ):
        return True
    return error.error_code == "provider_output_truncated" and not split_on_truncation


def _review_retry_feedback(
    exc: ProviderUnavailableError | ValidationError,
    *,
    html: bool,
) -> tuple[str, list[dict]]:
    """Report response errors without copying evidence into diagnostics."""
    if isinstance(exc, ValidationError):
        errors = exc.errors(include_input=False, include_url=False)[:12]
        detail = "; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'review'}: {error['type']}"
            for error in errors
        )
        return detail, [
            {"code": error["type"], "location": ".".join(map(str, error["loc"]))[:160]}
            for error in errors
        ]
    if (
        isinstance(exc, InvalidReviewResponseError)
        and exc.diagnostics.get("code") == "unknown_review_subject"
    ):
        detail = render_prompt(
            "shared/quality_review_messages",
            "unknown_review_subject",
            count=exc.diagnostics["count"],
        )
        return detail, [exc.diagnostics]
    if (
        isinstance(exc, InvalidReviewResponseError)
        and exc.diagnostics.get("code") == "invalid_grouped_coverage"
    ):
        return (
            "The grouped evidence included an unknown, empty or repeated key. "
            "Use exactly one key from Required coverage IDs per match or gap. "
            "Return each listed key once, without commas, ranges or extra labels.",
            [exc.diagnostics],
        )
    if (
        isinstance(exc, StructuredResponseError)
        and exc.error_code != "provider_output_truncated"
    ):
        return exc.detail, [
            {
                "code": issue["issue"],
                "location": ".".join(map(str, issue["path"]))[:160],
            }
            for issue in exc.diagnostics["issues"][:12]
        ] or [{"code": exc.diagnostics["category"]}]
    detail = getattr(exc, "detail", "")
    if exc.error_code == "provider_output_truncated":
        detail = render_prompt(
            "shared/quality_review_messages",
            "complete_truncated_html_review" if html else "complete_truncated_review",
        )
    return detail, [{"code": exc.error_code}]


def _review_response_diagnostic(
    exc: ProviderUnavailableError | ValidationError,
    request: AIRequest,
    attempt: int,
    *,
    html: bool,
    partition: bool,
    required_count: int,
    worksheet: bool,
    patch: bool,
) -> tuple[str, dict]:
    """Keep only schema coordinates and counts in the review failure history."""
    detail, issues = _review_retry_feedback(exc, html=html)
    diagnostic = {"attempt": attempt + 1, "issues": issues}
    if partition:
        diagnostic.update(
            required_count=required_count,
            response_schema=request.response_schema.__name__,
            worksheet=worksheet,
        )
        if not patch and not detail:
            detail = (
                "Return one JSON object with matches, gaps and decision_checks. "
                "Use one exact assigned key per match or gap. Include every "
                "required field and no additional fields. Check all keys once."
            )
    return detail, diagnostic


def _record_review_diagnostic(
    diagnostics: dict,
    diagnostic: dict,
    *,
    grouped_recheck: bool = False,
    retrying_citation: bool = False,
) -> None:
    """Retain every attempt and distinguish routine rechecks from failed reviews."""
    diagnostics["attempts"].append(diagnostic)
    if grouped_recheck:
        logger.info(
            "Rechecking grouped Data Flow claims individually: diagnostic=%s",
            json.dumps(diagnostic),
        )
        return
    if retrying_citation:
        logger.info(
            "Retrying citations: candidate_type=%s diagnostic=%s",
            diagnostics["candidate_type"],
            json.dumps(diagnostic),
        )
        return
    logger.warning(
        "Artifact review validation failed: candidate_type=%s diagnostic=%s",
        diagnostics["candidate_type"],
        json.dumps(diagnostic),
    )


async def _pending_review(storage: ArtifactStorage, key: str) -> dict | None:
    """Restore the full review. Recompute stale row positions during validation."""
    pending = await read_json(storage, key, 5_000_000)
    if pending is not None:
        try:
            return ArtifactQualityReview.model_validate(pending["review"]).model_dump(
                mode="json"
            )
        except KeyError, TypeError, ValidationError:
            return None
    return None


def _story_pointer_prompt(
    local: bool,
    parallel: bool,
    partition: bool,
    *,
    require_rule_tests: bool,
    propose_scenarios: bool,
) -> str:
    """Ask for executable proofs before the corresponding citation instructions."""
    sections = []
    if require_rule_tests:
        sections.append(
            render_prompt("requirements/story_generation_messages", "story_rule_tests")
        )
    if propose_scenarios:
        sections.append(
            render_prompt(
                "requirements/story_generation_messages", "propose_scenario_changes"
            )
        )
    if partition:
        sections.append(
            render_prompt("requirements/story_generation_messages", "review_domain")
        )
    elif local:
        sections.append(
            render_prompt(
                "requirements/story_generation_messages", "review_single_pointers"
            )
        )
    else:
        sections.append(
            render_prompt(
                "requirements/story_generation_messages",
                "review_parallel_pointers" if parallel else "review_story_pointers",
            )
        )
    return "\n\n".join(sections)


def _candidate_review_message(
    prompt: str,
    contract: str,
    include_generation_contract: bool,
    focus: str | None = None,
) -> str:
    """Include the generation contract once and append optional per-batch focus."""
    if not include_generation_contract:
        message = render_prompt(
            "shared/quality_review_messages", "review_candidate_against_evidence"
        )
    else:
        shared = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT) + "\n\n"
        if prompt.startswith(shared):
            contract = contract.removeprefix(shared)
        message = render_prompt(
            "shared/quality_review_messages",
            "review_this_candidate_against_the_evidence_and",
            request_system_instruction=contract,
        )
    if focus:
        # Place per-batch focus in the trailing user message so sibling reviews
        # share one immutable system_instruction for Gemini prefix caching.
        message += render_prompt(
            "shared/quality_review_messages", "prompt", focus=focus
        )
    return message


def _indexed_context_request(
    review_request: AIRequest,
    indexed_inventory: bool,
    indexed: bool,
    line_matches: bool,
) -> AIRequest:
    """Select the verified passage schema and its matching review instruction."""
    if indexed_inventory:
        review_request = replace(review_request, response_schema=IndexedContextReview)
    elif indexed:
        guidance = render_prompt(
            "context/context_package_service_messages",
            "passage_review" if line_matches else "indexed_review",
        )
        review_request = replace(
            review_request,
            response_schema=PassageReview if line_matches else IndexedContextReview,
            messages=(*review_request.messages, AIMessage(role="user", text=guidance)),
        )
    return review_request


def _review_record(request: AIRequest, saved: BaseModel) -> dict:
    """Keep a private inventory receipt with each exact, scoped review result."""
    verdict = saved.model_dump(mode="json")
    if selection := request.evidence_selection:
        return {"verdict": verdict, "dependencies": selection.record()}
    return verdict


async def _read_review_record(
    storage: ArtifactStorage,
    request: AIRequest,
    provider: AIProvider,
    contract: dict,
    *,
    allow_equivalent: bool,
) -> tuple[str, str | None, set[str], dict | None]:
    """Find an exact or content-equivalent review within this project version."""
    key = f"review-cache/{request_digest(request, provider, **contract)}.json"
    cached = await read_json(storage, key, 5_000_000)
    selection = request.evidence_selection
    if selection and cached is not None:
        if not selection.matches_record(cached.get("dependencies")):
            # An invalid receipt cannot fall back to its own portable copy.
            return key, None, set(), None
        cached = cached.get("verdict")
    equivalent = (
        versioned_evidence_request(request)
        if allow_equivalent and cached is None
        else None
    )
    if equivalent is None:
        return key, None, set(), cached
    normalized, prefixes = equivalent
    if selection:
        contract = dict(
            contract,
            selection_version=selection.version,
            selection_targets=selection.targets,
            policy=selection.record()["policy"],
        )
    summary_key = request_digest(normalized, provider, **contract)
    equivalent_key = f"review-cache/by-version/{summary_key}.json"
    return (
        key,
        equivalent_key,
        prefixes,
        await read_json(storage, equivalent_key, 5_000_000),
    )


async def _publish_equivalent_review(
    storage: ArtifactStorage | None,
    key: str | None,
    provider_name: str,
    prefixes: set[str],
    review: ArtifactQualityReview,
) -> None:
    """Transfer passing subject verdicts only when every citation is portable."""
    if provider_name == "reviewed-cache":
        from core.v1.services.telemetry.observations import record_review_reuse

        record_review_reuse(equivalent=key is not None)
        return
    if storage is None or key is None:
        return
    verdict = review.model_dump_json().casefold()
    if not any(prefix in verdict for prefix in prefixes):
        with suppress(DomainError, OSError):
            await save_json(storage, key, review.model_dump(mode="json"))


def _compact_revision_review(
    review_request: AIRequest,
    retained_inventory: dict[str, CoverageCheck] | None,
    indexed_inventory: bool,
    field_refs: dict[str, str],
) -> AIRequest:
    """Use existing exact statement references when projection is unnecessary."""
    if retained_inventory and not indexed_inventory and field_refs:
        # A reference index already exists even when there are no verbatim
        # passages to project. Keep every mandatory ID and resolve the quote
        # from its selected statement rather than asking for a second copy.
        review_request = replace(
            review_request,
            response_schema=IndexedContextReview,
            messages=(
                *review_request.messages,
                AIMessage(
                    "user",
                    render_prompt(
                        "context/context_package_service_messages",
                        "revision_references",
                    ),
                ),
            ),
        )
    return review_request


def _use_indexed_inventory(
    inline_checklist: bool,
    citation_paths: set[str] | None,
    inventory: dict[str, str],
    retained: dict[str, CoverageCheck] | None,
) -> bool:
    """Use compact references for a large or partially verified checklist."""
    return (
        inline_checklist
        and citation_paths is None
        and (len(inventory) >= 16 or bool(retained))
    )


def _exclude_retained_inventory(
    output: BaseModel,
    inventory: dict[str, str],
    required_ids: set[str],
    retained: dict[str, CoverageCheck] | None,
) -> None:
    """Narrow the verdict list only after the complete inventory is checked."""
    if not retained:
        return
    if (
        not isinstance(output, ContextPackageOutput)
        or not retained.keys() <= inventory.keys()
    ):
        raise InvalidReviewResponseError()
    required_ids.difference_update(retained)


def _restore_retained_inventory(
    review: ArtifactQualityReview, retained_inventory: dict[str, CoverageCheck] | None
) -> ArtifactQualityReview:
    """Merge valid earlier proofs after evaluating all new findings."""
    if retained_inventory:
        # A fresh finding always overrides a retained proof. Only attach
        # earlier rows after the new review has passed all of its checks.
        confirmed = {
            match[1]
            for row in review.coverage
            if (match := COVERAGE_ID.match(row.evidence))
        }
        review = review.model_copy(
            update={
                "coverage": [
                    *review.coverage,
                    *(
                        row
                        for key, row in retained_inventory.items()
                        if key not in confirmed
                    ),
                ]
            }
        )
    return review


@dataclass
class _GroupedFlowClaims:
    """Recheck grouped claims without assigning another case's evidence."""

    index: ReviewFieldIndex | None
    headings: list[str] = field(default_factory=list)
    requested: set[str] = field(default_factory=set)

    def preflight(
        self, review: ArtifactQualityReview, can_patch: bool, bound: set[str]
    ) -> tuple[ArtifactQualityReview, ArtifactQualityReview]:
        """Keep original grouped claims intact for checkpoint replay."""
        self.requested.clear()
        if not can_patch:
            return review, review
        if bound:
            review = _preflight_coverage(review, bound)
        if not self.index or not (groups := self.index.grouped_claims(review)):
            return review, review
        self.requested.update(*groups.values())
        self.headings.extend(review.coverage[i].evidence for i in groups)
        remaining = review.model_copy(
            update={
                "coverage": [
                    row for i, row in enumerate(review.coverage) if i not in groups
                ]
            }
        )
        return remaining, review

    def patch(
        self,
        request: AIRequest,
        indices: set[int],
        missing: set[str],
        locations: dict[str, object],
    ) -> tuple[tuple[AISource, ...], tuple[AIMessage, ...], tuple[str, ...]] | None:
        """Send only the selected rules and candidate fields for this recheck."""
        if indices or not missing or not self.headings or not self.index:
            return None
        select = self.index.grouped_case_sources
        if not select:
            return None
        cases = set(re.findall(r"\bREQ-\d+-SC-\d+\b", " ".join(self.headings)))
        sources = select(missing | cases)
        bindings = {
            ref: locations[path]
            for ref, path in self.index.scoped_references(missing).items()
        }
        messages = (
            *(message for message in request.messages if message.role == "user"),
            AIMessage(
                "user",
                render_prompt(
                    "data_design/generation_messages",
                    "flow_group_recheck",
                    ids=json.dumps(sorted(missing)),
                    claims=json.dumps(self.headings, ensure_ascii=False),
                    fields=json.dumps(bindings, ensure_ascii=False),
                ),
            ),
        )
        return sources, messages, tuple(bindings)


def _prepare_indexed_review_sources(
    output: BaseModel,
    request: AIRequest,
    candidate: str,
    field_refs: dict[str, str],
    indexed: bool,
    inline_checklist: bool,
    indexed_inventory: bool,
    citation_paths: set[str] | None,
    required_ids: set[str],
) -> tuple[tuple[AISource, ...], str, dict[str, object], bool, bool, bool]:
    """Project verbatim source passages for indexed Context reviews when beneficial."""
    review_sources = tuple(
        compact_context_citations(source)
        for source in request.sources
        if not source.category.startswith("prior_")
    )
    visible_candidate = candidate
    line_matches: dict[str, object] = {}
    mostly_verbatim = False
    if indexed or inline_checklist:
        inline_paths = None
        if inline_checklist:
            inline_paths = (
                citation_paths
                if citation_paths is not None
                else set(field_refs.values())
            )
        projection = project_passages(
            output,
            review_sources,
            candidate,
            field_refs,
            inline_paths=inline_paths,
            compact_results=indexed_inventory,
        )
        review_sources = projection.sources
        visible_candidate = projection.candidate
        remaining = len(field_refs) - len(projection.matches)
        if indexed:
            line_matches = projection.matches
            mostly_verbatim = bool(line_matches) and remaining <= min(
                12, len(field_refs) // 10
            )
        else:
            inline_checklist = projection.candidate != candidate
            indexed_inventory = indexed_inventory and inline_checklist
            if indexed_inventory and gemini_config.APP_ENVIRONMENT == "development":
                remaining -= len(projection.result_ids)
                mostly_verbatim = (
                    projection.result_ids == required_ids
                    and remaining <= min(16, len(field_refs) // 10)
                )
    return (
        review_sources,
        visible_candidate,
        line_matches,
        mostly_verbatim,
        inline_checklist,
        indexed_inventory,
    )


def _story_pointer_flags(
    output: BaseModel,
    request: AIRequest,
    candidate: str,
    field_refs: dict[str, str],
    requirements: bool,
    enforce_source_inventory: bool,
    review_instruction: str | None,
    include_generation_contract: bool,
    require_candidate_quotes: bool,
    review_rows: dict[str, set[int]] | None,
    story_partition: bool,
    compact_story: bool,
    parallel_story_check: bool,
    field_index: ReviewFieldIndex | None,
    coverage_subjects: dict[str, tuple[str, str]] | None,
    evidence_scope: ReviewEvidenceScope | None,
) -> tuple[bool, bool]:
    """Determine whether local-story and pointer-indexed review schemas apply."""
    local_story = (
        requirements
        and len(output.requirements) == 1
        and request.response_schema is RequirementOutput
        and not enforce_source_inventory
        and (len(candidate) >= 8_000 or len(field_refs) >= 20)
    )
    story_pointers = (
        requirements
        and (
            local_story
            or (
                len(output.requirements) > 1
                and (len(candidate) >= 16_000 or story_partition or compact_story)
            )
        )
        and review_instruction is not None
        and not include_generation_contract
        and require_candidate_quotes
        and (
            not review_rows
            or story_partition
            or (request.recovery_task == "story-corrections" and parallel_story_check)
        )
        and not (field_index or coverage_subjects or evidence_scope)
    )
    return local_story, story_pointers


def _compact_review_enabled(
    output: BaseModel,
    coverage_subjects: dict[str, tuple[str, str]] | None,
    required_ids: set[str],
    coverage_citations: dict[str, tuple[str, str]] | None,
    field_index: ReviewFieldIndex | None,
    evidence_scope: ReviewEvidenceScope | None,
    require_candidate_quotes: bool,
    review_instruction: str | None,
    enforce_source_inventory: bool,
) -> bool:
    """Check whether a closed list of host-bound claims can use the compact schema."""
    return bool(
        coverage_subjects
        and not (required_ids or coverage_citations or field_index or evidence_scope)
        and (
            (
                type(output).__name__ == "TaskPlan"
                and len(coverage_subjects) >= 16
                and not require_candidate_quotes
            )
            or (
                review_instruction is not None
                and not enforce_source_inventory
                and len(coverage_subjects) >= 8
            )
        )
    )


async def _send_review(
    provider: AIProvider, outgoing: AIRequest, indices: set[int]
) -> AIResult:
    """Salvage independent corrections without accepting an incomplete review."""
    started = perf_counter()
    try:
        return await provider.generate(outgoing)
    except StructuredResponseError as error:
        if outgoing.response_schema is not ReviewCoveragePatch or len(indices) < 2:
            raise
        patch = recover_corrections(error, ReviewCoveragePatch, "coverage_index")
        if not patch or not {row.coverage_index for row in patch.corrections} < indices:
            raise
        return AIResult(
            patch,
            "partial-review",
            outgoing.model,
            error.input_token_count,
            error.output_token_count,
            round((perf_counter() - started) * 1000),
            hashlib.sha256(patch.model_dump_json().encode()).hexdigest(),
            cached_input_token_count=error.cached_input_token_count,
        )


def _unresolved_checks(
    validation: _CoverageValidation, missing_ids: set[str]
) -> tuple[AIMessage, ...]:
    """Give a stalled reviewer the failed checks without raw model output."""
    codes = {issue["code"] for issue in validation.issues}
    if missing_ids:
        codes.add("missing_coverage")
    return (
        AIMessage(
            "user",
            render_prompt(
                "shared/quality_review_messages",
                "reassess_coverage",
                checks=", ".join(sorted(codes)),
            ),
        ),
    )


async def review_artifact(
    provider: AIProvider,
    request: AIRequest,
    output: BaseModel,
    *,
    focus: str | None = None,
    review_instruction: str | None = None,
    include_generation_contract: bool = True,
    require_candidate_quotes: bool = False,
    required_coverage_ids: set[str] | None = None,
    enforce_source_inventory: bool = True,
    parallel_story_check: bool = False,
    story_partition: bool = False,
    story_case_keys: dict[str, str] | None = None,
    coverage_subjects: dict[str, tuple[str, str]] | None = None,
    coverage_citations: dict[str, tuple[str, str]] | None = None,
    coverage_case_names: dict[str, str] | None = None,
    coverage_references: dict[str, dict[str, tuple[str, str]]] | None = None,
    retry_invalid_response: bool = True,
    split_on_truncation: bool = False,
    repair_review_citations: bool = False,
    repair_quote_at_claimed_field: bool = False,
    storage: ArtifactStorage | None = None,
    resume_coverage: bool = False,
    cached_only: bool = False,
    field_index: ReviewFieldIndex | None = None,
    evidence_scope: ReviewEvidenceScope | None = None,
    review_rows: dict[str, set[int]] | None = None,
    thinking_level: Literal["low", "medium", "high"] | None = None,
    allow_standard_passage_review: bool = False,
    citation_paths: set[str] | None = None,
    propose_scenarios: bool = False,
    require_rule_tests: bool = False,
    retained_inventory: dict[str, CoverageCheck] | None = None,
) -> AIResult:
    """Run one complete evidence comparison and identify repairable item findings."""
    started = perf_counter()
    source_items = None
    if isinstance(output, ContextPackageOutput):
        # Inventory is a checklist, never part of the citable package.
        source_items = output.source_inventory
        output = output.model_copy(update={"source_inventory": []})
    compact_story = (
        parallel_story_check
        and require_candidate_quotes
        and not request.recovery
        and not (review_rows or field_index or coverage_subjects or evidence_scope)
        and not include_generation_contract
        and review_instruction is not None
        and isinstance(output, RequirementsBaselineOutput)
        and len(output.requirements) >= 3
    )
    candidate, locations = _review_candidate(
        request,
        output,
        field_index,
        review_rows,
        require_candidate_quotes,
        story_case_keys if story_partition else None,
        story_partition,
        compact_story=compact_story,
    )
    inventory = (
        source_need_inventory(request.sources, source_inventory=source_items)
        if require_candidate_quotes and enforce_source_inventory
        else {}
    )
    requirements = isinstance(output, RequirementsBaselineOutput)
    catalog = (
        type(output).__name__ == "DataSourceCatalog"
        and require_candidate_quotes
        and repair_review_citations
    )
    gate_inventory = inventory
    # A reviewer cannot restore missing IDs. Repair the full plan first,
    # then require semantic coverage of every ID on the corrected candidate.
    full_plan = type(output).__name__ == "StoryPlan" and not review_rows
    if requirements or isinstance(output, ContextPackageOutput) or full_plan:
        check_source_inventory(output, candidate, inventory)
        gate_inventory = {}
    required_ids = (set(inventory) | (required_coverage_ids or set())) - set(
        coverage_subjects or ()
    )
    inventory_fields = None
    _exclude_retained_inventory(output, inventory, required_ids, retained_inventory)
    if inventory and isinstance(output, ContextPackageOutput):
        request, inventory_fields = _context_inventory_references(
            request, output, inventory, required_ids
        )
    compact = _compact_review_enabled(
        output,
        coverage_subjects,
        required_ids,
        coverage_citations,
        field_index,
        evidence_scope,
        require_candidate_quotes,
        review_instruction,
        enforce_source_inventory,
    )
    field_refs = _review_fields(
        output,
        candidate,
        locations,
        field_index,
        evidence_scope,
        required_coverage_ids,
        automatic=not (compact or coverage_citations or coverage_references),
    )

    def reference_index(
        refs: dict[str, str],
    ) -> tuple[tuple[AIMessage, ...], tuple[str, ...]]:
        """Format the available candidate references for the reviewer."""
        return _reference_messages(
            refs,
            output,
            field_index=field_index,
            evidence_scope=evidence_scope,
        )

    owners = (
        _field_owners(locations)
        if field_refs or requirements or isinstance(output, TestCaseBaselineOutput)
        else {}
    )
    context_statements = _context_anchors(output, owners)
    # Compact verdicts need a complete index. Focused checks retain their
    # own contract and an inventory must still prove every required ID.
    complete_context_index = (
        isinstance(output, ContextPackageOutput)
        and context_statements is not None
        and len(context_statements) >= 16
        and set(context_statements) == set(field_refs.values())
        and not (coverage_subjects or field_index or review_rows)
        and review_instruction is not None
        and require_candidate_quotes
    )
    indexed = complete_context_index and not required_ids and citation_paths is None
    inline_checklist = (
        complete_context_index
        and bool(required_ids)
        and (citation_paths is not None or (bool(inventory) and not request.recovery))
        and not include_generation_contract
    )
    indexed_inventory = _use_indexed_inventory(
        inline_checklist, citation_paths, inventory, retained_inventory
    )
    (
        review_sources,
        visible_candidate,
        line_matches,
        mostly_verbatim,
        inline_checklist,
        indexed_inventory,
    ) = _prepare_indexed_review_sources(
        output,
        request,
        candidate,
        field_refs,
        indexed,
        inline_checklist,
        indexed_inventory,
        citation_paths,
        required_ids,
    )
    line_refs = {row.ref for row in line_matches.values()}
    visible_refs = {
        key: path for key, path in field_refs.items() if key not in line_refs
    }
    # Passage reviews carry the proof key beside each synthesized statement.
    # Other schemas still need the explicit path index and quote instructions.
    # Large local reviews already have the full story with stable row positions.
    # Use its own pointers once the field list would repeat dozens of paths.
    # A correction can use the same stable coordinates as a complete baseline.
    local_story, story_pointers = _story_pointer_flags(
        output,
        request,
        candidate,
        field_refs,
        requirements,
        enforce_source_inventory,
        review_instruction,
        include_generation_contract,
        require_candidate_quotes,
        review_rows,
        story_partition,
        compact_story,
        parallel_story_check,
        field_index,
        coverage_subjects,
        evidence_scope,
    )
    if story_pointers and story_case_keys:
        field_index = _worksheet_index(candidate, story_case_keys)
        field_refs = field_index.references
    if citation_paths is not None:
        # Keep the full candidate and validation index for contradictions.
        # Only advertise handles capable of proving the requested edits.
        visible_refs = {
            key: path for key, path in visible_refs.items() if path in citation_paths
        }
    prompt = _review_prompt(
        output,
        review_instruction,
        require_candidate_quotes
        and not (compact or line_matches or story_pointers or indexed_inventory),
        focus,
    )
    if inline_checklist:
        prompt += "\n\n" + render_prompt(
            "context/context_package_service_messages",
            "indexed_inventory" if indexed_inventory else "inventory_passages",
        )
    propose_scenarios = propose_scenarios and local_story and story_pointers
    if require_rule_tests and local_story and story_pointers:
        # Ask for executable proof up front. A later rule edit can change
        # other examples, so it reopens the same checks in that review.
        required_ids.update(
            f"TEST_{i}"
            for i in range(len(output.requirements[0].implementation_details))
        )
    story_keys = None
    if story_pointers:
        reference_messages, story_keys = _story_references(locations, field_index)
        reference_ids = story_keys
        # Source coverage alone cannot expose incompatible outcomes in two
        # different stories. Ask for an independently bound challenge per owner.
        if enforce_source_inventory and not story_partition:
            required_ids.update(
                item.requirement_id
                for i, item in enumerate(output.requirements)
                if not review_rows or i in review_rows["requirements"]
            )
        prompt += "\n\n" + _story_pointer_prompt(
            local_story,
            parallel_story_check,
            story_partition,
            require_rule_tests=require_rule_tests and local_story,
            propose_scenarios=propose_scenarios,
        )
    elif line_matches or inline_checklist:
        reference_messages, reference_ids = (), tuple(visible_refs)
    else:
        reference_messages, reference_ids = reference_index(visible_refs)
    review_message = _candidate_review_message(
        prompt, request.system_instruction, include_generation_contract, focus
    )
    review_request = replace(
        request,
        system_instruction=prompt,
        thinking_level=thinking_level or gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        messages=(
            *(message for message in request.messages if message.role == "user"),
            *reference_messages,
            AIMessage(role="user", text=review_message),
        ),
        sources=(
            *review_sources,
            *(
                (
                    AISource(
                        artifact_id=candidate_contract_id(type(output)),
                        display_name="candidate-contract.json",
                        category="candidate_contract",
                        media_type="application/json",
                        content=_candidate_contract(type(output)),
                    ),
                )
                if review_instruction is None
                else ()
            ),
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, visible_candidate),
                display_name="candidate-for-review.json",
                category="candidate_for_review",
                media_type="application/json",
                content=visible_candidate,
            ),
        ),
        response_schema=(StoryScenarioReview if propose_scenarios else IndexedReview)
        if story_pointers
        else ArtifactQualityReview,
        # Screen labels belong in explanations. This single-field candidate
        # has exactly one evidence location, including on citation retries.
        coverage_location="/html"
        if type(output).__name__ == "PrototypeApplication"
        and require_candidate_quotes
        and not field_refs
        else None,
        # Hash all published route and story keys independently of the wire limit.
        candidate_reference_ids=reference_ids if story_pointers or field_index else (),
        candidate_reference_pattern=None,
        prompt_version=request.prompt_version
        if review_instruction is not None
        else (
            ARTIFACT_REVIEW_VERSION
            + ("-independent" if not include_generation_contract else "")
        ),
    )
    review_request = _coverage_request(
        review_request,
        output,
        locations,
        owners,
        required_ids,
        require_candidate_quotes=require_candidate_quotes,
        review_rows=review_rows,
        coverage_subjects=coverage_subjects,
        compact=compact,
        repair_quote_at_claimed_field=repair_quote_at_claimed_field,
    )
    review_request = _indexed_context_request(
        review_request, indexed_inventory, indexed, bool(line_matches)
    )
    review_request = _compact_revision_review(
        review_request, retained_inventory, indexed_inventory, field_refs
    )
    # Only reduce effort when the projection proves at least 90% of the rows.
    # Keep the configured level for retries and explicit high-effort reviews.
    full_review_request = review_request
    if (
        allow_standard_passage_review
        and mostly_verbatim
        and review_request.thinking_level == "medium"
        and gemini_config.GEMINI_THINKING_LEVEL == "low"
    ):
        review_request = replace(review_request, thinking_level="low")
    review_key = ""
    equivalent_key = None
    source_prefixes = set()
    cached = None
    if storage is not None:
        # Include local validation rules even when they render the same model
        # prompt. A changed route or decision must invalidate pending rows too.
        contract = dict(
            contract="artifact-review-v4",
            candidate_schema=_schema_contract(type(output)),
            quotes=require_candidate_quotes,
            inventory=enforce_source_inventory,
            required_ids=sorted(required_ids),
            subjects=coverage_subjects,
            citations=coverage_citations,
            references=coverage_references,
            case_names=coverage_case_names,
            repair_quote=repair_quote_at_claimed_field,
            field_paths=field_refs if field_index else None,
            eligible={key: sorted(paths) for key, paths in field_index.eligible.items()}
            if field_index
            else None,
        )
        review_key, equivalent_key, source_prefixes, cached = await _read_review_record(
            storage,
            review_request,
            provider,
            contract,
            allow_equivalent=bool(required_ids or coverage_subjects)
            and not propose_scenarios,
        )
    # A generated enum repeats the exact field index or case bindings already
    # hashed above. Apply it only to model requests so an existing pending
    # review is still found and fully revalidated when the grammar limit changes.
    if coverage_references:
        reference_ids = assertion_choices(coverage_references, coverage_citations or {})
    review_request, full_review_request = bind_reference_choices(
        review_request,
        full_review_request,
        reference_ids,
        story=requirements,
    )
    original_messages = review_request.messages
    citation_messages = original_messages
    review_results = []
    diagnostics = {"candidate_type": type(output).__name__, "attempts": []}
    partial_review = None
    failed_indices: set[int] = set()
    missing_ids: set[str] = set()
    resumed_gaps = None
    patch_key = review_key + ".pending"
    patch_ids = (
        required_ids | set(coverage_subjects or ()) | set(coverage_citations or ())
    )
    grouped = _GroupedFlowClaims(field_index)
    retrying_citation = False
    unresolved_checks: tuple[AIMessage, ...] = ()
    scoped_fields: dict[str, str] = {}
    pending_exists = False
    html_review = type(output).__name__ == "PrototypeApplication"
    repair_quote = (
        html_review or repair_quote_at_claimed_field or context_statements is not None
    )

    patch_index = None
    citations: _CitationScope

    def patch_request(indices: set[int], fields: dict[str, str]) -> AIRequest:
        """Request replacement verdicts for the affected coverage rows."""
        assert partial_review is not None
        affected_ids = missing_ids | {
            match[1]
            for index in indices
            if (match := COVERAGE_ID.match(partial_review.coverage[index].evidence))
        }
        bindings = _parent_rule_bindings(context_statements, missing_ids) | {
            key: value
            for key, value in (coverage_subjects or {}).items()
            if key in affected_ids
        }
        bindings.update(
            {
                key: {
                    "path": path,
                    "case_body": body,
                    "references": (coverage_references or {}).get(key, {}),
                }
                for key, (path, body) in (coverage_citations or {}).items()
                if key in affected_ids
            }
        )
        # A bad executable citation needs only the failing case bodies. Missing
        # verdicts and unbound rows still require the complete review evidence.
        case_only = (
            bool(indices)
            and not missing_ids
            and len(affected_ids) == len(indices)
            and affected_ids <= (coverage_citations or {}).keys()
            and all(partial_review.coverage[i].status == "covered" for i in indices)
        )
        reasons = {
            issue["coverage_index"]: {"rejection_reason": issue["reason"]}
            for issue in validation.issues
            if "reason" in issue
        }
        rows = json.dumps(
            [
                {
                    "coverage_index": i,
                    **reasons.get(i, {}),
                    **partial_review.coverage[i].model_dump(
                        exclude_none=True,
                        exclude={
                            "candidate_reference",
                            "candidate_location",
                            "candidate_quote",
                        }
                        if fields and patch_index
                        else None,
                    ),
                }
                for i in sorted(indices)
            ],
            ensure_ascii=False,
        )
        sources = full_review_request.sources
        patch_reference_ids = () if story_pointers else reference_ids
        citation_only = False
        if case_only:
            patch_reference_ids = assertion_choices(
                coverage_references or {}, affected_ids
            )
            messages = (
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "executable_citation_patch",
                        rows=rows,
                        bindings=json.dumps(bindings, ensure_ascii=False),
                    ),
                ),
            )
        elif scoped := grouped.patch(request, indices, missing_ids, locations):
            sources, messages, keys = scoped
            patch_reference_ids = tuple(keys)
        elif fields and patch_index:
            # Scoped corrections ask for complete keys, even after a grouped review.
            message, patch_reference_ids = patch_index.citation_message(
                output,
                partial_review,
                indices,
                fields,
                rows,
                context_rules=context_statements is not None and field_index is None,
            )
            messages = (message,)
            if story_partition and not story_case_keys:
                # The previous explanation may itself contain the invalid
                # reference. Recheck against the approved obligation instead.
                evidence = [
                    line
                    for source in review_sources
                    if isinstance(source.content, str)
                    for line in source.content.splitlines()
                    if any(f"[{key}]" in line for key in affected_ids)
                ]
                if evidence:
                    messages = (
                        AIMessage("user", "\n".join(evidence)),
                        *messages,
                    )
        elif fields:
            scoped_refs = {
                key: path
                for key, path in field_refs.items()
                if repair_quote and path in fields
            }
            patch_references, patch_reference_ids = reference_index(scoped_refs)
            messages = (
                *patch_references,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "exact_field_citation_patch"
                        if repair_quote
                        else "citation_patch_fields",
                        fields=json.dumps(fields, ensure_ascii=False),
                        rows=rows,
                    ),
                ),
            )
        else:
            patch_references = reference_messages
            if catalog:
                patch_references += (
                    AIMessage("user", review_message),
                    AIMessage(
                        "user",
                        render_prompt("shared/artifact_review_messages", "sources"),
                    ),
                )
            if (
                evidence_scope
                and not missing_ids
                and affected_ids
                and affected_ids <= required_ids
                and all(
                    partial_review.coverage[i].status == "covered"
                    and COVERAGE_ID.match(partial_review.coverage[i].evidence)
                    for i in indices
                )
            ):
                citation_only = True
                sources = evidence_scope.patch_sources(affected_ids)
                patch_references, patch_reference_ids = reference_index(
                    {
                        ref: path
                        for ref, path in field_refs.items()
                        if any(
                            evidence_scope.permits(key, path) for key in affected_ids
                        )
                    }
                )
                patch_references += (
                    AIMessage("user", evidence_scope.patch_guidance(affected_ids)),
                )
            messages = (
                *(message for message in request.messages if message.role == "user"),
                *patch_references,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "review_coverage_patch",
                        rows=rows,
                        ids=json.dumps(sorted(missing_ids), separators=(",", ":")),
                        bindings=json.dumps(
                            bindings, ensure_ascii=False, separators=(",", ":")
                        ),
                    ),
                ),
            )
        return replace(
            full_review_request,
            system_instruction=render_prompt(
                "shared/quality_review_messages",
                "citation_patch_instruction"
                if fields or case_only
                else "coverage_patch_instruction",
            ),
            recovery=True,
            sources=() if fields or case_only else sources,
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL
            if (fields or case_only or citation_only) and not retrying_citation
            else full_review_request.thinking_level,
            response_schema=ReviewCoveragePatch,
            **reference_choices(patch_reference_ids, story=requirements),
            messages=(*unresolved_checks, *messages),
        )

    parallel_patches: list[tuple[set[int], dict[str, str], AIRequest]] = []

    def coverage_patch_request() -> AIRequest:
        """Choose the supported citation repair format for the current review."""
        nonlocal scoped_fields, patch_index, citations
        # Index repair routes only after a rejected row. The ordinary path
        # (including a cache hit) has no use for this second index.
        assert partial_review is not None
        failed = [partial_review.coverage[i] for i in sorted(failed_indices)]
        patch_index = _case_patch_index(
            output,
            field_index,
            field_refs,
            required_ids,
            locations,
            owners,
            failed,
            context_statements,
            inventory_fields,
            local_story=local_story,
        )
        if story_partition and story_pointers and not patch_index and not missing_ids:
            patch_index = _partition_patch_index(locations, owners, failed)
        citations = _CitationScope(
            candidate_type=type(output).__name__,
            locations=locations,
            field_refs=field_refs,
            owners=owners,
            patch_index=patch_index,
            repair_quote=repair_quote,
            context_statements=context_statements,
            coverage_citations=coverage_citations,
        )

        parallel_patches.clear()
        if evidence_scope or catalog:
            # A disputed classification can need another source entirely.
            # Keep the full catalog while requesting only the affected verdicts.
            return patch_request(failed_indices, {})
        width = min(3, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)
        if (
            not html_review
            and width > 1
            and len(failed_indices) > 8
            and not missing_ids
            and not (patch_index and (review_instruction or context_statements))
        ):
            # Disjoint corrections can share one frozen verdict. Never split
            # missing decisions or resend the whole source bundle per batch.
            size = max(8, (len(failed_indices) + width - 1) // width)
            for group in batched(sorted(failed_indices), size, strict=False):
                indices = set(group)
                fields = citations.fields(partial_review, indices, missing_ids)
                if not fields:
                    parallel_patches.clear()
                    break
                parallel_patches.append(
                    (indices, fields, patch_request(indices, fields))
                )
            if parallel_patches:
                scoped_fields = {
                    k: v for _, fields, _ in parallel_patches for k, v in fields.items()
                }
                return parallel_patches[0][2]
        scoped_fields = citations.fields(partial_review, failed_indices, missing_ids)
        logger.info(
            "Review repair scope candidate=%s rows=%d missing=%d fields=%d mode=%s",
            type(output).__name__,
            len(failed_indices),
            len(missing_ids),
            len(scoped_fields),
            "fields" if scoped_fields else "missing" if missing_ids else "unbound",
        )
        return patch_request(failed_indices, scoped_fields)

    async def save_pending(review: ArtifactQualityReview, indices: set[int]) -> None:
        """Save validated rows before retrying invalid or missing citations."""
        nonlocal pending_exists
        if storage is not None:
            await save_json(
                storage,
                patch_key,
                {
                    "review": review.model_dump(mode="json"),
                    "failed_indices": sorted(indices),
                    "missing_ids": sorted(missing_ids),
                },
            )
            pending_exists = True

    async def correct_batches() -> ArtifactQualityReview:
        """Repair independent citation groups and merge the returned verdicts."""
        nonlocal partial_review, failed_indices
        assert partial_review is not None
        remaining = failed_indices.copy()
        merged = partial_review
        failure = None
        # Apply disjoint rows in completion order through one writer. A process
        # interruption while one reply is slow must not lose the other replies.
        tasks = {
            asyncio.create_task(_send_review(provider, request, indices)): (
                indices,
                fields,
            )
            for indices, fields, request in parallel_patches
        }
        try:
            async for task in asyncio.as_completed(tasks):
                indices, fields = tasks[task]
                try:
                    response = task.result()
                    review_results.append(response)
                    before = merged
                    merged = _apply_coverage_patch(
                        merged,
                        citations.read_patch(response.output, fields, indices),
                        indices,
                        set(),
                        fields,
                        candidate_type=type(output).__name__,
                        repair_quote=repair_quote,
                        reselect=patch_index is not None,
                        allow_partial=True,
                    )
                except (ProviderUnavailableError, ValidationError) as exc:
                    # Keep valid sibling patches even if another reply was
                    # malformed. A transport error takes precedence on exit.
                    if failure is None or (
                        isinstance(exc, ProviderUnavailableError)
                        and exc.error_code != "provider_invalid_response"
                    ):
                        failure = exc
                    continue
                outstanding = len(remaining)
                for index in indices:
                    row = merged.coverage[index]
                    if row == before.coverage[index]:
                        continue
                    if row.status != "covered" or _quote_location(
                        candidate_pointer(
                            row.candidate_location, type(output).__name__
                        ),
                        row.candidate_quote or "",
                        locations,
                        context_statements,
                    ):
                        remaining.remove(index)
                # This is only a pending review. Normal ownership, route and
                # business checks run on the whole result, also after resume.
                if remaining and len(remaining) < outstanding:
                    await save_pending(merged, remaining)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        if failure is not None:
            if remaining != failed_indices:
                partial_review, failed_indices = merged, remaining
            raise failure
        return merged

    can_patch = repair_review_citations or resume_coverage
    if cached_only and cached is None:
        # A prior candidate may establish a repair scope only from a completed
        # review under today's exact contract. Never spend a call on stale work.
        raise InvalidReviewResponseError()
    if can_patch and storage is not None and cached is None:
        cached = await _pending_review(storage, patch_key)
        pending_exists = cached is not None

    def incomplete_review() -> InvalidReviewResponseError:
        """Return the bounded review error with the collected citation diagnostics."""
        error = InvalidReviewResponseError(diagnostics=diagnostics)
        error.usage = tuple(review_results)
        if resumed_gaps == (failed_indices, missing_ids):
            # Preserve the draft, but stop automatic retries after a resumed
            # review exhausts its budget without resolving any of its gaps.
            error.recoverable_response = False
        return error

    last_patch: tuple[AIRequest, ...] = ()
    # Checking an interrupted review locally consumes no provider attempt.
    for attempt in range(-1 if pending_exists else 0, 3):
        if attempt > 0 and partial_review is None and mostly_verbatim:
            review_request = replace(
                review_request, thinking_level=full_review_request.thinking_level
            )
        if partial_review is not None:
            # An exact replay cannot add feedback, escalate reasoning or narrow
            # evidence. Keep the accepted rows and stop a stalled correction.
            patches = tuple(r for _, _, r in parallel_patches) or (review_request,)
            if patches == last_patch:
                error = incomplete_review()
                error.recoverable_response = False
                raise error
            last_patch = patches
        try:
            if partial_review is not None and parallel_patches:
                review = await correct_batches()
                result = review_results[-1]
            elif cached is not None:
                payload, cached = cached, None
                result = AIResult(
                    output=StoryScenarioReview.model_validate(payload)
                    if propose_scenarios and "gaps" in payload
                    else payload,
                    provider="reviewed-cache",
                    model=review_request.model,
                    input_token_count=0,
                    output_token_count=0,
                    cached_input_token_count=0,
                    latency_ms=0,
                    response_hash=hashlib.sha256(
                        json.dumps(payload, sort_keys=True).encode()
                    ).hexdigest(),
                )
            else:
                outgoing = replace(
                    review_request, recovery=review_request.recovery or attempt > 0
                )
                if (
                    type(output).__name__ == "DataFlowDesign"
                    and outgoing.thinking_level == "high"
                    and not outgoing.recovery
                    and outgoing.timeout_seconds is None
                    and outgoing.first_frame_retry is None
                ):
                    # Bind the final scoped candidate and evidence to this review.
                    # Citation repairs below have their own inputs and effort.
                    outgoing = replace(
                        outgoing,
                        first_frame_retry=FirstFrameRetry(outgoing.sources, "medium"),
                    )
                result = await _send_review(provider, outgoing, failed_indices)
            if partial_review is None:
                review_results.append(result)
                review = _expand_review(
                    result,
                    line_matches,
                    visible_refs,
                    coverage_subjects,
                    story_keys=story_keys,
                    partition_ids=required_ids if story_partition else None,
                )
            elif not parallel_patches:
                review_results.append(result)
                patch = citations.read_patch(
                    result.output, scoped_fields, failed_indices
                )
                if (
                    scoped_fields
                    and context_statements is not None
                    and patch_index
                    and field_index is None
                    and not patch.corrections
                    and not patch.missing_coverage
                    and attempt < 2
                ):
                    # The labelled rule alone could not establish a detail.
                    # Keep the original rows pending and reopen the full evidence.
                    scoped_fields = {}
                    review_request = patch_request(failed_indices, scoped_fields)
                    citation_messages = review_request.messages
                    continue
                review = _apply_coverage_patch(
                    partial_review,
                    patch,
                    failed_indices,
                    missing_ids,
                    scoped_fields,
                    candidate_type=type(output).__name__,
                    repair_quote=repair_quote,
                    reselect=patch_index is not None,
                    # A mixed patch may return only some of the requested rows.
                    # The complete validation below recomputes every remaining gap.
                    allow_partial=not missing_ids
                    or (
                        resume_coverage
                        and not (coverage_subjects or coverage_citations)
                    ),
                )
        except (ProviderUnavailableError, ValidationError) as exc:
            if cached_only:
                raise InvalidReviewResponseError() from exc
            if not retry_invalid_response or not _can_retry_review(
                exc,
                # Never discard an existing partial citation repair.
                split_on_truncation=split_on_truncation
                and attempt == 0
                and partial_review is None,
            ):
                raise
            detail, diagnostic = _review_response_diagnostic(
                exc,
                review_request,
                attempt,
                html=html_review and partial_review is None,
                partition=story_partition,
                required_count=len(required_ids),
                worksheet=bool(story_case_keys),
                patch=partial_review is not None,
            )
            _record_review_diagnostic(diagnostics, diagnostic)
            if attempt == 2:
                raise incomplete_review() from exc
            if partial_review is not None:
                # A malformed patch needs its schema feedback and the same
                # fields. Escalate reasoning without reattaching every document.
                retrying_citation = True
                if scoped_fields:
                    # Keep the successful batches and restrict the retry to its route.
                    parallel_patches.clear()
                    scoped_fields = citations.fields(
                        partial_review, failed_indices, missing_ids
                    )
                    review_request = patch_request(failed_indices, scoped_fields)
                    citation_messages = review_request.messages
                review_request = replace(
                    review_request,
                    thinking_level=full_review_request.thinking_level,
                    messages=(
                        *citation_messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "shared/quality_review_messages",
                                "retry_review_coverage_patch",
                                issues=detail[:1500] or exc.message,
                            ),
                        ),
                    ),
                )
            elif detail:
                review_request = replace(
                    review_request,
                    messages=(
                        *citation_messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "shared/quality_review_messages",
                                "repair_review_schema",
                                issues=detail[:1500],
                            ),
                        ),
                    ),
                )
            continue
        if not (
            require_candidate_quotes
            or required_ids
            or coverage_subjects
            or coverage_citations
        ):
            break
        review, pending_review = grouped.preflight(
            review,
            can_patch,
            set(coverage_subjects or ()) | set(coverage_citations or ()),
        )
        if story_pointers:
            # Coverage checks normalize escaped field paths. Normalize their
            # paired findings too so a single gap cannot create two repairs.
            for finding in review.findings:
                finding.location = candidate_pointer(
                    finding.location, type(output).__name__
                )
            if review_rows and any(
                (path := _story_pointer(gap.location)) != gap.location
                and path not in locations
                for gap in review.findings
            ):
                raise InvalidReviewResponseError()
        validation = _CoverageValidation()
        validation.bind_rows(
            review,
            type(output).__name__,
            field_refs,
            subjects=coverage_subjects or {},
            citations=coverage_citations or {},
            references=coverage_references or {},
            case_names=coverage_case_names or {},
        )
        missing_anchors: set[str] = set()
        if require_candidate_quotes:
            row_owners = _review_owners(
                review.coverage,
                owners,
                field_refs,
                context_statements,
                mapping_locations=locations
                if type(output).__name__ == "MappingFeasibilityDesign"
                else None,
                repair_review_citations=repair_review_citations,
                missing_anchors=missing_anchors,
            )
            for index, check in enumerate(review.coverage):
                validation.check_field(
                    check,
                    index,
                    output=output,
                    required_ids=required_ids,
                    field_refs=field_refs,
                    locations=locations,
                    owners=row_owners,
                    context_statements=context_statements,
                    repair_review_citations=repair_review_citations,
                    field_index=field_index or inventory_fields,
                    evidence_scope=evidence_scope,
                    source_ids=inventory.keys() if requirements else None,
                    local_story=local_story,
                )
            if catalog:
                validation.check_catalog(review, required_ids, locations)
        missing_review_ids = sorted(
            (patch_ids - validation.by_subject.keys())
            | missing_anchors
            | grouped.requested
        )
        incomplete_index = indexed and validation.missing_statements(review, field_refs)
        if not validation.invalid and not missing_review_ids:
            break
        if cached_only or not retry_invalid_response:
            raise InvalidReviewResponseError()
        if can_patch and (
            blocked := validation.blocking_review(
                review, html_review=html_review, missing_ids=missing_review_ids
            )
        ):
            _require_review_pass(
                blocked,
                output,
                candidate,
                gate_inventory,
                required_ids,
                bind_coverage_subjects=False,
                usage=tuple(review_results),
                locations=locations or None,
            )
        patchable = (
            can_patch
            and not validation.duplicate_bound_subject
            and not incomplete_index
        )
        if attempt < 0:
            resumed_gaps = (validation.invalid_indices.copy(), set(missing_review_ids))
        else:
            diagnostic = {
                "attempt": attempt + 1,
                "issues": validation.issues[:40],
                "missing_required_ids": missing_review_ids[:40],
                "coverage_count": len(review.coverage),
            }
            _record_review_diagnostic(
                diagnostics,
                diagnostic,
                grouped_recheck=attempt == 0
                and not validation.invalid
                and grouped.requested == set(missing_review_ids),
                retrying_citation=patchable
                and attempt == 0
                and not missing_review_ids
                and bool(validation.issues)
                and all(
                    issue["code"] == "candidate_reference_mismatch"
                    for issue in validation.issues
                ),
            )
        if patchable:
            stalled = (
                partial_review is not None
                and validation.invalid_indices == failed_indices
                and missing_ids == set(missing_review_ids)
            )
            if (
                stalled
                and html_review
                and all(
                    review.coverage[i] == partial_review.coverage[i]
                    for i in validation.invalid_indices
                )
            ):
                # The same rejected citations would recreate the same request.
                # Keep the checkpoint for a manual retry after a reviewer change.
                error = incomplete_review()
                error.recoverable_response = False
                raise error
            retrying_citation = partial_review is not None
            partial_review = review
            failed_indices = validation.invalid_indices
            missing_ids = set(missing_review_ids)
            await save_pending(pending_review, failed_indices)
            if attempt == 2:
                error = incomplete_review()
                if stalled:
                    error.recoverable_response = False
                raise error
            unresolved_checks = (
                _unresolved_checks(validation, missing_ids) if stalled else ()
            )
            review_request = coverage_patch_request()
            citation_messages = review_request.messages
            continue
        partial_review = None
        scoped_fields = {}
        parallel_patches.clear()
        if attempt == 2:
            raise incomplete_review()
        review_request = replace(
            full_review_request,
            messages=(
                *original_messages,
                AIMessage(role="assistant", text=review.model_dump_json()),
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages",
                        "correct_the_review_not_the_candidate",
                        optional_detail=(
                            render_prompt(
                                "shared/quality_review_messages", "optional_detail_when"
                            )
                            if require_candidate_quotes
                            else ""
                        ),
                        dumps_invalid=json.dumps(validation.invalid),
                        dumps_missing_review_ids=json.dumps(missing_review_ids),
                    )
                    + (
                        "\n\n"
                        + render_prompt(
                            "shared/quality_review_messages",
                            "scoped_citation_repair",
                            citations=json.dumps(
                                validation.citation_repairs, ensure_ascii=False
                            ),
                        )
                        if validation.citation_repairs
                        else ""
                    ),
                ),
            ),
        )
        citation_messages = review_request.messages
    if storage is not None:
        if result.provider != "reviewed-cache" or pending_exists or equivalent_key:
            # A single local verdict can also carry a proposed scenario patch.
            # Replay the original typed response through the same gate. Merged
            # citation repairs only have a complete expanded review.
            saved = (
                result.output
                if propose_scenarios
                and len(review_results) == 1
                and isinstance(result.output, StoryScenarioReview)
                else review
            )
            await save_json(
                storage, review_key, _review_record(full_review_request, saved)
            )
        if pending_exists:
            with suppress(DomainError, OSError):
                await storage.delete(patch_key)
    _require_review_pass(
        review,
        output,
        candidate,
        gate_inventory,
        required_ids,
        bind_coverage_subjects=field_index is not None,
        coverage_subjects=coverage_subjects,
        usage=tuple(review_results),
        locations=locations or None,
    )
    await _publish_equivalent_review(
        storage, equivalent_key, result.provider, source_prefixes, review
    )
    review = _restore_retained_inventory(review, retained_inventory)
    return replace(
        result,
        output=review,
        # A merged review has its own identity, independent of which
        # concurrent patch returned last.
        response_hash=hashlib.sha256(review.model_dump_json().encode()).hexdigest(),
        input_token_count=reported_total(
            item.input_token_count for item in review_results
        ),
        output_token_count=reported_total(
            item.output_token_count for item in review_results
        ),
        cached_input_token_count=reported_total(
            item.cached_input_token_count for item in review_results
        ),
        latency_ms=round((perf_counter() - started) * 1000),
    )


def case_gap_owner(check: CoverageCheck) -> str | None:
    """Identify an extra, baseline-wide proof by its explicit requirement owner."""
    if check.status != "missing" or check.candidate_location != "/cases":
        return None
    owners = set(re.findall(r"\bREQ-\d{3,}\b", check.evidence))
    if len(owners) != 1:
        return None
    owner = owners.pop()
    if set(re.findall(r"\bREQ-\d{3,}\b", check.explanation)) - {owner}:
        return None
    return owner


def _reported_case_gap(
    check: CoverageCheck, findings: list[ReviewFinding], output: BaseModel
) -> bool:
    """A failed scenario already travels with its case's blocking correction."""
    if check.status == "covered" or not isinstance(output, TestCaseBaselineOutput):
        return False
    subject = COVERAGE_ID.match(check.evidence)
    key = _item_key(check.candidate_location, output)
    if not subject or not key or not key.startswith("TC-"):
        return False
    if not any(c.case_id == key and subject[1] in c.scenario_ids for c in output.cases):
        return False
    return any(
        f.item_key == key and _item_key(f.location, output) == key and _blocks_review(f)
        for f in findings
    )


def _case_gap_finding(
    check: CoverageCheck, findings: list[ReviewFinding]
) -> ReviewFinding | None:
    """Pair supplemental coverage with a single blocking finding on the same rule."""
    owner = case_gap_owner(check)
    if not owner:
        return None
    anchors = set(re.findall(r"\b(?:MAP-\d{3,}|BR-\d+)\b", check.evidence))
    if not anchors:
        return None
    matches = [
        finding
        for finding in findings
        if finding.item_key == owner
        and _blocks_review(finding)
        and anchors <= set(re.findall(r"\b(?:MAP-\d{3,}|BR-\d+)\b", finding.evidence))
    ]
    return matches[0] if len(matches) == 1 else None


def _architecture_repair_sources(
    output: BaseModel, check: CoverageCheck, findings: list[ReviewFinding]
) -> list[str] | None:
    """Carry explicit source scope across a duplicate, never the severity or verdict."""
    if type(output).__name__ != "ArchitectureView" or not re.fullmatch(
        r"ARCH-(AI|INFRASTRUCTURE)-(NODE|EDGE)-\d{3,}", check.evidence
    ):
        return None
    matches = [
        f
        for f in findings
        if f.item_key == check.evidence and f.location == check.candidate_location
    ]
    if len(matches) != 1:
        return None
    finding = matches[0]
    if finding.confidence != "high" or finding.issue != check.explanation:
        return None
    return finding.repair_source_ids


def _bind_control_finding(
    review: ArtifactQualityReview, subjects: dict[str, tuple[str, str]]
) -> CoverageCheck | None:
    """Keep the reviewer's evidence on a single failed, host-assigned control."""
    if len(review.findings) != 1 or any(
        d.status != "consistent" for d in review.decision_checks
    ):
        return None
    finding = review.findings[0]
    if finding.confidence != "high" or finding.repair_source_ids is None:
        return None
    failed = [row for row in review.coverage if row.status != "covered"]
    if len(failed) != 1 or failed[0].status != "unsupported":
        return None
    check = failed[0]
    if finding.item_key != check.evidence or not re.fullmatch(
        r"ARCH-(?:AI|INFRASTRUCTURE)-CONTROL-\d{3,}", check.evidence
    ):
        return None
    subject = subjects.get(check.evidence)
    if (
        not subject
        or not re.fullmatch(r"/views/\d+/controls/\d+", subject[0])
        or _candidate_pointer(check.candidate_location) != subject[0]
        or _candidate_pointer(finding.location) != subject[0]
    ):
        return None
    # An unsupported verdict blocks the draft even when the written finding
    # calls it minor. Preserve both explanations, including their source IDs.
    check.candidate_location = subject[0]
    review.findings[0] = finding.model_copy(
        update={
            "location": subject[0],
            "severity": "material" if finding.severity == "minor" else finding.severity,
        }
    )
    return check


def _require_review_pass(
    review: ArtifactQualityReview,
    output: BaseModel,
    candidate: str,
    inventory: dict[str, str],
    required_ids: set[str],
    *,
    bind_coverage_subjects: bool,
    coverage_subjects: dict[str, tuple[str, str]] | None = None,
    usage: tuple[AIResult, ...] = (),
    locations: dict[str, object] | None = None,
) -> None:
    """Turn validated review rows into actionable findings and enforce the gate."""
    if isinstance(output, RequirementsBaselineOutput):
        _normalize_story_gaps(review, output, locations)
    review.findings.extend(_missing_source_needs(output, candidate, inventory))
    paired: list[tuple[ReviewFinding, CoverageCheck]] = []
    explicit = (
        review.findings.copy() if isinstance(output, TestCaseBaselineOutput) else []
    )
    control = (
        _bind_control_finding(review, coverage_subjects)
        if type(output).__name__ == "ArchitectureDesign" and coverage_subjects
        else None
    )
    for check in review.coverage:
        if check is control:
            continue
        if _reported_case_gap(check, explicit, output):
            # _group_item_findings includes failed coverage for this exact case.
            continue
        if explicit and (finding := _case_gap_finding(check, explicit)):
            # Keep the row attached to its blocking finding, including its full
            # explanation. It needs no second synthesized repair instruction.
            paired.append((finding, check))
            continue
        if check.status != "covered" and not _has_finding(
            review.findings, check.candidate_location, check.explanation, check.evidence
        ):
            # Shared steps cannot identify the failed route. Use the explicit
            # coverage subject only when it belongs to this review request.
            subject = (
                COVERAGE_ID.match(check.evidence) if bind_coverage_subjects else None
            )
            review.findings.append(
                ReviewFinding(
                    item_key=(
                        subject[1]
                        if subject and subject[1] in required_ids
                        else _item_key(check.candidate_location, output)
                    ),
                    location=check.candidate_location,
                    issue=check.explanation,
                    evidence=check.evidence,
                    correction=check.coverage_correction,
                    repair_source_ids=_architecture_repair_sources(
                        output, check, review.findings
                    ),
                    severity="material",
                    confidence="high",
                )
            )
    for check in review.decision_checks:
        if check.status != "consistent" and not _has_finding(
            review.findings,
            check.candidate_location,
            check.explanation,
            check.pending_decision,
        ):
            review.findings.append(
                ReviewFinding(
                    item_key=_item_key(check.candidate_location, output),
                    location=check.candidate_location,
                    issue=check.explanation,
                    evidence=check.pending_decision,
                    correction=check.decision_correction,
                    severity="material",
                    confidence="high",
                )
            )
    blocking_findings = [
        finding for finding in review.findings if _blocks_review(finding)
    ]
    if blocking_findings:
        blocking_review = review.model_copy(update={"findings": blocking_findings})
        error = QualityReviewError(blocking_review)
        error.rejected_candidate_hash = hashlib.sha256(
            output.model_dump_json().encode()
        ).hexdigest()
        error.usage = usage
        error.item_reviews = _group_item_findings(blocking_review, output, paired)
        raise error


_ITEM_KEY = re.compile(r"\b(?:REQ|TC)-[0-9]{3,}\b")


def _blocks_review(finding: ReviewFinding) -> bool:
    """Check whether severity and confidence require rejecting a candidate."""
    return finding.severity in {"blocker", "material"} and finding.confidence in {
        "high",
        "medium",
    }


def _has_finding(
    findings: list[ReviewFinding], location: str, issue: str, evidence: str
) -> bool:
    """Keep one blocking copy when the reviewer repeated the same finding."""
    return any(
        _blocks_review(finding)
        and _candidate_pointer(finding.location) == _candidate_pointer(location)
        and " ".join(finding.issue.split()) == " ".join(issue.split())
        and " ".join(finding.evidence.split()) == " ".join(evidence.split())
        for finding in findings
    )


def _item_key(location: str, output: BaseModel) -> str | None:
    """Resolve a repair key only when it identifies one known requirement."""
    if pointer := re.match(
        r"^/(requirements|cases)/([0-9]{1,6})(?:/|$)", _candidate_pointer(location)
    ):
        kind, position = pointer.groups()
        index = int(position)
        if kind == "requirements" and isinstance(output, RequirementsBaselineOutput):
            return (
                output.requirements[index].requirement_id
                if index < len(output.requirements)
                else None
            )
        if (
            kind == "cases"
            and isinstance(output, TestCaseBaselineOutput)
            and index < len(output.cases)
        ):
            return output.cases[index].case_id
        return None
    matches = set(_ITEM_KEY.findall(location))
    if len(matches) != 1:
        return None
    (value,) = matches
    if isinstance(output, RequirementsBaselineOutput):
        valid = {item.requirement_id for item in output.requirements}
        return value if value in valid else None
    if isinstance(output, TestCaseBaselineOutput):
        valid = {key for case in output.cases for key in case.requirement_ids}
        if value in valid:
            return value
        case = next((case for case in output.cases if case.case_id == value), None)
        if case is not None:
            return case.case_id
    return None


class StoryOwnershipConflict(ScopedRepairReview):
    """Keep conflicting claims together until the owning stories can be reviewed."""

    owners: tuple[str, ...]


def _isolate_story_conflicts(
    groups: dict[str, ScopedRepairReview],
    conflicts: list[set[str]],
    output: RequirementsBaselineOutput,
) -> dict[str, ScopedRepairReview]:
    """Protect ambiguous fields while letting unrelated stories use local repairs."""
    # A single cross-story edit needs an exact primary owner and location.
    if not groups.keys() - set().union(*conflicts) and any(
        _item_key(f.location, output) != key or f.item_key != key
        for key, group in groups.items()
        for f in group.findings
    ):
        return {}
    # Each connected set has a single writer. Independent sets can run together.
    while conflicts:
        connected = conflicts.pop()
        while any(connected & pair for pair in conflicts):
            for pair in conflicts.copy():
                if connected & pair:
                    connected.update(pair)
                    conflicts.remove(pair)
        owners = tuple(
            row.requirement_id
            for row in output.requirements
            if row.requirement_id in connected
        )
        related = [groups.pop(owner) for owner in owners if owner in groups]
        groups[owners[0]] = StoryOwnershipConflict(
            owners=owners,
            findings=[row for part in related for row in part.findings],
            coverage=[row for part in related for row in part.coverage],
            decision_checks=[row for part in related for row in part.decision_checks],
        )
    return groups


def _group_item_findings(
    review: ArtifactQualityReview,
    output: BaseModel,
    paired: list[tuple[ReviewFinding, CoverageCheck]],
) -> dict[str, ScopedRepairReview]:
    """Group local repairs and isolate conflicting owners from independent work."""
    if not isinstance(output, (RequirementsBaselineOutput, TestCaseBaselineOutput)):
        return {}
    if isinstance(output, RequirementsBaselineOutput):
        ids = {story.requirement_id for story in output.requirements}
        if len(ids) != len(output.requirements):
            return {}
    grouped: dict[str, list[ReviewFinding]] = {}
    conflicts: list[set[str]] = []
    locations = None
    for finding in review.findings:
        location_key = _item_key(finding.location, output)
        item_key = _item_key(finding.item_key or "", output)
        if isinstance(output, RequirementsBaselineOutput):
            if re.search(r"(?<!\w)[PDGWT]\d", finding.location):
                return {}
            if (
                location_key
                and finding.item_key is not None
                and finding.item_key != location_key
            ):
                if locations is None:
                    locations = _candidate_locations(output.model_dump())
                if item_key != finding.item_key or finding.location not in locations:
                    return {}
                conflicts.append({item_key, location_key})
            # A correction may name a second story even when the primary
            # location is sound. Reconcile those owners in the same snapshot.
            if item_key or location_key:
                primary = item_key or location_key
                for path in re.findall(
                    r"(?<![\w/])/?requirements/[\w/-]*",
                    finding.correction.replace(r"\/", "/"),
                ):
                    other = _item_key(path, output)
                    if other and other != primary:
                        conflicts.append({primary, other})
        if (
            isinstance(output, TestCaseBaselineOutput)
            and location_key
            and location_key.startswith("TC-")
        ):
            if item_key and item_key.startswith("TC-") and item_key != location_key:
                return {}
            if (
                item_key
                and item_key.startswith("REQ-")
                and not any(
                    case.case_id == location_key and item_key in case.requirement_ids
                    for case in output.cases
                )
            ):
                return {}
            key = location_key
        else:
            key = item_key or location_key
        if key is None:
            return {}
        grouped.setdefault(key, []).append(finding)
    groups = {
        key: ScopedRepairReview(
            coverage=[
                check
                for check in review.coverage
                if _item_key(check.candidate_location, output) == key
                and (
                    not isinstance(output, TestCaseBaselineOutput)
                    or check.status != "covered"
                )
            ]
            + [row for finding, row in paired if finding in findings],
            decision_checks=[
                check
                for check in review.decision_checks
                if _item_key(check.candidate_location, output) == key
            ],
            findings=findings,
        )
        for key, findings in grouped.items()
    }
    if conflicts and isinstance(output, RequirementsBaselineOutput):
        return _isolate_story_conflicts(groups, conflicts, output)
    return groups
