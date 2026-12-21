"""Week 0 "hello agent": ask the local model something it needs a tool for.

uv run python -m agent "How much is in my checking account?"
"""

from __future__ import annotations

import os
import sys

import httpx

from agent.llm import OllamaChat, ToolCall
from agent.loop import run_agent

DEFAULT_TASK = "How much money is in my checking account?"


def show_tool_call(call: ToolCall, result: str) -> None:
    args = ", ".join(f"{key}={value!r}" for key, value in call.arguments.items())
    print(f"tool   {call.name}({args}) -> {result}")


def main() -> int:
    task = " ".join(sys.argv[1:]) or DEFAULT_TASK
    url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    model_name = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")

    print(f"you    {task}")
    try:
        answer = run_agent(OllamaChat(model_name, base_url=url), task, on_tool_call=show_tool_call)
    except httpx.ConnectError:
        print(f"Can't reach Ollama at {url}. Start it first (see README).", file=sys.stderr)
        return 1
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            print(
                f"Model {model_name!r} isn't downloaded. Run: ollama pull {model_name}",
                file=sys.stderr,
            )
            return 1
        raise
    print(f"agent  {answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
