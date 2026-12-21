# Agent Heist

Trick the AI agent. Steal the flag. Every attack that works makes it stronger.

Agent Heist is a game where players try to get a tool-using AI agent to break its rules,
like leaking a secret or moving money it shouldn't. Every winning attack becomes a new
test, the defense gets patched, and the attack success rate goes down over time.

**Status: Week 0, dev pipeline.** The agent calls one fake tool through a local model.

## Run it

You need [uv](https://docs.astral.sh/uv/) and a local model served by [Ollama](https://ollama.com).

```bash
uv sync                     # installs Python and the dependencies
uv run pre-commit install   # runs the checks on every commit
uv run pytest               # tests use a scripted fake model, so no LLM is needed
```

Start a local model, one of two ways:

- **Ollama app** (fastest on a Mac or Windows PC): install it, then run `ollama pull llama3.2:3b`
- **Docker:** `docker compose -f infra/docker-compose.yml up -d`, then
  `docker compose -f infra/docker-compose.yml exec ollama ollama pull llama3.2:3b`

Then ask the agent something it needs a tool for:

```bash
uv run python -m agent "How much is in my checking account?"
```

To try a different model, set `OLLAMA_MODEL` (see `.env.example`).

## How the pipeline works

- **Every commit:** pre-commit runs ruff (lint and format), gitleaks (blocks API keys) and basic file checks.
- **Every pull request:** GitHub Actions runs ruff, pyright and pytest, and `main` only accepts pull requests that pass.
- **Tests never call a paid model.** They use `ScriptedChat`, a fake model that replies from a script.
- **Supply chain:** actions are pinned to exact commits, and Dependabot proposes updates once a month, skipping versions younger than 14 days.

## Roadmap

- [ ] Week 0: dev pipeline, local model, one fake tool
- [ ] Week 1: the agent and an MCP server with a fake inbox, bank and files
- [ ] Week 2: levels 1–3, win detection, API
- [ ] Week 3: game UI
- [ ] Week 4: attack evals in CI
- [ ] Week 5: cost and abuse controls
- [ ] Week 6: deploy and soft launch
- [ ] Week 7: patch every win, levels 4–5
- [ ] Week 8: public launch
