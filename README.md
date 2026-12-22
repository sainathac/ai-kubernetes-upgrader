# AI Kubernetes Upgrader

> Can your cluster survive the upgrade? Ask before you drain — evidence-based Kubernetes upgrade feasibility reports.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-Astral-DE5F37?logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Tests](https://img.shields.io/badge/tests-21%20passing-brightgreen)](tests)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.34--1.37-326CE5?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![kind](https://img.shields.io/badge/kind-FF6F00?logo=kubernetes&logoColor=white)](https://kind.sigs.k8s.io/)
[![ruff](https://img.shields.io/badge/ruff-F7F7F8?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)

A standalone Python CLI that answers one question with evidence: **can this Kubernetes cluster be safely upgraded from `SOURCE_VERSION` to `TARGET_VERSION`?**

It gathers cluster state via **kubectl**, runs **deterministic compatibility checks** where facts must never be guessed (API removals against a bundled 1.22–1.32 deprecation table, CRD storage/conversion facts, controller inventory), then makes **one budgeted LLM call** that executes a 17-step senior-engineer assessment and writes a Markdown report — risk matrix, readiness score, confidence score, executive summary, and a mandatory what-will-break / when / impact / severity / remediation block for every incompatibility.

**Assessment only — it never performs an upgrade.**

## Features

- **Evidence collection** — 34 kubectl commands covering workloads, CRDs, webhooks, storage, networking, and removed-API-prone kinds; per-command failures recorded as evidence, never faked
- **Deterministic API scanning** — removed/deprecated API findings (CRITICAL with Namespace/Object/Kind/API/Removal/Impact/Action) computed from a bundled table, not LLM opinion
- **One budgeted LLM call** — 600s wall-clock budget, one retry only if budget remains; fail-fast on missing key (no placeholder seeds)
- **Enforced report contract** — `UPGRADE DECISION`, `READINESS SCORE`, `CONFIDENCE` required or exit 3; scores validated 0–100
- **Honest confidence** — unknowns (missing metrics-server, unavailable release notes) drag the confidence score down; it never exceeds available evidence
- **Exit-code contract** — `0` report · `1` usage · `2` cluster unreachable (no LLM call) · `3` LLM failure

## Architecture

```text
k8s-upgrader --source X --target Y
        │
        ▼
  collector.py ── kubectl (34 commands) ── raw/ + evidence.json
        │
        ▼
  deterministic analyzers
  ├── api_removals.py   bundled 1.22–1.32 table → CRITICAL/WARNING findings
  ├── crd_analysis.py   storage version, conversion webhooks
  ├── controllers.py    23 known-operator catalog matcher
  └── pressure.py       resource-pressure summary
        │
        ▼
  report.py ── prompts/assessment-prompt.md + evidence + findings
        │
        ▼
  llm.py (OpenAI-compatible, 600s budget) → report.md
```

## Quickstart

```bash
git clone https://github.com/sainathac/ai-kubernetes-upgrader.git
cd ai-kubernetes-upgrader
uv sync
cp .env.example .env   # add your LLM_API_KEY

uv run k8s-upgrader --source 1.34 --target 1.37
```

## Example output

```text
UPGRADE DECISION:
CONDITIONAL

READINESS SCORE:
78/100

CONFIDENCE:
68%

HIGH RISKS:
- kindnetd CNI is a pre-release alpha image; compatibility with Kubernetes 1.37 unverified.
- Upgrade spans THREE minor versions; skipping steps violates kubelet skew policy (±1 minor).
```

Full report lands at `runs/<timestamp>/report.md` alongside `evidence.json`, `verified_findings.json`, and per-command `raw/` dumps.

## Tech stack

| Component | Choice |
|---|---|
| Language | Python 3.12+ |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| HTTP | httpx |
| Models | pydantic |
| YAML | PyYAML |
| Tests / lint | pytest · ruff |
| Cluster access | kubectl subprocess (no Kubernetes SDK) |
| LLM | Any OpenAI-compatible chat-completions endpoint (env-configured) |

## Project structure

```text
AI Kubernetes Upgrader/
├── prompts/assessment-prompt.md     # 17-step source prompt (system prompt)
├── src/k8s_upgrader/
│   ├── cli.py                       # argparse, orchestration, exit codes
│   ├── collector.py                 # kubectl runner + evidence compaction
│   ├── api_removals.py              # deterministic removal/deprecation scan
│   ├── crd_analysis.py              # CRD version/conversion facts
│   ├── controllers.py               # known-controller catalog matcher
│   ├── pressure.py                  # resource-pressure summary
│   ├── llm.py                       # budgeted chat-completions client
│   ├── report.py                    # prompt assembly, validation, output
│   └── data/api_removals.yaml       # bundled deprecation table (1.22–1.32)
└── tests/                           # 21 tests, fully mocked (no cluster needed)
```

## Configuration

| Env var | Default | Notes |
|---|---|---|
| `LLM_API_KEY` | *(required)* | Fail-fast if unset — no placeholder key |
| `LLM_BASE_URL` | `https://token-plan-sgp.xiaomimimo.com/v1` | Any OpenAI-compatible endpoint |
| `LLM_MODEL` | `mimo-v2.6-flash` | Swap via env alone |

CLI flags: `--source` / `--target` (required), `--context` (kubectl context), `--output` (default `runs/<UTC-timestamp>/`).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) — `uv sync`, `uv run pytest`, `uv run ruff check .` before pushing.

## Maintainers

[@sainathac](https://github.com/sainathac)
