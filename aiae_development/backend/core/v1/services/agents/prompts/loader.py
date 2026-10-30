"""Load fixed, agent-owned Markdown prompts from the application package.

The loader maps an approved prompt name to a Markdown file beside this module, validates
that it contains content and caches successful reads. Unknown names, missing files and
empty files fail closed.
"""

from enum import StrEnum
from functools import cache
from pathlib import Path

_PROMPT_DIRECTORY = Path(__file__).parent


class AgentPromptName(StrEnum):
    """Prompts available to governed AIAE agents."""

    CLARIFICATION = "clarification_agent"
    UNDERSTANDING = "understanding_agent"
    CONTEXT_PACKAGE = "context_package_agent"
    CONTEXT_CHAT = "context_chat_agent"
    REQUIREMENTS = "requirements_agent"
    TEST_CASES = "test_cases_agent"
    CODE_PLAN = "code_plan_agent"
    CODE_CODING = "code_coding_agent"
    CODE_BUILD = "code_build_agent"
    CODE_REPAIR = "code_repair_agent"
    CODE_REVIEW = "code_review_agent"


@cache
def load_agent_prompt(name: AgentPromptName | str) -> str:
    """Return one validated prompt without accepting arbitrary file paths."""

    try:
        prompt_name = AgentPromptName(name)
    except ValueError as error:
        raise ValueError(f"Unknown agent prompt: {name!r}.") from error
    if not isinstance(name, AgentPromptName):
        return load_agent_prompt(prompt_name)

    prompt_path = _PROMPT_DIRECTORY / f"{prompt_name.value}.md"
    try:
        content = prompt_path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise RuntimeError(
            f"The {prompt_name.value} prompt could not be loaded."
        ) from error
    if not content:
        raise RuntimeError(f"The {prompt_name.value} prompt is empty.")
    return content
