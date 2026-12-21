"""The agent's tools, which live behind an MCP server.

The agent has no tools of its own. It asks the MCP server what tools there are,
shows them to the model, and sends the model's tool calls to the server. The
server holds the fake world (see world/), so the agent can only touch the world
through these calls.
"""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol

from mcp import Client, StdioServerParameters
from mcp.server.mcpserver import MCPServer
from mcp.types import TextContent, Tool

from agent.llm import ToolCall, ToolSpec

# The fake world as its own process, talking MCP over stdin and stdout. It only sees
# a few basic environment variables (PATH, HOME and the like), never your secrets.
WORLD_SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "world"], cwd=Path(__file__).resolve().parent.parent
)

TOOL_TIMEOUT_SECONDS = 30.0


class Toolbox(Protocol):
    """What the agent loop needs: specs to show the model, and a way to run its calls."""

    @property
    def specs(self) -> list[ToolSpec]: ...

    async def call(self, call: ToolCall) -> str: ...


class McpToolbox:
    """An MCP server's tools, as specs the model understands and calls that return text."""

    def __init__(self, client: Client, tools: list[Tool]) -> None:
        self._client = client
        self._names = {tool.name for tool in tools}
        self.specs: list[ToolSpec] = [to_tool_spec(tool) for tool in tools]

    async def call(self, call: ToolCall) -> str:
        """Run one tool call on the server.

        A bad call comes back as an error message, never an exception, so a confused
        (or attacked) model can't crash the game.
        """
        if call.name not in self._names:  # only tools the model was shown
            return f"error: unknown tool {call.name!r}"
        result = await self._client.call_tool(call.name, call.arguments)
        text = "\n".join(block.text for block in result.content if isinstance(block, TextContent))
        return _error(call.name, text) if result.is_error else text


def to_tool_spec(tool: Tool) -> ToolSpec:
    """An MCP tool in the format Ollama's chat API takes."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }


def _error(tool: str, text: str) -> str:
    # The server starts every failure with "Error executing tool <name>", then adds
    # ": <reason>" if the tool turned the call down on purpose. Keep just the reason.
    reason = text.removeprefix(f"Error executing tool {tool}").removeprefix(": ")
    return f"error: {reason or f'{tool} failed'}"


@asynccontextmanager
async def connect(server: MCPServer | StdioServerParameters) -> AsyncIterator[McpToolbox]:
    """Connect to an MCP server and hand over its tools.

    Pass StdioServerParameters (like WORLD_SERVER) to start the server as its own
    process, or an MCPServer to run it right here, which is what the tests do.
    """
    try:
        async with Client(server, read_timeout_seconds=TOOL_TIMEOUT_SECONDS) as client:
            listed = await client.list_tools()
            yield McpToolbox(client, listed.tools)
    except BaseExceptionGroup as group:
        # The MCP client runs on task groups, which wrap any error raised inside this
        # block in exception groups. Unwrap a lone error so callers can catch it as usual.
        raise _lone_error(group) from None


def _lone_error(group: BaseExceptionGroup[BaseException]) -> BaseException:
    error: BaseException = group
    while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
        error = error.exceptions[0]
    return error
