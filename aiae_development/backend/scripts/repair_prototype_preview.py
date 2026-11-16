"""Apply browser review feedback to selected screens of a local, unapproved preview.

The repair uses the same Markdown prompt, structured screen schema, validation and
semantic review as production. It preserves the inventory and all unaffected screens.
"""

import argparse
import asyncio
import json
import time
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.preview import render_preview
from core.v1.services.prototype.schemas import PrototypeBundle, PrototypeScreen
from core.v1.services.prototype.validation import invalid, validate_screen


async def main() -> None:
    """Repair selected screen documents and export the same unapproved baseline."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--feedback", type=Path, required=True)
    parser.add_argument("--screen", action="append", required=True)
    args = parser.parse_args()
    bundle = PrototypeBundle.model_validate_json(
        (args.directory / "prototype.json").read_text()
    )
    if bundle.application is not None:
        parser.error(
            "Use preview_prototype --previous prototype.json --feedback FILE "
            "to revise a connected application."
        )
    known = {item.screen_id for item in bundle.plan.screens}
    if not set(args.screen) <= known:
        parser.error("Repair targets must belong to the saved inventory.")
    provider = GeminiAIProvider(gemini_config)
    usage = []
    started = time.perf_counter()
    try:
        for index, screen in enumerate(bundle.screens):
            if screen.screen_id not in args.screen:
                continue
            request = AIRequest(
                system_instruction=load_agent_prompt(AgentPromptName.PROTOTYPE),
                messages=(
                    AIMessage(
                        role="user",
                        text=(
                            f"Repair ONLY {screen.screen_id}. Preserve its requirement "
                            "coverage, exact screen ID and navigation. Inventory:\n"
                            + bundle.plan.model_dump_json()
                            + "\nBrowser review feedback:\n"
                            + args.feedback.read_text()
                        ),
                    ),
                ),
                sources=(
                    AISource(
                        artifact_id=bundle.inputs[0].artifact_id,
                        display_name=args.requirements.name,
                        category="requirement_baseline",
                        media_type="text/markdown",
                        content=args.requirements.read_text(),
                    ),
                    AISource(
                        artifact_id=uuid5(NAMESPACE_URL, screen.html),
                        display_name=screen.screen_id + ".html",
                        category="prior_screen",
                        media_type="text/html",
                        content=screen.html,
                    ),
                ),
                response_schema=PrototypeScreen,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
                max_output_tokens=None,
                thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
            )

            def check(
                value: PrototypeScreen, expected_id: str = screen.screen_id
            ) -> None:
                """Reject repair output for any screen other than the requested one."""
                if value.screen_id != expected_id:
                    invalid("Return the exact requested screen ID.")
                validate_screen(value, bundle.plan)

            bundle.screens[index] = await reviewed_draft(
                provider,
                request,
                check,
                "Review only the repaired screen against its inventory and browser "
                "feedback. All seven preview states need distinct visible content. "
                "Never invent sample people, execution outcomes or approvals.",
                usage,
                None,
            )
    finally:
        await provider.aclose()
    (args.directory / "prototype.json").write_text(bundle.model_dump_json(indent=2))
    (args.directory / "index.html").write_text(
        render_preview(
            bundle,
            notice="Earlier requirements regression preview · unapproved · "
            "data-design inputs pending",
        )
    )
    report_path = args.directory / "generation-report.json"
    report = json.loads(report_path.read_text())
    report["browser_repaired_screens"] = args.screen
    report["repair_prompt_version"] = gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION
    report["repair_seconds"] = round(time.perf_counter() - started, 2)
    report["repair_input_tokens"] = sum(item.input_token_count or 0 for item in usage)
    report["repair_output_tokens"] = sum(item.output_token_count or 0 for item in usage)
    report_path.write_text(json.dumps(report, indent=2))
    print("Repaired screens:", ", ".join(args.screen))


if __name__ == "__main__":
    asyncio.run(main())
