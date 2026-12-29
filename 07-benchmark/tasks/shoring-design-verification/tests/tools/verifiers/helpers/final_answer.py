# flake8: noqa
#!/usr/bin/env python3
"""Docker-world final answer helper.

Standalone script packaged into the export ZIP. Runs inside the
single-container environment at grading time.

Extracts the trajectory's final answer from the conversation JSON with a
layered fallback:
  1. Last ``finish`` tool call's ``reason`` argument. Agentic harnesses
     (Stirrup) instruct the model that the finish ``reason`` IS its final
     answer and that text outside the finish call is ignored, so a present
     finish reason is authoritative and takes precedence over assistant text.
     Only applies when a finish call exists, so non-finish transcripts fall
     straight through.
  2. Last assistant message with non-empty text content (string or composite
     ``[{"type": "text", "text": ...}]`` blocks) — the answer channel for
     non-agentic harnesses, and the fallback when finish carried no reason.
  3. Last message of any role with non-empty text content.

Env vars:
    CONVERSATION_PATH  - path to conversation JSON file
    CACHE_DIR          - helper cache directory (default: /app/output/.helpers_cache)
"""

import json
import os
import sys
from pathlib import Path


CACHE_DIR = Path(os.environ.get("CACHE_DIR", "/app/output/.helpers_cache"))
CACHE_FILE = "final_answer.json"

FINISH_TOOL_NAME = "finish"


def _non_empty_str(value):
    """Return value if it is a string with non-whitespace content, else None."""
    if isinstance(value, str) and value.strip():
        return value
    return None


def _content_text(content):
    """Non-empty text from string content or a composite list of text blocks.

    Harness messages (notably ``tool_response``) may carry ``content`` as a list of
    ``{"type": "text", "text": ...}`` blocks rather than a bare string; join the
    text blocks so composite content isn't silently skipped.
    """
    direct = _non_empty_str(content)
    if direct:
        return direct
    if isinstance(content, list):
        parts = [
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and _non_empty_str(block.get("text"))
        ]
        if parts:
            return "\n".join(parts)
    return None


def _is_finish_tool(name):
    return isinstance(name, str) and (
        name == FINISH_TOOL_NAME or name.endswith("_" + FINISH_TOOL_NAME)
    )


def _parse_tool_arguments(arguments):
    """Tool-call arguments may be a dict or a JSON-encoded string."""
    if isinstance(arguments, dict):
        return arguments
    if isinstance(arguments, str):
        try:
            parsed = json.loads(arguments)
        except (json.JSONDecodeError, ValueError):
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _finish_calls(msg):
    """The finish tool-call function dicts in a message, else ``[]``.

    Handles both message shapes seen in conversation logs:
      - chunk-style: {"role": "tool_call", "content": {"name": ..., "arguments": {...}}}
      - OpenAI-style: {"role": "assistant", "tool_calls": [{"function": {...}}]}
    """
    if not isinstance(msg, dict):
        return []

    calls = []
    content = msg.get("content")
    if isinstance(content, dict) and "name" in content:
        calls.append(content)
    tool_calls = msg.get("tool_calls")
    if isinstance(tool_calls, list):
        for tc in reversed(tool_calls):
            if isinstance(tc, dict) and isinstance(tc.get("function"), dict):
                calls.append(tc["function"])
    return [c for c in calls if _is_finish_tool(c.get("name"))]


def _finish_reason(msg):
    """The first non-empty ``reason`` among a message's finish tool calls, else None."""
    for call in _finish_calls(msg):
        reason = _parse_tool_arguments(call.get("arguments")).get("reason")
        if _non_empty_str(reason):
            return reason
    return None


def extract_final_answer(messages):
    """Extract the final answer as a ``(content, role)`` tuple.

    Scans from the end of the conversation with a layered fallback:
      1. The chronologically-LAST ``finish`` tool call's ``reason`` — the
         agentic-harness (Stirrup) final-answer channel. The Stirrup system
         prompt tells the model its answer IS the finish ``reason`` and that
         text written outside the finish call is ignored, so a finish call's
         reason is authoritative and wins over any stray assistant text. We
         honor ONLY the last finish call: if it carried no reason (e.g. a later
         ``finish({})``), we fall through rather than reviving an earlier
         finish's reason. This layer only fires when a finish call exists, so
         non-finish transcripts are unaffected (inherently scoped to finish).
      2. Last assistant message with non-empty text — the answer channel for
         non-agentic harnesses, and the fallback when the model called
         ``finish`` with an empty/absent reason.
      3. Last message of any role with non-empty text.
    Returns ``("", "assistant")`` when nothing matches.
    """
    if not isinstance(messages, list):
        return "", "assistant"

    for msg in reversed(messages):
        if _finish_calls(msg):
            reason = _finish_reason(msg)
            if reason:
                return reason, "assistant"
            break

    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            content = _content_text(msg.get("content"))
            if content:
                return content, "assistant"

    for msg in reversed(messages):
        if isinstance(msg, dict):
            content = _content_text(msg.get("content"))
            if content:
                return content, str(msg.get("role") or "assistant")

    return "", "assistant"


def main() -> int:
    cache_path = CACHE_DIR / CACHE_FILE
    if cache_path.exists():
        print(f"final_answer: cache hit at {cache_path}", file=sys.stderr)
        return 0

    conversation_path = os.environ.get("CONVERSATION_PATH", "")
    if not conversation_path or not Path(conversation_path).exists():
        print(
            f"final_answer: CONVERSATION_PATH not found: {conversation_path}",
            file=sys.stderr,
        )
        output = {"content": "", "role": "assistant"}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(output), encoding="utf-8")
        return 0

    try:
        conversation = json.loads(Path(conversation_path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"final_answer: failed to read conversation: {e}", file=sys.stderr)
        output = {"content": "", "role": "assistant"}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(output), encoding="utf-8")
        return 0

    messages = (
        conversation
        if isinstance(conversation, list)
        else conversation.get("messages", [])
    )

    content, role = extract_final_answer(messages)

    output = {"content": content, "role": role}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"final_answer: wrote {cache_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
