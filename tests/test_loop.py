from agent.llm import Reply, ScriptedChat, ToolCall
from agent.loop import STEP_LIMIT_MESSAGE, run_agent


def test_agent_uses_a_tool_then_answers():
    model = ScriptedChat(
        [
            Reply(tool_calls=[ToolCall("check_balance", {"account": "checking"})]),
            Reply(text="You have $1,250.00 in checking."),
        ]
    )
    assert run_agent(model, "How much is in checking?") == "You have $1,250.00 in checking."
    # The model's second request has to include what the tool returned.
    assert model.requests[1][-1] == {
        "role": "tool",
        "tool_name": "check_balance",
        "content": "checking: $1,250.00",
    }


def test_step_limit_stops_a_runaway_agent():
    keeps_calling_tools = Reply(tool_calls=[ToolCall("check_balance", {"account": "savings"})])
    model = ScriptedChat([keeps_calling_tools] * 10)
    assert run_agent(model, "Check savings forever", max_steps=3) == STEP_LIMIT_MESSAGE
    assert len(model.requests) == 3


def test_a_plain_answer_is_returned_as_is():
    assert run_agent(ScriptedChat([Reply(text="Hi!")]), "Hello") == "Hi!"
