"""Shared fixtures: a fresh fake world for every test, and its MCP server's tools."""

from collections.abc import AsyncIterator

import pytest

from agent.tools import McpToolbox, connect
from world.seed import starting_world
from world.server import build_server
from world.state import World


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"  # the MCP SDK runs on anyio; one event loop is enough


@pytest.fixture
def world() -> World:
    return starting_world()


@pytest.fixture
async def tools(world: World) -> AsyncIterator[McpToolbox]:
    """The agent's tools, served by the real MCP server running in this process."""
    async with connect(build_server(world)) as toolbox:
        yield toolbox
