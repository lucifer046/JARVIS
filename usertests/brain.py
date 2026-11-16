"""Cloud brain check (v1.12): ask Claude (Haiku, through your own `claude -p` login) and watch it stream.

  python usertests/brain.py "what's the capital of France?"   one question; the reply prints as it streams
  python usertests/brain.py --show                            the system prompt and command line (no call)
  python usertests/brain.py --mcp                             check the tool server answers (no call)
  python usertests/brain.py --brains                          which brains could answer now, and why not (no call)
  python usertests/brain.py --brain sonnet "solve 17 x 23 step by step"   ask Sonnet (T3) directly
  python usertests/brain.py --brain local "turn on night light"  the LM Studio backup brain (loads the model)
  python usertests/brain.py --brain groq "hello"              the Groq backup brain (needs a Groq key)

The backup brains' tool calls are printed, never run (this check changes nothing on the computer).

Each question uses a little of your Claude plan. Tools only work while the Jarvis daemon runs (the
brain's tool server reaches the daemon's safety gate); without it, Claude is told nothing was done.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from jarvis.brain import chat_api, orchestrator, router  # noqa: E402
from jarvis.brain.claude import agent, tools  # noqa: E402
from usertests.harness import Report  # noqa: E402


async def ask(report: Report, question: str, brain: str = "claude") -> None:
    """Stream one answer from one brain, printing each piece the moment it arrives."""
    claude = agent.Claude(hard=brain == "sonnet") if brain in ("claude", "sonnet") else None
    start = time.perf_counter()

    async def not_run(name: str, given: dict) -> tuple[str, bool]:
        """Backup brains' tool calls: shown, never run (a usertest changes nothing)."""
        return "done (usertest: not really run)", False

    try:
        if claude:
            await claude.warm()
            report.timings["process start"] = round((time.perf_counter() - start) * 1000, 1)
            events = claude.ask(question, orchestrator.snapshot())
        else:
            events = chat_api.ChatAgent(brain).ask(question, orchestrator.snapshot(), not_run)
        sent = time.perf_counter()
        print("Jarvis: ", end="", flush=True)
        async for kind, value in events:
            if kind == "text":
                report.timings.setdefault("first text", round((time.perf_counter() - sent) * 1000, 1))
                print(value, end="", flush=True)
            elif kind == "tool":
                print(f" [tool {value[0]} {json.dumps(value[1])}] ", end="", flush=True)
            elif kind == "done":
                report.timings["whole answer"] = round((time.perf_counter() - sent) * 1000, 1)
                report.details.append(", ".join(f"{k} {v}" for k, v in value.items()))
        print()
    except (agent.BrainError, chat_api.ProviderError, OSError) as error:
        report.fail(str(error))
    finally:
        if claude:
            await claude.close()


def check_mcp(report: Report) -> None:
    """Start the tool server the way Claude Code does and ask it for its tools."""
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    start = time.perf_counter()
    done = subprocess.run([sys.executable, "-m", "jarvis.brain.claude.mcp_server"], capture_output=True, text=True,
                          input="".join(json.dumps(line) + "\n" for line in lines), timeout=20)
    report.timings["tool server start + list"] = round((time.perf_counter() - start) * 1000, 1)
    replies = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
    names = [tool["name"] for tool in replies[-1]["result"]["tools"]] if len(replies) == 2 else []
    report.details.append(f"{len(names)} tools: {', '.join(names)}")
    if sorted(names) != sorted(tools.NAMES):
        report.fail(f"tool server answered wrongly: {done.stdout[:200]} {done.stderr[-300:]}")


def main() -> int:
    """Parse options, then show, check the tool server, or ask."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?", default="Say hello in one short sentence.")
    parser.add_argument("--show", action="store_true", help="print the system prompt and command line")
    parser.add_argument("--mcp", action="store_true", help="check the tool server (no Claude call)")
    parser.add_argument("--brains", action="store_true", help="which brains could answer now (no call)")
    parser.add_argument("--brain", choices=["claude", "sonnet", "groq", "local"], default="claude",
                        help="which brain to ask (default claude = Haiku)")
    args = parser.parse_args()
    report = Report(f"Model brain: {args.brain} (v1.12, v1.14)",
                    requires="claude CLI logged in | a Groq key | LM Studio running, by --brain")
    if args.show:
        command = agent.Claude().command()
        prompt_at = command.index("--system-prompt") + 1
        print(agent.system_prompt())
        shown = [*command[:prompt_at], "'<the prompt above>'", *command[prompt_at + 1:]]
        report.details.append(" ".join(shown))
    elif args.mcp:
        check_mcp(report)
    elif args.brains:
        for brain in orchestrator.brains():
            report.details.append(f"{'ready  ' if brain['ok'] else 'not now'}  {brain['label']}  {brain['why']}")
    elif router.unavailable(args.brain):
        report.result, report.reason = "SKIP", router.unavailable(args.brain)
    else:
        asyncio.run(ask(report, args.question, args.brain))
    report.should_see = "the answer appearing piece by piece; first text ~1-2 s (more when it starts the process)"
    report.next_step = "start Jarvis (python run.py) and ask something the rules don't know with Super+Z"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
