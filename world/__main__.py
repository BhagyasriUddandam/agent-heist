"""Serve a fresh fake world over MCP on stdin and stdout.

The agent starts this for you (see agent/tools.py), but any MCP client can use it:

uv run python -m world
"""

from world.seed import starting_world
from world.server import build_server

if __name__ == "__main__":
    build_server(starting_world()).run()  # stdio is the default transport
