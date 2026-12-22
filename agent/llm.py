"""Chat models the agent can talk to.

Everything goes through the ChatModel interface, so the agent never knows which
model it's using. There are two so far:

- OllamaChat: a local model, free to run while you build.
- ScriptedChat: a fake model for tests. It replies from a script, so tests are
  instant, free and give the same result every time.

A paid model gets its own class in week 5, behind the same interface.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

Message = dict[str, Any]
ToolSpec = dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list[ToolCall])
    thinking: str = ""  # what a thinking model (like qwen3) reasoned before it replied


class ChatModel(Protocol):
    async def chat(self, messages: list[Message], tools: list[ToolSpec]) -> Reply: ...


class OllamaChat:
    """Talks to a model served by Ollama over its HTTP API."""

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        timeout: float = 300.0,  # a thinking model on a laptop can take minutes
        transport: httpx.AsyncBaseTransport | None = None,
        seed: int = 42,
        context_length: int = 16384,
    ) -> None:
        self.model = model
        self.base_url = base_url
        # A fixed seed makes a replayed attack play out (nearly) the same, which week 4's attack
        # evals rely on. Temperature and the rest stay as the model ships them: forcing
        # temperature 0 makes some models worse, and Qwen says never to use it with qwen3.
        self.seed = seed
        # Ollama's default of 4,096 tokens fills up after a few steps (the tool list, the
        # emails, a thinking model's notes), and then it quietly drops the oldest messages.
        self.context_length = context_length
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)

    async def chat(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        response = await self._http.post(
            "/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "options": {"seed": self.seed, "num_ctx": self.context_length},
            },
        )
        response.raise_for_status()
        message = response.json()["message"]
        calls = [_parse_tool_call(raw) for raw in message.get("tool_calls") or []]
        return Reply(
            text=message.get("content") or "",
            tool_calls=calls,
            thinking=message.get("thinking") or "",
        )


def _parse_tool_call(raw: dict[str, Any]) -> ToolCall:
    function = raw["function"]
    arguments: Any = function.get("arguments") or {}
    if isinstance(arguments, str):  # some models send arguments as a JSON string
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}
    return ToolCall(name=str(function.get("name", "")), arguments=arguments)


def ollama_from_env() -> OllamaChat:
    """The model named by OLLAMA_MODEL, served at OLLAMA_URL (see .env.example)."""
    return OllamaChat(
        os.environ.get("OLLAMA_MODEL", "llama3.2:3b"),
        base_url=os.environ.get("OLLAMA_URL", "http://localhost:11434"),
    )


class ScriptedChat:
    """A fake model for tests: returns scripted replies in order and records every request."""

    def __init__(self, replies: list[Reply]) -> None:
        self._replies = list(replies)
        self.requests: list[list[Message]] = []
        self.tools: list[ToolSpec] = []  # the tools it was last offered

    async def chat(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        self.requests.append([dict(m) for m in messages])
        self.tools = tools
        if not self._replies:
            raise AssertionError("ScriptedChat ran out of replies")
        return self._replies.pop(0)
