"""Load the fixed Markdown prompts owned by AIAE agents.

Callers use this package interface to select and load an approved agent prompt. Prompt
names are fixed by an enum so arbitrary paths or unregistered prompt files cannot be
loaded.
"""

from core.v1.services.agents.prompts.loader import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)

__all__ = ["AgentPromptName", "load_agent_prompt", "render_prompt"]
