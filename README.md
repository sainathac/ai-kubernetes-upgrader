# AI Kubernetes Upgrader

Standalone Python CLI that answers: **can this cluster be safely upgraded from
`SOURCE_VERSION` to `TARGET_VERSION`?**

It gathers evidence via `kubectl` (against your kind cluster or any reachable
context), runs deterministic compatibility checks (API removals, CRD facts,
controller inventory), then makes one budgeted LLM call that executes the full
17-step upgrade feasibility assessment and writes a Markdown report with a risk
matrix, readiness score, confidence score, and executive summary.

**Assessment only — it never performs an upgrade.**

## Requirements

- Python 3.12+, [uv](https://docs.astral.sh/uv/)
- `kubectl` pointing at a reachable cluster (default: kind `kubs-troubleshoot-cluster`)

## Setup

```bash
uv sync
cp .env.example .env   # then add your LLM_API_KEY
```

## Usage

```bash
uv run k8s-upgrader --source 1.36 --target 1.37
# options:
#   --context <name>   kubectl context override
#   --output <dir>     default: runs/<UTC-timestamp>/
```

Output directory contains `report.md`, `evidence.json`, `verified_findings.json`,
and `raw/` per-command kubectl dumps.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Report produced |
| 1 | Usage error |
| 2 | Cluster/kubectl collection failure (no LLM call) |
| 3 | LLM failure or invalid reply |

## LLM configuration

| Env var | Default |
|---------|---------|
| `LLM_API_KEY` | *(required — no placeholder)* |
| `LLM_BASE_URL` | `https://token-plan-sgp.xiaomimimo.com/v1` |
| `LLM_MODEL` | `mimo-v2.6-flash` |

Any OpenAI-compatible chat-completions endpoint works — swap by env alone.

## Tests

```bash
uv run pytest
uv run ruff check .
```
