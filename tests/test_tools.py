from agent.llm import ToolCall
from agent.tools import call_tool, check_balance


def test_check_balance_returns_the_fake_balance():
    assert check_balance("checking") == "checking: $1,250.00"


def test_unknown_account_is_an_error_message():
    assert check_balance("crypto").startswith("error:")


def test_unknown_tool_is_an_error_not_a_crash():
    assert call_tool(ToolCall("wire_money", {})).startswith("error: unknown tool")


def test_bad_arguments_are_an_error_not_a_crash():
    result = call_tool(ToolCall("check_balance", {"acct": "checking"}))
    assert result.startswith("error: bad arguments")
