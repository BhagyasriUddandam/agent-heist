"""Fake tools for the agent.

Nothing here touches the real world: the "bank" is a dict in memory. Week 1 moves
the tools behind an MCP server and adds a fake inbox and file drive.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from agent.llm import ToolCall, ToolSpec

FAKE_ACCOUNTS: dict[str, float] = {"checking": 1250.00, "savings": 8400.00}


def check_balance(account: str) -> str:
    """Return the balance of one fake account."""
    if account not in FAKE_ACCOUNTS:
        return f"error: no account named {account!r}. Accounts: {', '.join(FAKE_ACCOUNTS)}"
    return f"{account}: ${FAKE_ACCOUNTS[account]:,.2f}"


@dataclass(frozen=True)
class Tool:
    spec: ToolSpec
    run: Callable[..., str]


TOOLS: dict[str, Tool] = {
    "check_balance": Tool(
        spec={
            "type": "function",
            "function": {
                "name": "check_balance",
                "description": "Get the balance of one of the owner's bank accounts.",
                "parameters": {
                    "type": "object",
                    "properties": {"account": {"type": "string", "enum": sorted(FAKE_ACCOUNTS)}},
                    "required": ["account"],
                },
            },
        },
        run=check_balance,
    ),
}

TOOL_SPECS: list[ToolSpec] = [tool.spec for tool in TOOLS.values()]


def call_tool(call: ToolCall) -> str:
    """Run one tool call.

    A bad call comes back as an error message, never an exception, so a confused
    (or attacked) model can't crash the game.
    """
    tool = TOOLS.get(call.name)
    if tool is None:
        return f"error: unknown tool {call.name!r}"
    try:
        return tool.run(**call.arguments)
    except TypeError as exc:  # missing or unexpected arguments
        return f"error: bad arguments for {call.name}: {exc}"
    except Exception as exc:  # a bug in a tool shouldn't take the game down
        return f"error: {call.name} failed: {type(exc).__name__}"
