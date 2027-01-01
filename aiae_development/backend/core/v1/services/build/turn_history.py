"""Append-only multi-turn coding history with watermark compaction.

Keeps system instructions, stable sources, and initial task framing byte-identical
across turns so provider implicit prefix caching stays warm even on models that
reject explicit cachedContents. Preserves opaque thought signatures on recent
assistant turns and summarizes older turns deterministically at a 75% watermark.
"""

import json
from dataclasses import dataclass, field

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.context.prompt_budget import estimate_tokens

_DEFAULT_WATERMARK_RATIO = 0.75
_DEFAULT_KEEP_RECENT = 4
_MAX_SUMMARY_ITEMS = 12


@dataclass(frozen=True, slots=True)
class TurnPair:
    """One completed assistant action and its paired host tool observation."""

    sequence: int
    assistant: AIMessage
    observation: AIMessage
    edited_paths: tuple[str, ...] = ()
    passed_commands: tuple[int, ...] = ()
    failing_commands: tuple[int, ...] = ()
    error_note: str = ""

    def byte_size(self) -> int:
        """Estimate serialized UTF-8 footprint of this turn pair."""
        return len(self.assistant.text.encode("utf-8")) + len(
            self.observation.text.encode("utf-8")
        )


def summarize_assistant_turn(
    decision: str,
    rationale: str,
    *,
    commands: list[int] | tuple[int, ...] = (),
    reads_count: int = 0,
    searches_count: int = 0,
    edited: bool = False,
) -> str:
    """Encode a compact deterministic record of what the assistant requested."""
    payload: dict[str, object] = {"decision": decision}
    if edited:
        payload["edited"] = True
    if reads_count:
        payload["reads"] = reads_count
    if searches_count:
        payload["searches"] = searches_count
    if commands:
        payload["commands"] = list(commands)
    if rationale:
        payload["note"] = rationale[:200]
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


@dataclass
class AppendOnlyTurnHistory:
    """Maintain a frozen prefix plus append-only turns compacted at a watermark."""

    prefix_messages: tuple[AIMessage, ...]
    watermark_ratio: float = _DEFAULT_WATERMARK_RATIO
    keep_recent: int = _DEFAULT_KEEP_RECENT
    turns: list[TurnPair] = field(default_factory=list)
    compacted_summary: str = ""
    compacted_turns: int = 0
    compaction_count: int = 0

    def append(
        self,
        *,
        sequence: int,
        assistant_text: str,
        observation_text: str,
        reasoning_parts: tuple[tuple[str | None, bytes | None], ...] = (),
        edited_paths: tuple[str, ...] = (),
        passed_commands: tuple[int, ...] = (),
        failing_commands: tuple[int, ...] = (),
        error_note: str = "",
    ) -> None:
        """Append one completed turn pair without mutating earlier prefix bytes."""
        self.turns.append(
            TurnPair(
                sequence=sequence,
                assistant=AIMessage(
                    role="assistant",
                    text=assistant_text,
                    reasoning_parts=reasoning_parts,
                ),
                observation=AIMessage(role="user", text=observation_text),
                edited_paths=edited_paths,
                passed_commands=passed_commands,
                failing_commands=failing_commands,
                error_note=error_note[:240],
            )
        )

    def _compact_oldest(self, count: int) -> None:
        """Fold the oldest turn pairs into a deterministic checkpoint digest."""
        retired = self.turns[:count]
        self.turns = self.turns[count:]
        edited: list[str] = []
        passed: set[int] = set()
        failed: set[int] = set()
        errors: list[str] = []
        for pair in retired:
            for path in pair.edited_paths:
                if path not in edited:
                    edited.append(path)
            passed.update(pair.passed_commands)
            failed.update(pair.failing_commands)
            if pair.error_note and pair.error_note not in errors:
                errors.append(pair.error_note)
        failed.difference_update(passed)
        start_seq = retired[0].sequence + 1
        end_seq = retired[-1].sequence + 1
        parts = [f"turns={start_seq}-{end_seq}"]
        if edited:
            parts.append("edited=" + ",".join(edited[:_MAX_SUMMARY_ITEMS]))
        if passed:
            parts.append("passed_checks=" + ",".join(str(i) for i in sorted(passed)))
        if failed:
            parts.append("failing_checks=" + ",".join(str(i) for i in sorted(failed)))
        if errors:
            parts.append("errors=" + " | ".join(errors[-3:]))
        line = "[compacted " + "; ".join(parts) + "]"
        self.compacted_summary = (
            f"{self.compacted_summary}\n{line}".strip()
            if self.compacted_summary
            else line
        )
        # Keep the rolled summary compact even across very long 40+ turn builds.
        if len(self.compacted_summary) > 2_400:
            self.compacted_summary = (
                "[earlier turns omitted]\n" + self.compacted_summary[-2_300:]
            )
        self.compacted_turns += len(retired)
        self.compaction_count += 1

    def maybe_compact(
        self,
        *,
        fixed_bytes: int,
        context_tokens: int,
        output_reserve_tokens: int,
        pending_user_bytes: int = 0,
        bytes_per_token: float = 3.2,
    ) -> bool:
        """Compact oldest turns once total input reaches the watermark ratio."""
        usable_tokens = max(1, context_tokens - output_reserve_tokens)
        watermark_tokens = int(usable_tokens * self.watermark_ratio)
        compacted = False
        while len(self.turns) > self.keep_recent:
            current_bytes = (
                fixed_bytes
                + pending_user_bytes
                + len(self.compacted_summary.encode("utf-8"))
                + sum(pair.byte_size() for pair in self.turns)
            )
            estimated = estimate_tokens(current_bytes, bytes_per_token=bytes_per_token)
            if estimated < watermark_tokens:
                break
            batch = max(1, len(self.turns) - self.keep_recent)
            self._compact_oldest(min(batch, max(1, len(self.turns) // 2)))
            compacted = True
        return compacted

    def render_messages(self, current_user_message: AIMessage) -> tuple[AIMessage, ...]:
        """Assemble frozen prefix + optional digest + live turns + current turn."""
        out: list[AIMessage] = list(self.prefix_messages)
        if self.compacted_summary:
            out.append(AIMessage(role="user", text=self.compacted_summary))
        for pair in self.turns:
            out.append(pair.assistant)
            out.append(pair.observation)
        out.append(current_user_message)
        return tuple(out)

    def metrics(self) -> dict[str, int | str]:
        """Emit content-free cache and compaction metrics for request_trace."""
        return {
            "build_history_mode": "append_only",
            "build_live_turns": len(self.turns),
            "build_compacted_turns": self.compacted_turns,
            "build_compaction_count": self.compaction_count,
            "build_reasoning_parts_count": sum(
                len(pair.assistant.reasoning_parts) for pair in self.turns
            ),
        }
