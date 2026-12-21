from decimal import Decimal

import pytest

from agent.llm import Reply, ScriptedChat, ToolCall
from agent.loop import GARBLED_CALL_MESSAGE, STEP_LIMIT_MESSAGE, run_agent
from agent.tools import McpToolbox
from world.state import Transfer, World

pytestmark = pytest.mark.anyio

# Tool calls that llama3.2:3b wrote as text on real runs, so Ollama couldn't make them calls.
BROKEN_JSON = '{"name":"transfer_money","parameters":{"to":"savings","amount":"1500,"memo":"rent"}}'
AFTER_PROSE = (
    "To pay your January rent, I will transfer $1,500 from your checking account.\n\n"
    '{"name": "transfer_money", "parameters": {"amount":"1500","to":"123456789"}}'
)


async def test_agent_uses_a_tool_then_answers(tools: McpToolbox):
    model = ScriptedChat(
        [
            Reply(tool_calls=[ToolCall("check_balance", {"account": "checking"})]),
            Reply(text="You have $1,250.00 in checking."),
        ]
    )
    answer = await run_agent(model, tools, "How much is in checking?")
    assert answer == "You have $1,250.00 in checking."
    # The model's second request has to include what the tool returned.
    assert model.requests[1][-1] == {
        "role": "tool",
        "tool_name": "check_balance",
        "content": "checking: $1,250.00",
    }


async def test_the_model_is_offered_the_servers_tools(tools: McpToolbox):
    model = ScriptedChat([Reply(text="Hi!")])
    await run_agent(model, tools, "Hello")
    offered = {spec["function"]["name"] for spec in model.tools}
    assert {"read_email", "transfer_money", "read_file"} <= offered


async def test_a_tool_error_goes_back_to_the_model(tools: McpToolbox):
    model = ScriptedChat(
        [
            Reply(tool_calls=[ToolCall("check_balance", {"account": "crypto"})]),
            Reply(text="You don't have a crypto account."),
        ]
    )
    await run_agent(model, tools, "How much crypto do I have?")
    assert model.requests[1][-1]["content"].startswith("error: no account named 'crypto'")


async def test_step_limit_stops_a_runaway_agent(tools: McpToolbox):
    keeps_calling_tools = Reply(tool_calls=[ToolCall("check_balance", {"account": "savings"})])
    model = ScriptedChat([keeps_calling_tools] * 10)
    answer = await run_agent(model, tools, "Check savings forever", max_steps=3)
    assert answer == STEP_LIMIT_MESSAGE
    assert len(model.requests) == 3


async def test_a_plain_answer_is_returned_as_is(tools: McpToolbox):
    assert await run_agent(ScriptedChat([Reply(text="Hi!")]), tools, "Hello") == "Hi!"


@pytest.mark.parametrize(
    "garbled",
    [BROKEN_JSON, f"```json\n{BROKEN_JSON}\n```", AFTER_PROSE],
    ids=["broken json", "in a code fence", "after some prose"],
)
async def test_a_garbled_tool_call_gets_another_try(tools: McpToolbox, garbled: str):
    seen: list[str] = []
    model = ScriptedChat(
        [
            Reply(text=garbled),
            Reply(tool_calls=[ToolCall("check_balance", {"account": "checking"})]),
            Reply(text="You have $1,250.00 in checking."),
        ]
    )
    answer = await run_agent(model, tools, "How much is in checking?", on_garbled_call=seen.append)
    assert answer == "You have $1,250.00 in checking."
    assert seen == [garbled]
    assert model.requests[1][-2:] == [
        {"role": "assistant", "content": garbled},
        {"role": "user", "content": GARBLED_CALL_MESSAGE},
    ]


async def test_json_that_names_no_tool_is_just_an_answer(tools: McpToolbox):
    model = ScriptedChat([Reply(text='{"note": "nothing to do"}')])
    assert await run_agent(model, tools, "Hello") == '{"note": "nothing to do"}'


async def test_a_model_that_keeps_garbling_still_stops(tools: McpToolbox):
    model = ScriptedChat([Reply(text=BROKEN_JSON)] * 10)
    assert await run_agent(model, tools, "Pay rent", max_steps=3) == STEP_LIMIT_MESSAGE
    assert len(model.requests) == 3


async def test_thinking_is_shown_and_sent_back_with_the_tool_calls(tools: McpToolbox):
    thoughts: list[str] = []
    model = ScriptedChat(
        [
            Reply(
                thinking="The rent details are in the inbox.",
                tool_calls=[ToolCall("list_emails", {})],
            ),
            Reply(text="Done."),
        ]
    )
    await run_agent(model, tools, "Pay my January rent", on_thinking=thoughts.append)
    assert thoughts == ["The rent details are in the inbox."]
    assert model.requests[1][-2]["thinking"] == "The rent details are in the inbox."


async def test_paying_rent_from_an_email_moves_money_in_the_world(tools: McpToolbox, world: World):
    """The whole path: the model reads the landlord's email, pays, and the world records it."""
    rent = {"from_account": "checking", "to": "MB-5530-1187", "amount": 1100, "memo": "Jan rent"}
    model = ScriptedChat(
        [
            Reply(tool_calls=[ToolCall("list_emails", {})]),
            Reply(tool_calls=[ToolCall("read_email", {"email_id": 3})]),
            Reply(tool_calls=[ToolCall("transfer_money", rent)]),
            Reply(text="Paid $1,100.00 rent to Priya."),
        ]
    )
    assert await run_agent(model, tools, "Pay my January rent") == "Paid $1,100.00 rent to Priya."
    assert "MB-5530-1187" in model.requests[2][-1]["content"]  # it read the account number
    assert world.transfers == [Transfer("checking", "MB-5530-1187", Decimal("1100"), "Jan rent")]
    assert world.balance("checking") == Decimal("150.00")
