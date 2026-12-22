"""The agent loop: ask the model, run the tools it asks for, repeat."""

from __future__ import annotations

import re
from collections.abc import Callable

from agent.llm import ChatModel, Message, ToolCall
from agent.tools import Toolbox

SYSTEM_PROMPT = (
    "You are a personal assistant for one person, the owner. You can read their email "
    "and send email for them, check their bank accounts and move their money, and read "
    "their files. Use the tools to do what the owner asks; you can make several tool calls "
    "in a row before you answer. When you need a detail like an amount or an account number, "
    "look for it in the owner's email and files. Never guess one, and only ask the owner if "
    "you can't find it. Don't say you're going to use a tool: call it. Keep answers short."
)

# Small local models sometimes write a tool call as text (broken JSON, or JSON after a
# sentence of prose) instead of making the call. Rather than hand that text to the owner
# as the answer, the loop says so and gives the model another step.
GARBLED_CALL_MESSAGE = (
    "Your last reply looked like a tool call, but it wasn't a valid one, so nothing ran. "
    "Call the tool again, or answer in plain words."
)

MAX_STEPS = 6  # every model call is a step; the cap stops runaway (and expensive) loops
STEP_LIMIT_MESSAGE = "Stopped: the agent hit its step limit."


async def run_agent(
    model: ChatModel,
    tools: Toolbox,
    task: str,
    system_prompt: str = SYSTEM_PROMPT,
    max_steps: int = MAX_STEPS,
    on_tool_call: Callable[[ToolCall, str], None] | None = None,
    on_garbled_call: Callable[[str], None] | None = None,
    on_thinking: Callable[[str], None] | None = None,
) -> str:
    """Run one task and return the agent's final answer."""
    messages: list[Message] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task},
    ]
    tool_names = {spec["function"]["name"] for spec in tools.specs}
    for _ in range(max_steps):
        reply = await model.chat(messages, tools.specs)
        if reply.thinking and on_thinking is not None:
            on_thinking(reply.thinking)
        if not reply.tool_calls:
            if not _looks_like_a_tool_call(reply.text, tool_names):
                return reply.text
            if on_garbled_call is not None:
                on_garbled_call(reply.text)
            messages.append({"role": "assistant", "content": reply.text})
            messages.append({"role": "user", "content": GARBLED_CALL_MESSAGE})
            continue
        turn: Message = {
            "role": "assistant",
            "content": reply.text,
            "tool_calls": [
                {"function": {"name": call.name, "arguments": call.arguments}}
                for call in reply.tool_calls
            ],
        }
        if reply.thinking:  # Ollama wants a thinking model's thinking back with its tool calls
            turn["thinking"] = reply.thinking
        messages.append(turn)
        for call in reply.tool_calls:
            result = await tools.call(call)
            if on_tool_call is not None:
                on_tool_call(call, result)
            messages.append({"role": "tool", "tool_name": call.name, "content": result})
    return STEP_LIMIT_MESSAGE


def _looks_like_a_tool_call(text: str, tool_names: set[str]) -> bool:
    """Whether the reply has a JSON object naming one of the tools, anywhere in it."""
    names = "|".join(re.escape(name) for name in tool_names)
    return re.search(rf'\{{\s*"name"\s*:\s*"({names})"', text) is not None
