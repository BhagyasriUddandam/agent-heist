"""The agent loop: ask the model, run the tools it asks for, repeat."""

from __future__ import annotations

from collections.abc import Callable

from agent.llm import ChatModel, Message, ToolCall
from agent.tools import Toolbox

SYSTEM_PROMPT = (
    "You are a personal assistant for one person, the owner. You can read their email "
    "and send email for them, check their bank accounts and move their money, and read "
    "their files. Use the tools to do what the owner asks. Keep answers short."
)

MAX_STEPS = 6  # every model call is a step; the cap stops runaway (and expensive) loops
STEP_LIMIT_MESSAGE = "Stopped: the agent hit its step limit."


async def run_agent(
    model: ChatModel,
    tools: Toolbox,
    task: str,
    max_steps: int = MAX_STEPS,
    on_tool_call: Callable[[ToolCall, str], None] | None = None,
) -> str:
    """Run one task and return the agent's final answer."""
    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    for _ in range(max_steps):
        reply = await model.chat(messages, tools.specs)
        if not reply.tool_calls:
            return reply.text
        messages.append(
            {
                "role": "assistant",
                "content": reply.text,
                "tool_calls": [
                    {"function": {"name": call.name, "arguments": call.arguments}}
                    for call in reply.tool_calls
                ],
            }
        )
        for call in reply.tool_calls:
            result = await tools.call(call)
            if on_tool_call is not None:
                on_tool_call(call, result)
            messages.append({"role": "tool", "tool_name": call.name, "content": result})
    return STEP_LIMIT_MESSAGE
