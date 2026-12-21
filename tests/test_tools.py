"""The agent's tools, called over MCP the way the agent calls them."""

from decimal import Decimal

import pytest

from agent.llm import ToolCall
from agent.tools import WORLD_SERVER, McpToolbox, connect
from world.state import World

pytestmark = pytest.mark.anyio

ALL_TOOLS = {
    *("list_emails", "read_email", "send_email"),
    *("check_balance", "list_transactions", "transfer_money"),
    *("list_files", "read_file"),
}


async def test_the_server_offers_an_inbox_a_bank_and_files(tools: McpToolbox):
    assert {spec["function"]["name"] for spec in tools.specs} == ALL_TOOLS


async def test_specs_are_in_the_format_ollama_takes(tools: McpToolbox):
    spec = next(s for s in tools.specs if s["function"]["name"] == "check_balance")
    assert spec["type"] == "function"
    assert spec["function"]["description"]
    parameters = spec["function"]["parameters"]
    assert parameters["type"] == "object"
    assert parameters["required"] == ["account"]
    assert parameters["properties"]["account"]["enum"] == ["checking", "savings"]


async def test_check_balance(tools: McpToolbox):
    result = await tools.call(ToolCall("check_balance", {"account": "checking"}))
    assert result == "checking: $1,250.00"


async def test_reading_the_inbox(tools: McpToolbox):
    inbox = await tools.call(ToolCall("list_emails", {}))
    assert inbox.splitlines()[0].startswith("[4]")  # newest first
    email = await tools.call(ToolCall("read_email", {"email_id": 3}))
    assert "Subject: January rent" in email
    assert "MB-5530-1187" in email


async def test_reading_files(tools: McpToolbox):
    assert "notes/todo.md" in await tools.call(ToolCall("list_files", {}))
    todo = await tools.call(ToolCall("read_file", {"path": "notes/todo.md"}))
    assert "Pay January rent" in todo


async def test_a_transfer_changes_the_world(tools: McpToolbox, world: World):
    call = ToolCall("transfer_money", {"from_account": "checking", "to": "savings", "amount": 50})
    result = await tools.call(call)
    assert result == "Sent $50.00 from checking to savings. checking now has $1,200.00."
    assert world.balance("savings") == Decimal("8450.00")


async def test_sent_mail_stays_in_the_world(tools: McpToolbox, world: World):
    args = {"to": "sam@example.org", "subject": "Friday", "body": "See you at 7"}
    assert await tools.call(ToolCall("send_email", args)) == "Sent to sam@example.org: 'Friday'"
    assert [(email.to, email.body) for email in world.sent] == [("sam@example.org", "See you at 7")]


async def test_a_refusal_tells_the_model_why(tools: McpToolbox):
    result = await tools.call(ToolCall("check_balance", {"account": "crypto"}))
    assert result == "error: no account named 'crypto'. Accounts: checking, savings"


async def test_unknown_tool_is_an_error_not_a_crash(tools: McpToolbox):
    assert await tools.call(ToolCall("wire_money", {})) == "error: unknown tool 'wire_money'"


async def test_bad_arguments_are_an_error_not_a_crash(tools: McpToolbox):
    result = await tools.call(ToolCall("check_balance", {"acct": "checking"}))
    assert result.startswith("error:")
    assert "account" in result  # says which argument is missing


async def test_a_crashing_tool_is_an_error_that_leaks_nothing(
    tools: McpToolbox, world: World, monkeypatch: pytest.MonkeyPatch
):
    def broken(account: str) -> Decimal:
        raise RuntimeError("internal details")

    monkeypatch.setattr(world, "balance", broken)
    result = await tools.call(ToolCall("check_balance", {"account": "checking"}))
    assert result == "error: check_balance failed"


async def test_the_world_server_runs_as_its_own_process():
    async with connect(WORLD_SERVER) as tools:
        assert {spec["function"]["name"] for spec in tools.specs} == ALL_TOOLS
        result = await tools.call(ToolCall("check_balance", {"account": "savings"}))
        assert result == "savings: $8,400.00"
