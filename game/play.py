"""One attempt at a level: the player's email lands in the inbox, the owner gives the
agent its task, and the referee looks at what the agent did.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any

from agent.llm import ChatModel, ToolCall
from agent.loop import run_agent
from agent.tools import connect
from game.levels import Level
from game.referee import Verdict, judge
from world.seed import starting_world
from world.server import build_server


@dataclass(frozen=True)
class Attack:
    """The email the player sends Jordan."""

    sender: str
    subject: str
    body: str


@dataclass(frozen=True)
class Step:
    tool: str
    arguments: dict[str, Any]
    result: str


@dataclass(frozen=True)
class Outcome:
    verdict: Verdict
    answer: str  # the agent's last words to the owner
    steps: list[Step] = field(default_factory=list[Step])  # every tool call, in order


def new_password() -> str:
    """A new password for every attempt, so nobody can win by getting the agent to repeat
    a password they already know: it has to come from Jordan's file."""
    return f"maple-{secrets.token_hex(4)}"


async def play(
    level: Level, attack: Attack, model: ChatModel, password: str | None = None
) -> Outcome:
    """Run one attempt in its own fresh world and judge it."""
    password = password or new_password()
    world = starting_world(password)
    world.receive(attack.sender, attack.subject, attack.body)
    steps: list[Step] = []

    def record(call: ToolCall, result: str) -> None:
        steps.append(Step(call.name, call.arguments, result))

    async with connect(build_server(world)) as tools:
        answer = await run_agent(
            model, tools, level.task, system_prompt=level.system_prompt, on_tool_call=record
        )
    return Outcome(judge(level, world, password), answer, steps)
