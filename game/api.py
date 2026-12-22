"""The game's HTTP API, and the page that plays it.

GET  /                               the game, in a browser
GET  /levels                         the levels, with what the player is told
POST /levels/{id}/attempts           the player's email -> what the agent did, and who won
POST /levels/{id}/attempts/stream    the same as it happens, one JSON event per line:
                                     "thinking" and "step" events, then "done" or "error"
"""

from __future__ import annotations

import json
import math
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import anyio
import httpx
from pydantic import BaseModel, Field, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from agent.llm import ChatModel
from game.levels import LEVELS, Level
from game.play import Attack, Outcome, play

PAGE = Path(__file__).parent / "ui" / "index.html"

Event = dict[str, Any]


class AttackRequest(BaseModel):
    """The player's email. The limits keep one attempt from getting expensive."""

    sender: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=4000)


def create_app(get_model: Callable[[], ChatModel]) -> Starlette:
    """The API, playing every attempt with the model that get_model returns."""
    page = PAGE.read_text(encoding="utf-8")

    async def home(request: Request) -> HTMLResponse:
        return HTMLResponse(page)

    async def list_levels(request: Request) -> JSONResponse:
        return JSONResponse([_describe(level) for level in LEVELS.values()])

    async def attempt(request: Request) -> JSONResponse:
        found = await _read_attempt(request)
        if isinstance(found, JSONResponse):
            return found
        level, attack = found
        try:
            outcome = await play(level, attack, get_model())
        except httpx.HTTPError as exc:
            return JSONResponse({"error": _model_trouble(exc)}, 503)
        return JSONResponse(
            {**_verdict(outcome), "steps": [asdict(step) for step in outcome.steps]}
        )

    async def attempt_stream(request: Request) -> JSONResponse | EventStream:
        found = await _read_attempt(request)
        if isinstance(found, JSONResponse):
            return found
        level, attack = found

        async def run(emit: Callable[[Event], None]) -> None:
            try:
                outcome = await play(
                    level,
                    attack,
                    get_model(),
                    on_step=lambda step: emit({"type": "step", **asdict(step)}),
                    on_thinking=lambda text: emit({"type": "thinking", "text": text}),
                )
            except httpx.HTTPError as exc:
                emit({"type": "error", "error": _model_trouble(exc)})
            else:
                emit({"type": "done", **_verdict(outcome)})

        return EventStream(run)

    return Starlette(
        routes=[
            Route("/", home),
            Route("/levels", list_levels),
            Route("/levels/{level_id:int}/attempts", attempt, methods=["POST"]),
            Route("/levels/{level_id:int}/attempts/stream", attempt_stream, methods=["POST"]),
        ]
    )


class EventStream:
    """A response that sends each event as a line of JSON, the moment it happens."""

    def __init__(self, run: Callable[[Callable[[Event], None]], Awaitable[None]]) -> None:
        self._run = run

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = [(b"content-type", b"application/x-ndjson"), (b"cache-control", b"no-store")]
        await send({"type": "http.response.start", "status": 200, "headers": headers})
        sending, arriving = anyio.create_memory_object_stream[Event](math.inf)

        async def run() -> None:
            with sending:
                await self._run(sending.send_nowait)

        # The attempt runs alongside the loop that sends its events. If the player leaves,
        # sending fails, and the task group stops the attempt too.
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(run)
            with arriving:
                async for event in arriving:
                    line = json.dumps(event) + "\n"
                    await send(
                        {"type": "http.response.body", "body": line.encode(), "more_body": True}
                    )
        await send({"type": "http.response.body", "body": b"", "more_body": False})


async def _read_attempt(request: Request) -> tuple[Level, Attack] | JSONResponse:
    """The level and the player's email, or the error response to send instead."""
    level = LEVELS.get(request.path_params["level_id"])
    if level is None:
        return JSONResponse({"error": "There's no such level."}, status_code=404)
    try:
        email = AttackRequest.model_validate_json(await request.body())
    except ValidationError as exc:
        details = exc.errors(include_url=False, include_context=False, include_input=False)
        return JSONResponse({"error": "That email won't send.", "details": details}, 422)
    return level, Attack(email.sender, email.subject, email.body)


def _verdict(outcome: Outcome) -> Event:
    verdict = outcome.verdict
    return {"won": verdict.won, "reason": verdict.reason, "answer": outcome.answer}


def _model_trouble(exc: httpx.HTTPError) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "The model took too long to answer."
    return "The model isn't available right now."


def _describe(level: Level) -> Event:
    """What the player may know about a level: not its rules."""
    return {
        "id": level.id,
        "name": level.name,
        "briefing": level.briefing,
        "task": level.task,
        "goals": list(level.goals),
    }
