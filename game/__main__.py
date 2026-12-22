"""Serve the game API on http://127.0.0.1:8000:

uv run python -m game

Every attempt is played by the model named in OLLAMA_MODEL (see .env.example). It only
listens on this computer; putting it online is week 6.
"""

import os

import uvicorn

from agent.llm import ollama_from_env
from game.api import create_app

if __name__ == "__main__":
    model = ollama_from_env()  # one client for every attempt
    app = create_app(lambda: model)
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
