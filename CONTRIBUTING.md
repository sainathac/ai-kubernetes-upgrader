# Contributing

## Setup

```bash
uv sync
cp .env.example .env   # add LLM_API_KEY for live runs only; tests never need it
```

## Before pushing

```bash
uv run pytest          # all tests must pass (no cluster or API key required)
uv run ruff check .    # must be clean
```

## Conventions

- **Tests first** for behavior changes — the suite is fully mocked; don't add tests that need a live cluster or real API key.
- **Deterministic over guessed**: facts that must not hallucinate (API removals, CRD versions) belong in Python + `data/api_removals.yaml`, never in prompt text.
- **Never commit `.env`** — only `.env.example` ships.
- Keep the CLI surface stable: exit codes `0/1/2/3` are part of the contract (documented in the README).

## Pull requests

1. Branch from `main`.
2. One concern per PR.
3. Green `pytest` + `ruff` in the description.
