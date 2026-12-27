"""Assemble optional native controls before saving or checking a generated preview.

Only explicit slots may select the fixed control scripts shipped with AIAE.
"""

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
