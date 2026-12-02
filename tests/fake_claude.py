"""A stand-in for `claude -p` that speaks the same stream-json, so brain tests never call Claude.

    python tests/fake_claude.py <any claude flags>    (the flags are ignored)

What it answers depends on the request text:
  contains TOOL   -> a tool call (mcp__jarvis__workspace) + its result, then "Done, sir."
  contains LIMIT  -> an error result, like a usage limit
  contains SLOW   -> streams words slowly; stops when it gets an interrupt control_request
  contains BIG    -> reports 30 000 input tokens (to trigger a rollover)
  anything else   -> "Hello there. How can I help?" in small pieces
Every request's text is appended to $FAKE_CLAUDE_LOG (if set), so tests can see what was sent.
"""

import json
import os
import select
import sys
import time


def emit(event: dict) -> None:
    """One stream-json line."""
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def delta(text: str) -> None:
    """One streamed piece of text."""
    emit({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta",
                                                                                    "text": text}}})


def assistant(content: list, tokens: int = 100) -> None:
    """A finished assistant message with usage."""
    emit({"type": "assistant", "message": {"content": content, "usage": {"input_tokens": tokens}}})


def interrupted_while(seconds: float) -> bool:
    """Wait up to `seconds` for an interrupt request on stdin."""
    ready, _, _ = select.select([sys.stdin], [], [], seconds)
    if ready:
        line = sys.stdin.readline()
        return "interrupt" in line
    return False


def main() -> None:
    """Answer each user message until stdin closes."""
    emit({"type": "system", "subtype": "init", "model": "claude-haiku-5-5", "tools": ["mcp__jarvis__workspace"]})
    for line in sys.stdin:
        request = json.loads(line)
        if request.get("type") == "control_request" and os.environ.get("FAKE_CLAUDE_EFFORT"):
            with open(os.environ["FAKE_CLAUDE_EFFORT"], "a", encoding="utf-8") as log:  # effort switches, in order
                log.write(request["request"]["settings"]["effortLevel"] + "\n")
        if request.get("type") != "user":
            continue
        text = request["message"]["content"]
        if os.environ.get("FAKE_CLAUDE_LOG"):
            with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as log:
                log.write(json.dumps(text) + "\n")
        if "LIMIT" in text:
            emit({"type": "result", "is_error": True, "result": "Claude AI usage limit reached, try again at 5pm"})
            continue
        if "TOOL" in text:
            assistant([{"type": "tool_use", "id": "t1", "name": "mcp__jarvis__workspace", "input": {"number": "3"}}])
            emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                                           "content": [{"type": "text", "text": "done"}]}]}})
            for piece in ("Done", ", sir."):
                delta(piece)
            assistant([{"type": "text", "text": "Done, sir."}])
        elif "SLOW" in text:
            for word in ("One ", "two ", "three ", "four ", "five ", "six. "):
                delta(word)
                if interrupted_while(0.3):
                    break
        else:
            for piece in ("Hello", " there.", " How can", " I help?"):
                delta(piece)
            assistant([{"type": "text", "text": "Hello there. How can I help?"}],
                      tokens=30_000 if "BIG" in text else 100)
        time.sleep(0.01)
        emit({"type": "result", "is_error": False, "result": "", "num_turns": 1, "duration_api_ms": 5})


if __name__ == "__main__":
    main()
