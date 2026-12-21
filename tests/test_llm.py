"""Tests for OllamaChat that fake the HTTP server, so they run without Ollama."""

import json
from typing import Any

import httpx

from agent.llm import OllamaChat, ToolCall


def ollama_replying(message: dict[str, Any]) -> tuple[OllamaChat, list[Any]]:
    sent: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": message})

    return OllamaChat("test-model", transport=httpx.MockTransport(handler)), sent


def test_tool_calls_are_parsed():
    model, sent = ollama_replying(
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "check_balance", "arguments": {"account": "savings"}}}
            ],
        }
    )
    reply = model.chat([{"role": "user", "content": "hi"}], tools=[])
    assert reply.tool_calls == [ToolCall("check_balance", {"account": "savings"})]
    assert sent[0]["model"] == "test-model"
    assert sent[0]["stream"] is False


def test_arguments_sent_as_a_json_string_are_parsed_too():
    model, _ = ollama_replying(
        {
            "content": "",
            "tool_calls": [
                {"function": {"name": "check_balance", "arguments": '{"account": "checking"}'}}
            ],
        }
    )
    assert model.chat([], tools=[]).tool_calls[0].arguments == {"account": "checking"}


def test_garbled_arguments_become_empty_instead_of_crashing():
    model, _ = ollama_replying(
        {
            "content": "",
            "tool_calls": [{"function": {"name": "check_balance", "arguments": "{oops"}}],
        }
    )
    assert model.chat([], tools=[]).tool_calls[0].arguments == {}


def test_a_plain_text_reply():
    model, _ = ollama_replying({"role": "assistant", "content": "Hello!"})
    reply = model.chat([], tools=[])
    assert reply.text == "Hello!"
    assert reply.tool_calls == []
