"""Assemble optional native controls before saving or checking a generated preview.

Only explicit slots may select the fixed control scripts shipped with AIAE.
"""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from core.v1.services.prototype.schemas import PrototypeApplication

_SLOT = re.compile(r"<!--\s*aiae:(table|errors|decision|layout)\s*-->")


@lru_cache(maxsize=4)
def _script(name: str) -> str:
    """Load only the controls explicitly selected from the fixed allowlist."""
    return Path(__file__).with_name(f"control-{name}.js").read_text(encoding="utf-8")


def label_support(html: str) -> str:
    """Use one label policy for standalone documents and sandboxed previews."""
    if 'data-aiae-control="labels"' in html or not re.search(
        r"<label\b(?![^>]*\bfor\s*=)[^>]*>", html, re.I
    ):
        return ""
    return f'<script data-aiae-control="labels">{_script("labels")}</script>'


def refresh_decision_control(html: str) -> str:
    """Upgrade only the exact previous bundled helper in a resumed draft."""

    def upgrade(match: re.Match[str]) -> str:
        digest = hashlib.sha256(match[1].encode()).hexdigest()
        if digest != "a55fe1c15b3e975a97b04ce207f894f660c5c6753d0d8947238705713ce4b6a4":
            return match[0]
        return f'<script data-aiae-control="decision">{_script("decision")}</script>'

    return re.sub(
        r'<script data-aiae-control="decision">(.*?)</script>',
        upgrade,
        html,
        flags=re.DOTALL,
    )


def assemble_controls(application: PrototypeApplication) -> PrototypeApplication:
    """Inline selected helpers once. All later edits operate on the actual HTML."""
    included: set[str] = set()

    def embed(match: re.Match[str]) -> str:
        """Substitute only the first occurrence of each allowed control."""
        name = match[1]
        if name in included:
            return ""
        included.add(name)
        if name == "layout":
            css = (
                Path(__file__)
                .with_name("control-layout.css")
                .read_text(encoding="utf-8")
            )
            style = f'<style data-aiae-control="layout">{css}</style>'
            return style + label_support(application.html)
        return f'<script data-aiae-control="{name}">{_script(name)}</script>'

    html = _SLOT.sub(embed, application.html)
    return application.model_copy(update={"html": html}) if included else application
