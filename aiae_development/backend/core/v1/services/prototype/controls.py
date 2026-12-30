"""Assemble optional native controls before saving or checking a generated preview.

Only explicit slots may select the fixed control scripts shipped with AIAE.
"""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from core.v1.services.prototype.schemas import PrototypeApplication

_SCRIPT_NAMES = ("table", "errors", "decision", "intake", "runtime")
_SLOT = re.compile(
    r"<!--\s*aiae:(" + "|".join((*_SCRIPT_NAMES, "layout", "shell")) + r")\s*-->"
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


def compact_controls(html: str) -> str:
    """Keep repair anchors for custom code and abbreviate only exact host assets."""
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


def refresh_decision_control(html: str) -> str:
    """Upgrade only the exact previous bundled helper in a resumed draft."""

    def upgrade(match: re.Match[str]) -> str:
        """Replace only a recognized release of the bundled decision helper."""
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
    included = {
        name
        for name in _SCRIPT_NAMES
        if f'data-aiae-control="{name}"' in application.html
    }

    def embed(match: re.Match[str]) -> str:
        """Substitute only the first occurrence of each allowed control."""
        name = match[1]
        if name in included:
            return ""
        included.add(name)
        if name in {"layout", "shell"}:
            labels = label_support(application.html) if name == "layout" else ""
            return _style(name) + labels
        return f'<script data-aiae-control="{name}">{_script(name)}</script>'

    html = _SLOT.sub(embed, application.html)
    return application.model_copy(update={"html": html}) if included else application
