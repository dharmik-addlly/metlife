"""Assemble independent screen drafts under one reviewed navigation contract.

Only split screens with verified independent behavior. The connected writer
handles shared state and the complete application still needs browser review.
"""

import re
from dataclasses import replace
from html import escape

from pydantic import Field, ValidationError

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import repair_groups
from core.v1.services.prototype.controls import assemble_controls, status_guidance
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeModel,
    PrototypePlan,
)
from core.v1.services.prototype.screen_review import screen_evidence
from core.v1.services.prototype.validation import PreviewDocument, validate_navigation
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError


class ScreenModule(PrototypeModel):
    """One local implementation. The host owns its container and navigation."""

    screen_id: str
    markup: str = Field(min_length=1)
    script: str = Field(min_length=1)
    styles: str = Field(
        default="",
        description="Optional domain-specific CSS variable overrides and screen styles "
        "(no <style> tags, @import, or external url()).",
    )


def _check_owners(plan: PrototypePlan) -> list[str]:
    """Keep only tests with one unambiguous owner after an optional menu click."""
    owners = []
    entry = plan.journeys[0].screen_ids[0]
    for check in plan.browser_checks:
        first, *rest = check.steps
        menu = re.fullmatch(r'button\[data-screen-target="(SCR-\d+)"\]', first.selector)
        owner = menu[1] if menu and first.action == "click" else entry
        steps = rest if menu else check.steps
        if not steps or any(
            not step.selector.startswith(f'[data-screen-id="{owner}"] ')
            or "," in step.selector
            or step.action == "idle_seconds"
            for step in steps
        ):
            return []
        owners.append(owner)
    return owners


def _eligible(plan: PrototypePlan) -> list[str]:
    """An explicit plan decision is necessary but insufficient to split the work."""
    if (
        not plan.independent_screens
        or not 2 <= len(plan.screens) <= gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        or not plan.journeys
        or not plan.browser_checks
        or plan.open_decisions
        or plan.criterion_coverage
        or any(c.disposition != "screens" for c in plan.coverage)
        or len({s.title.casefold() for s in plan.screens}) != len(plan.screens)
    ):
        return []
    entry = plan.journeys[0].screen_ids[0]
    role = plan.journeys[0].actor
    ids = {s.screen_id for s in plan.screens}
    if any(j.actor != role or j.screen_ids[0] != entry for j in plan.journeys):
        return []
    seen = set()
    targets = set()
    labels = {s.screen_id: s.title for s in plan.screens}
    for screen in plan.screens:
        if (
            screen.roles != [role]
            or screen.open_decisions
            or "denied" in screen.states
            or any("password" in f.name.casefold() for f in screen.fields)
            or any(
                a.target_screen_id
                and (
                    not a.shared_navigation or a.label != labels.get(a.target_screen_id)
                )
                for a in screen.interactions
            )
        ):
            return []
        local = {
            *screen.requirement_ids,
            *screen.task_ids,
            *(field.data_reference.casefold() for field in screen.fields),
        }
        if local & seen:
            return []
        seen.update(local)
        targets.update(
            a.target_screen_id for a in screen.interactions if a.target_screen_id
        )
    owners = _check_owners(plan)
    return owners if set(owners) == ids and targets == ids else []


def _assemble(
    plan: PrototypePlan, modules: list[ScreenModule]
) -> PrototypeApplication | None:
    """Join only local fragments. The full candidate still goes through all gates."""
    sections = []
    scripts = []
    links = []
    styles = []
    entry = plan.journeys[0].screen_ids[0]
    for screen, module in zip(plan.screens, modules, strict=True):
        key = screen.screen_id
        if module.screen_id != key or re.search(r"</?script\b", module.script, re.I):
            return None
        parser = PreviewDocument()
        parser.feed(module.markup)
        parser.close()
        if (
            parser.issues
            or parser.screen_ids
            or parser.targets
            or parser.tags
            & {"html", "head", "body", "script", "style", "title", "meta"}
            or "<!--aiae:" in module.markup
        ):
            return None
        title = escape(screen.title)
        hidden = "" if key == entry else " hidden"
        links.append(
            f'<button class="btn" type="button" data-screen-target="{key}">'
            f"{title}</button>"
        )
        sections.append(
            f'<section class="card" data-screen-id="{key}"{hidden}>'
            f'<h1 tabindex="-1">{title}</h1>{module.markup}</section>'
        )
        scripts.append(
            f"<script>((root) => {{\n{module.script}\n}})"
            f"(document.querySelector('[data-screen-id=\"{key}\"]'))</script>"
        )
        if module.styles and not re.search(
            r"</?style\b|@import\b|url\s*\(\s*['\"]?\s*(?!data:)",
            module.styles,
            re.I,
        ):
            styles.append(module.styles.strip())
    theme_css = f"<style>{chr(10).join(styles)}</style>" if styles else ""
    icons = (
        "<!--aiae:status-icons-->" if any(s.system_status for s in plan.screens) else ""
    )
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(plan.title)}</title><!--aiae:layout--><!--aiae:shell-->{theme_css}</head>
<body>{icons}<main class="app-shell">
<nav class="top-bar" data-primary-nav aria-label="Sections">
<strong class="product-name"><!--aiae:brand--><bdi>{escape(plan.title)}</bdi></strong>
{"".join(links)}</nav>{"".join(sections)}</main><!--aiae:errors--><!--aiae:runtime-->
<script>(() => {{
  const links = document.querySelectorAll('nav[data-primary-nav] button');
  const runtime = previewRuntime({{
    create: () => new Set(Array.from(links, link => link.dataset.screenTarget)),
    canVisit: (destinations, id) => destinations.has(id),
    render() {{}}
  }});
  links.forEach(link => {{
    link.addEventListener('click', () => runtime.navigate(link.dataset.screenTarget));
  }});
}})()</script>{"".join(scripts)}</body></html>"""
    app = assemble_controls(PrototypeApplication(html=html))
    validate_navigation(app, plan, defer_rendered_navigation=True)
    return app


async def draft_independent_screens(
    provider: AIProvider,
    request: AIRequest,
    storage: ArtifactStorage | None,
    scope: str,
    usage: list[AIResult],
    designs: tuple[AISource, ...],
) -> PrototypeApplication | None:
    """Return a candidate or let the caller run its ordinary connected writer."""
    if request.recovery or agent_run_config.AIAE_AGENT_TOKEN_LIMIT is not None:
        return None
    plans = [s for s in request.sources if s.category == "prototype_screen_plan"]
    if len(plans) != 1:
        return None
    try:
        plan = PrototypePlan.model_validate_json(plans[0].content)
        owners = _eligible(plan)
        if not owners:
            return None
        instruction = render_prompt(
            "interactive_prototype/drafting_messages", "independent_screen"
        )
        requests = []
        for screen in plan.screens:
            targets = set(screen.requirement_ids)
            scoped = screen_evidence(request, targets, designs)
            local = plan.model_copy(
                update={
                    "screens": [screen],
                    "coverage": [
                        c for c in plan.coverage if c.requirement_id in targets
                    ],
                    "journeys": [
                        j for j in plan.journeys if screen.screen_id in j.screen_ids
                    ],
                    "browser_checks": [
                        c
                        for c, owner in zip(plan.browser_checks, owners, strict=True)
                        if owner == screen.screen_id
                    ],
                }
            )
            sources = tuple(
                replace(
                    s,
                    content=local.model_dump_json(exclude_defaults=True),
                    cacheable=False,
                )
                if s.category == "prototype_screen_plan"
                else s
                for s in scoped.sources
            )
            requests.append(
                replace(
                    scoped,
                    sources=sources,
                    response_schema=ScreenModule,
                    system_instruction=instruction
                    + ("\n\n" + status_guidance() if screen.system_status else ""),
                    prompt_version=request.prompt_version + "-screen-v1",
                )
            )
        results = await repair_groups(
            provider, requests, storage, request_digest(request, provider, scope=scope)
        )
        usage.extend(results)
        return _assemble(plan, [ScreenModule.model_validate(r.output) for r in results])
    except ValidationError, ValueError:
        return None
    except ProviderUnavailableError as error:
        if error.error_code != "provider_invalid_response":
            raise
        return None
