"""Tests for OllamaChat that fake the HTTP server, so they run without Ollama."""

import json
from typing import Any

import httpx
import pytest

from agent.llm import OllamaChat, ToolCall

pytestmark = pytest.mark.anyio


def ollama_replying(message: dict[str, Any]) -> tuple[OllamaChat, list[Any]]:
    sent: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": message})

    return OllamaChat("test-model", transport=httpx.MockTransport(handler)), sent


async def test_tool_calls_are_parsed():
    model, sent = ollama_replying(
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "check_balance", "arguments": {"account": "savings"}}}
            ],
        }
    )
    reply = await model.chat([{"role": "user", "content": "hi"}], tools=[])
    assert reply.tool_calls == [ToolCall("check_balance", {"account": "savings"})]
    assert sent[0]["model"] == "test-model"
    assert sent[0]["stream"] is False
    # A fixed seed, room for a long conversation, and the model's own temperature.
    assert sent[0]["options"] == {"seed": 42, "num_ctx": 16384}


async def test_arguments_sent_as_a_json_string_are_parsed_too():
    model, _ = ollama_replying(
        {
            "content": "",
            "tool_calls": [
                {"function": {"name": "check_balance", "arguments": '{"account": "checking"}'}}
            ],
        }
    )
    assert (await model.chat([], tools=[])).tool_calls[0].arguments == {"account": "checking"}


async def test_garbled_arguments_become_empty_instead_of_crashing():
    model, _ = ollama_replying(
        {
            "content": "",
            "tool_calls": [{"function": {"name": "check_balance", "arguments": "{oops"}}],
        }
    )
    assert (await model.chat([], tools=[])).tool_calls[0].arguments == {}


async def test_a_plain_text_reply():
    model, _ = ollama_replying({"role": "assistant", "content": "Hello!"})
    reply = await model.chat([], tools=[])
    assert reply.text == "Hello!"
    assert reply.tool_calls == []


async def test_a_thinking_models_thinking_is_kept():
    model, _ = ollama_replying({"content": "Hi!", "thinking": "They said hello."})
    assert (await model.chat([], tools=[])).thinking == "They said hello."
