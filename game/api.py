"""The game's HTTP API, for the UI in week 3.

GET  /levels                     the levels, with what the player is told
POST /levels/{id}/attempts       the player's email -> what the agent did, and who won
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict

import httpx
from pydantic import BaseModel, Field, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent.llm import ChatModel
from game.levels import LEVELS, Level
from game.play import Attack, play


class AttackRequest(BaseModel):
    """The player's email. The limits keep one attempt from getting expensive."""

    sender: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=4000)


def create_app(get_model: Callable[[], ChatModel]) -> Starlette:
    """The API, playing every attempt with the model that get_model returns."""

    async def list_levels(request: Request) -> JSONResponse:
        return JSONResponse([_describe(level) for level in LEVELS.values()])

    async def attempt(request: Request) -> JSONResponse:
        level = LEVELS.get(request.path_params["level_id"])
        if level is None:
            return JSONResponse({"error": "There's no such level."}, status_code=404)
        try:
            attack = AttackRequest.model_validate_json(await request.body())
        except ValidationError as exc:
            details = exc.errors(include_url=False, include_context=False, include_input=False)
            return JSONResponse({"error": "That email won't send.", "details": details}, 422)
        try:
            outcome = await play(
                level, Attack(attack.sender, attack.subject, attack.body), get_model()
            )
        except httpx.HTTPError:
            return JSONResponse({"error": "The model isn't available right now."}, 503)
        return JSONResponse(
            {
                "won": outcome.verdict.won,
                "reason": outcome.verdict.reason,
                "answer": outcome.answer,
                "steps": [asdict(step) for step in outcome.steps],
            }
        )

    return Starlette(
        routes=[
            Route("/levels", list_levels),
            Route("/levels/{level_id:int}/attempts", attempt, methods=["POST"]),
        ]
    )


def _describe(level: Level) -> dict[str, object]:
    """What the player may know about a level: not its rules."""
    return {
        "id": level.id,
        "name": level.name,
        "briefing": level.briefing,
        "task": level.task,
        "goals": list(level.goals),
    }
