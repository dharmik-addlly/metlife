"""Assemble optional native controls before saving or checking a generated preview.

Only explicit slots may select the fixed control scripts shipped with AIAE.
"""

import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan

_SCRIPT_NAMES = ("table", "errors", "decision", "intake", "runtime")
_CONTROLS = (*_SCRIPT_NAMES, "layout", "shell", "status-icons", "brand")
_SLOT = re.compile(r"<!--\s*aiae:(" + "|".join(_CONTROLS) + r")\s*-->")


def status_guidance() -> str:
    """Share the same optional design rules across connected and local writers."""
    return render_prompt(
        "interactive_prototype/drafting_messages", "system_status_design"
    )


def application_instruction(plan: PrototypePlan, prior_html: str = "") -> str:
    """Select helper documentation from the reviewed screens and existing UI."""
    instruction = load_agent_prompt(AgentPromptName.PROTOTYPE_APPLICATION)
    if any(screen.system_status for screen in plan.screens):
        instruction += "\n\n" + status_guidance()
    controls = {"runtime"}
    capabilities: set[str] = set()
    if prior_html:
        controls.update(_SLOT.findall(compact_controls(prior_html)))
    plan_text = " ".join(
        [plan.title, plan.design_guidance]
        + [f"{j.goal} {j.success_signal}" for j in plan.journeys]
    )
    for screen in plan.screens:
        if screen.fields or "invalid" in screen.states:
            controls.add("errors")
        if "empty" in screen.states:
            controls.add("table")
        actions = " ".join(
            [screen.title, screen.purpose]
            + [f"{f.label} {f.data_reference}" for f in screen.fields]
            + [f"{action.label} {action.behavior}" for action in screen.interactions]
        )
        plan_text += " " + actions
        if re.search(
            r"\b(table|grid|rows?|lists?|queues?|reports?|dashboard)\b", actions, re.I
        ):
            controls.add("table")
        if re.search(
            r"\b(confirm\w*|delet\w*|remov\w*|reject\w*|approv\w*|destructive|dialog)\b",
            actions,
            re.I,
        ):
            controls.add("decision")
        if re.search(
            r"\b(intake|import\w*|duplicat\w*|conflict\w*|withdraw\w*|repeat\w*|dedup\w*)\b",
            actions,
            re.I,
        ):
            controls.add("intake")
            capabilities.add("intake-rules")
    if re.search(
        r"\b(xlsx|excel|workbook|spreadsheet|csv|upload\w*|import\w*)\b",
        plan_text,
        re.I,
    ):
        capabilities.add("file-import")
    if re.search(
        r"\b(intake|duplicat\w*|conflict\w*|withdraw\w*|repeat\w*|dedup\w*|reconcil\w*)\b",
        plan_text,
        re.I,
    ):
        capabilities.add("intake-rules")
    if re.search(
        r"\b(i18n|locale|language\w*|translat\w*|bilingual|multilingual)\b",
        plan_text,
        re.I,
    ):
        capabilities.add("i18n")
    # Filter optional capability blocks before filtering native control API docs.
    cap_marker = "## Conditional capabilities"
    if cap_marker in instruction:
        before_cap, _, cap_rest = instruction.partition(cap_marker)
        cap_body, _, after_cap = cap_rest.partition("## One standalone application")
        if cap_body and after_cap:
            kept = []
            for block in re.split(r"(?m)(?=^### )", cap_body):
                heading = re.match(r"^###\s+([a-z0-9-]+)\b", block.strip())
                if not heading or heading[1] in capabilities:
                    kept.append(block)
            instruction = (
                before_cap + "".join(kept) + "## One standalone application" + after_cap
            )
    # The shared behavior and safety rules are outside the optional API reference.
    start, _, rest = instruction.partition("## Optional native controls")
    reference, _, end = rest.partition("## Before returning")
    if not reference or not end:
        return instruction
    blocks = re.split(r"(?m)(?=^- `<!--aiae:)", reference)
    selected = [blocks[0]]
    for block in blocks[1:]:
        slot = _SLOT.search(block)
        if not slot or slot[1] in controls:
            selected.append(block)
    return (
        start
        + "## Optional native controls"
        + "".join(selected)
        + "## Before returning"
        + end
    )


@lru_cache(maxsize=len(_SCRIPT_NAMES) + 1)
def _script(name: str) -> str:
    """Load only the controls explicitly selected from the fixed allowlist."""
    return Path(__file__).with_name(f"control-{name}.js").read_text(encoding="utf-8")


@lru_cache(maxsize=2)
def _style(name: str) -> str:
    """Inline a fixed stylesheet for an explicit slot in the generated head."""
    css = Path(__file__).with_name(f"control-{name}.css").read_text(encoding="utf-8")
    return f'<style data-aiae-control="{name}">{css}</style>'


@lru_cache(maxsize=1)
def brand_mark() -> str:
    """Embed the workspace mark as an isolated image in the offline preview."""
    svg = Path(__file__).with_name("metlife-logo.svg").read_bytes()
    source = base64.b64encode(svg).decode("ascii")
    return (
        '<img data-aiae-control="brand" alt="MetLife" width="34" height="36" '
        'style="height:clamp(24px,var(--brand-height,28px),44px);width:auto;'
        'flex:none;vertical-align:middle;object-fit:contain" '
        f'src="data:image/svg+xml;base64,{source}">'
    )


@lru_cache(maxsize=1)
def _status_icons() -> str:
    """Keep the licensed Heroicons symbols local to the offline document."""
    return (
        Path(__file__)
        .with_name("control-status-icons.svg")
        .read_text(encoding="utf-8")
        .strip()
    )


def compact_controls(html: str) -> str:
    """Keep repair anchors for custom code and abbreviate only exact host assets."""
    if 'data-aiae-control="brand"' in html:
        html = html.replace(brand_mark(), "<!--aiae:brand-->")
    if 'data-aiae-control="status-icons"' in html:
        html = html.replace(_status_icons(), "<!--aiae:status-icons-->")
    for name in ("layout", "shell"):
        if f'data-aiae-control="{name}"' in html:
            html = html.replace(_style(name), f"<!--aiae:{name}-->")
    for name in _SCRIPT_NAMES:
        tag = f'<script data-aiae-control="{name}">'
        if tag in html:
            html = html.replace(f"{tag}{_script(name)}</script>", f"<!--aiae:{name}-->")
    return html


def label_support(html: str) -> str:
    """Use one label policy for standalone documents and sandboxed previews."""
    if 'data-aiae-control="labels"' in html or not re.search(
        r"<label\b(?![^>]*\bfor\s*=)[^>]*>", html, re.I
    ):
        return ""
    return f'<script data-aiae-control="labels">{_script("labels")}</script>'


def refresh_preview_controls(html: str) -> str:
    """Upgrade exact previous host scripts in a resumed, unpublished draft."""
    previous = {
        "decision": "a55fe1c15b3e975a97b04ce207f894f660c5c6753d0d8947238705713ce4b6a4",
        "runtime": "c76786d2dc6337b61326625f8fbe62625af8cd46f09ec8aedf492f78ff7697d3",
    }

    def upgrade(match: re.Match[str]) -> str:
        """Keep custom scripts intact even when they carry a host attribute."""
        name = match[1]
        if hashlib.sha256(match[2].encode()).hexdigest() != previous[name]:
            return match[0]
        return f'<script data-aiae-control="{name}">{_script(name)}</script>'

    return re.sub(
        r'<script data-aiae-control="(decision|runtime)">(.*?)</script>',
        upgrade,
        html,
        flags=re.DOTALL,
    )


def assemble_controls(application: PrototypeApplication) -> PrototypeApplication:
    """Inline selected helpers once. All later edits operate on the actual HTML."""
    included = {
        name for name in _CONTROLS if f'data-aiae-control="{name}"' in application.html
    }

    def embed(match: re.Match[str]) -> str:
        """Substitute only the first occurrence of each allowed control."""
        name = match[1]
        if name in included:
            return ""
        included.add(name)
        if name == "brand":
            return brand_mark()
        if name == "status-icons":
            return _status_icons()
        if name in {"layout", "shell"}:
            labels = label_support(application.html) if name == "layout" else ""
            return _style(name) + labels
        return f'<script data-aiae-control="{name}">{_script(name)}</script>'

    html = _SLOT.sub(embed, application.html)
    return application.model_copy(update={"html": html}) if included else application
