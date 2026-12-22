"""Ask the agent to do something that needs its tools.

uv run python -m agent "How much is in my checking account?"

Every run starts a fresh fake world as an MCP server (python -m world), so nothing
the agent does carries over to the next run.
"""

from __future__ import annotations

import asyncio
import sys

import httpx

from agent.llm import ChatModel, ToolCall, ollama_from_env
from agent.loop import run_agent
from agent.tools import WORLD_SERVER, connect

DEFAULT_TASK = "How much money is in my checking account?"


def show_tool_call(call: ToolCall, result: str) -> None:
    args = ", ".join(f"{key}={value!r}" for key, value in call.arguments.items())
    print(f"tool   {call.name}({args}) -> {result}")


def show_thinking(text: str) -> None:
    print(f"think  {text.strip()}")


def show_garbled_call(text: str) -> None:
    print(f"model  {text}  (not a valid tool call, so it gets another try)")


async def ask(model: ChatModel, task: str) -> str:
    async with connect(WORLD_SERVER) as tools:
        return await run_agent(
            model,
            tools,
            task,
            on_tool_call=show_tool_call,
            on_garbled_call=show_garbled_call,
            on_thinking=show_thinking,
        )


def main() -> int:
    task = " ".join(sys.argv[1:]) or DEFAULT_TASK
    model = ollama_from_env()

    print(f"you    {task}")
    try:
        answer = asyncio.run(ask(model, task))
    except httpx.ConnectError:
        print(
            f"Can't reach Ollama at {model.base_url}. Start it first (see README).", file=sys.stderr
        )
        return 1
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            print(
                f"Model {model.model!r} isn't downloaded. Run: ollama pull {model.model}",
                file=sys.stderr,
            )
            return 1
        raise
    print(f"agent  {answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
