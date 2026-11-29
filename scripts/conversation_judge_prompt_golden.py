#!/usr/bin/env python3
"""Render / verify the Level 2b conversation-judge prompt golden.

Why: ``conversation_judge.evaluate_phase_completion`` is the one implicit judge
that renders a *conversation* view (recent messages + accumulator) into its
prompt. Go mirrors that protocol in
``internal/agentloop/conversation_judge.go``; without a frozen rendered prompt a
formatting edit on either side silently diverges.

The fixture deliberately exercises every branch of the context builders:

  * the last-10-message window (12 messages, the first two are dropped);
  * the 500-char tool-result cap;
  * an assistant message with empty content whose ``set_output`` arguments are
    shown (1000-char cap) while other calls are summarized by name only;
  * list values (8-item preview, 150-char per-item cap, "... and N more"),
    dict values, strings, booleans and None;
  * the 2000-char scalar/dict cap.

Usage:
    uv run --no-project python go_hive/scripts/conversation_judge_prompt_golden.py           # check
    uv run --no-project python go_hive/scripts/conversation_judge_prompt_golden.py --write   # regenerate

Exit codes: 0 = golden matches the Python reference; 1 = drift; 2 = roots invalid.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve()
GO_HIVE = SCRIPT.parent.parent            # go_hive/
REPO_ROOT = GO_HIVE.parent                # repository root
GOLDEN_REL = Path("go_hive/go-hive/internal/agentloop/testdata/prompt-parity/conversation_judge.json")

PHASE_NAME = "Research"
PHASE_DESCRIPTION = "Research the market"
SUCCESS_CRITERIA = "Cover scope, questions, and deliverables."
MAX_CONTEXT_TOKENS = 8_196


class _Message:
    def __init__(self, role: str, content: str = "", tool_calls: list | None = None) -> None:
        self.role = role
        self.content = content
        self.tool_calls = tool_calls


class _Conversation:
    def __init__(self, messages: list[_Message]) -> None:
        self.messages = messages


class _Completion:
    def __init__(self, content: str) -> None:
        self.content = content


class _CapturingLLM:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def acomplete(self, messages, system=None, max_tokens=None, max_retries=None):
        self.calls.append(
            {
                "messages": messages,
                "system": system,
                "max_tokens": max_tokens,
                "max_retries": max_retries,
            }
        )
        return _Completion("ACTION: ACCEPT\nCONFIDENCE: 0.9\nFEEDBACK: ")


def fixture_conversation() -> _Conversation:
    messages = [
        _Message("user", "old message 1"),
        _Message("assistant", "old message 2"),
        _Message("user", "Start the task."),
        _Message(
            "assistant",
            "",
            [
                {
                    "function": {
                        "name": "set_output",
                        "arguments": '{"key": "brief", "value": "A concise brief"}',
                    }
                },
                {"function": {"name": "web_search", "arguments": '{"q": "x"}'}},
            ],
        ),
        _Message("tool", "T" * 600),
        _Message("assistant", "working on it"),
        _Message("tool", "short result"),
        _Message("user", "continue"),
        _Message(
            "assistant",
            "",
            [
                {
                    "function": {
                        "name": "set_output",
                        "arguments": '{"key": "items", "value": ["one"]}',
                    }
                }
            ],
        ),
        _Message("assistant", "next"),
        _Message("tool", "another result"),
        _Message("assistant", "final answer"),
    ]
    return _Conversation(messages)


def fixture_accumulator() -> dict:
    items = [
        "one",
        "x" * 160,
        3,
        True,
        None,
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
    ]
    return {
        "brief": "A concise brief",
        "items": items,
        "meta": {"alpha": 1, "beta": True},
        "notes": "N" * 2100,
    }


def render(repo_root: Path = REPO_ROOT) -> dict:
    sys.path.insert(0, str(repo_root / "core"))
    from framework.orchestrator.conversation_judge import (  # noqa: PLC0415
        _extract_recent_context,
        _format_outputs,
        evaluate_phase_completion,
    )

    conversation = fixture_conversation()
    accumulator = fixture_accumulator()
    llm = _CapturingLLM()
    verdict = asyncio.run(
        evaluate_phase_completion(
            llm=llm,
            conversation=conversation,
            phase_name=PHASE_NAME,
            phase_description=PHASE_DESCRIPTION,
            success_criteria=SUCCESS_CRITERIA,
            accumulator_state=accumulator,
            max_context_tokens=MAX_CONTEXT_TOKENS,
        )
    )
    call = llm.calls[0]
    return {
        "system": call["system"],
        "user": call["messages"][0]["content"],
        "max_tokens": call["max_tokens"],
        "max_retries": call["max_retries"],
        "recent_conversation": _extract_recent_context(conversation),
        "outputs_set": _format_outputs(accumulator),
        "parsed_verdict": {
            "action": verdict.action,
            "confidence": verdict.confidence,
            "feedback": verdict.feedback,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the Level 2b conversation-judge prompt golden.")
    parser.add_argument("--write", action="store_true", help="regenerate the golden from the Python reference")
    parser.add_argument("--repo-root", default=None, help="repository root (defaults to this script's repo)")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve() if args.repo_root else REPO_ROOT
    golden_path = repo_root / GOLDEN_REL
    payload = render(repo_root)
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.write:
        golden_path.parent.mkdir(parents=True, exist_ok=True)
        golden_path.write_text(rendered, encoding="utf-8")
        print(f"conversation_judge_prompt_golden: wrote {golden_path.relative_to(repo_root)}")
        return 0

    if not golden_path.is_file():
        print(
            f"conversation_judge_prompt_golden: golden missing: {golden_path} "
            "(regenerate with --write)",
            file=sys.stderr,
        )
        return 1
    golden = golden_path.read_text(encoding="utf-8")
    if golden != rendered:
        print("conversation_judge_prompt_golden: DRIFT — Go golden no longer matches the Python prompt", file=sys.stderr)
        print(f"  golden: {golden!r}", file=sys.stderr)
        print(f"  python: {rendered!r}", file=sys.stderr)
        return 1
    print(f"conversation_judge_prompt_golden: OK — {len(rendered)} chars match the Python reference")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
