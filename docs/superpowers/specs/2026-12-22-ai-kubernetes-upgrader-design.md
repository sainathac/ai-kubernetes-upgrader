# Design: AI Kubernetes Upgrader — Upgrade Feasibility Assessment CLI

Date: 2026-12-22
Status: awaiting approval
Scope: whole project (v1)

## Intent

A standalone Python CLI that answers one question with evidence: **can this
Kubernetes cluster be safely upgraded from `SOURCE_VERSION` to `TARGET_VERSION`?**

It gathers cluster evidence via `kubectl` against the existing kind cluster
(`kubs-troubleshoot-cluster`), runs deterministic compatibility checks where
facts must not be guessed (API removals, CRD version facts), then hands
everything to an LLM in one budgeted call. The LLM executes the full
17-step assessment methodology (the project's source prompt: release-note
review, controller/CRD/webhook/networking/storage/security/runtime
compatibility, upgrade simulation, failure scenarios) and returns a Markdown
report in the prompt's mandated format: risk matrix, readiness score,
confidence score, executive summary, and the mandatory
what-will-break / when / impact / severity / remediation disclosure for every
incompatibility.

Source prompt (the spec series this project implements):
`prompts/assessment-prompt.md` — the "Kubernetes Upgrade Feasibility,
Compatibility, and Risk Assessment" instructions, verbatim, with
`<SOURCE_VERSION>` / `<TARGET_VERSION>` placeholders filled at runtime.

## Goals (verifiable)

1. `k8s-upgrader --source 1.36 --target 1.37` against the kind cluster
   produces `report.md` containing every section the prompt mandates:
   `UPGRADE DECISION`, `READINESS SCORE`, `CONFIDENCE`, risk matrix table,
   and the executive summary block — verified by section-header assertions
   in tests.
2. An object using an API removed between source and target (e.g. a
   `policy/v1beta1` PodSecurityPolicy while targeting ≥1.25) is reported as
   **CRITICAL** with Namespace/Object/Current API/Removal Version/Impact/
   Required Action — produced deterministically from the bundled removal
   table, not from LLM opinion. Test: fixture evidence → exact finding.
3. Missing evidence never becomes fake evidence: any `kubectl` command that
   fails is recorded as an error in the evidence bundle; a missing LLM API
   key fails fast with a clear message; an unreachable cluster exits with a
   distinct code. Test: mocked failures → correct exit codes, no LLM call
   on empty evidence.
4. LLM calls respect a hard budget (one 120 s attempt, one retry only if
   budget remains) and never log or echo the API key. Test: mocked clock /
   responses → retry and timeout behavior.
5. `pytest` green and `ruff check` clean from a fresh `uv sync`.

## Non-goals / anti-goals (v1)

- **Never performs an upgrade.** Assessment only — no `kubectl drain`,
  no control-plane changes, no node operations. The word "Upgrader" is the
  product name, not an automation promise.
- No web UI, no database, no auth, no InsForge, no realtime, no history.
- No Kubernetes Python SDK — `kubectl` via subprocess (matches sibling
  project; the cluster already trusts the local kubectl).
- No adaptive agentic loop (approach C rejected): the source prompt
  enumerates every command, so a fixed pipeline executes it with full
  fidelity.
- No web fetching of release notes in v1: API-removal facts come from the
  bundled, verified table; release-note *judgment* comes from model
  knowledge, and the confidence score must reflect that.
- No `--skip-llm` mode, no multi-cluster orchestration, no streaming.

## Constraints

- Stack (standing Python defaults): **uv, Python 3.12+, httpx, pydantic,
  pytest, ruff**. No new framework.
- Cluster: kind `kubs-troubleshoot-cluster`, current context
  `kind-kubs-troubleshoot-cluster`, server v1.37.0. `--context` flag
  overrides; `KUBECONFIG` respected by kubectl itself.
- LLM: OpenAI-compatible `POST {base}/chat/completions` via httpx.
  Env: `LLM_API_KEY` (required — fail fast, never seed a placeholder),
  `LLM_BASE_URL` (default `https://token-plan-sgp.xiaomimimo.com/v1`),
  `LLM_MODEL` (default `mimo-v2.6-flash`). Key also readable from a local
  `.env` (never committed; `.env.example` committed with empty key).
  **My call, flagged for confirmation:** defaults reuse the sibling
  project's MiMo endpoint (user asked for "a different llm" than OpenAI;
  provider is swappable by env alone). If the user names a different
  provider (e.g. Anthropic native API), only `llm.py` changes.
- Secrets never appear in logs, errors, evidence files, or reports.
- Report output is local Markdown — stdout plus `report.md`.

## Approaches (decided)

1. **Evidence collector + deterministic analyzers + one budgeted LLM report
   writer (CHOSEN — "A")** — the source prompt splits into a fixed
   `kubectl` checklist (Steps 1–4, 10, 14, 15) and judgment work (Steps
   5–9, 11–13, 16–17, scoring, executive summary). The collector runs the
   checklist literally; facts that must not hallucinate (API removals, CRD
   served/storage versions, conversion-webhook presence, controller
   inventory) are computed in Python from evidence plus a bundled data
   table; the LLM receives compacted evidence + verified findings + the
   source prompt and writes the assessment. Matches the sibling project's
   proven evidence→one-call pattern.
2. **Fully deterministic rule engine (rejected — "B")** — the prompt
   explicitly demands reasoning over unknowns ("if compatibility cannot be
   confirmed, classify it as a risk", confidence bounded by evidence,
   release-note review). Lookup tables cannot produce that; maintaining
   controller support matrices would rot within a release cycle.
3. **Agentic tool-use loop (rejected — "C")** — "You are acting as…"
   is persona voice; every command in the prompt is pre-enumerated, so an
   adaptive loop adds unpredictability and test surface without adding
   fidelity.

## Architecture

```text
k8s-upgrader --source X --target Y [--context C] [--output DIR]
        │
        ▼
┌ collector.py ────────────────────────────────────────────┐
│ subprocess kubectl (prompt-enumerated commands + storage/ │
│ network extras required by Steps 11–12); each command's   │
│ stdout/stderr recorded — failure = error entry, not abort  │
│ (except: kubectl missing / cluster unreachable → exit 2)   │
└───────────────────────────────────────────────────────────┘
        │  raw/ stdout dumps + evidence.json (pydantic models)
        ▼
┌ deterministic analyzers ─────────────────────────────────┐
│ api_removals.py  — scan evidence objects against          │
│   data/api_removals.yaml (verified removal/deprecation    │
│   table, coverage 1.22–1.40) → CRITICAL/WARNING findings  │
│ crd_analysis.py  — storage version, served versions,      │
│   conversion strategy/webhook facts per CRD               │
│ controllers.py   — match deploy/sts/ds names+images       │
│   against the prompt's known-controller catalog           │
│ pressure.py      — node/pod resource-pressure summary     │
└──────────────────────────────────────────────────────────┘
        │  verified_findings.json (facts, marked "Verified")
        ▼
┌ report.py ───────────────────────────────────────────────┐
│ assemble: prompts/assessment-prompt.md (placeholders      │
│ filled) + compacted evidence + verified findings →        │
│ single chat-completions call (llm.py, 120 s budget,       │
│ one retry) → validate required section headers →          │
│ report.md + stdout; raw reply saved alongside on failure  │
└───────────────────────────────────────────────────────────┘
```

## Parts (decisions as decided)

**CLI surface** (argparse, single command, no subcommands):

```text
k8s-upgrader --source <ver> --target <ver>
             [--context <kube-context>] [--output <dir>]
```

- `--source` / `--target` required (prompt's placeholders — no silent
  defaults).
- `--output` defaults to `./runs/<UTC-timestamp>/` containing `raw/`,
  `evidence.json`, `verified_findings.json`, `report.md`.
- Exit codes: `0` report produced; `1` usage error; `2` cluster/kubectl
  collection failure (no LLM call); `3` LLM failure or invalid reply.
- `--version` prints package version.

**Collector command set** (superset of the prompt's enumeration):

- Prompt-enumerated: `version`, `cluster-info`, `get nodes -o wide`,
  `get ns`, `api-resources`, `get apiservices`, `get all -A`,
  `get deploy|sts|ds|jobs|cronjobs -A`, `get crd`, `get crd -o yaml`,
  `get validatingwebhookconfigurations`,
  `get mutatingwebhookconfigurations`, `get nodes -o yaml`,
  `top nodes`, `top pods -A`.
- My-call additions (Steps 11–12 reference them but the prompt's command
  list omits them): `get sc`, `get pv`, `get pvc -A`, `get netpol -A`,
  `get ingress -A`, `get hpa -A`, `get pdb -A`.
- `kubectl top` is expected to fail on a bare kind cluster (no
  metrics-server) — recorded as an evidence error that lowers confidence,
  never retried or faked.

**Evidence compaction** (single LLM call must fit): per-list outputs
truncated to first N entries + total count; `crd -o yaml`, `api-resources`,
and webhook configs passed through in full (they are the critical path);
node `yaml` reduced to status.capacity/version/runtime fields. Compaction
is deterministic and logged in the evidence file.

**Bundled data** `data/api_removals.yaml` — entries `{api_group/version,
kind, removed_in, deprecated_in?, migration_hint}` for the documented
Kubernetes removals across 1.22–1.40, transcribed during implementation
from the official deprecated-API migration guide (verified, not recalled
from model memory). The analyzer flags any evidence object whose
`apiVersion` has `removed_in` in `(source, target]` as CRITICAL, and
`deprecated_in` in range as WARNING. Unknown source/target pairs outside
the table range still run; the report must say so and the confidence score
drops.

**LLM contract** — the source prompt is the system prompt verbatim;
evidence and verified findings are injected as a delimited user message.
The reply must contain the mandated section headers (asserted after
trimming); a reply missing `UPGRADE DECISION` or `READINESS SCORE` fails
with exit 3 and the raw reply saved for inspection. No JSON mode, no
regex-scraped fields — the prompt's output is Markdown by design.

**Report validation** (light, by design): required headers present +
readiness/confidence scores parseable as numbers in range. Everything else
is the LLM's prose.

## Test strategy (goal-driven)

| Goal | Test |
|---|---|
| Removed-API object → CRITICAL finding with all six fields | `test_api_removals.py` with fixture evidence containing a `policy/v1beta1` PSP; target ≥1.25 |
| Collection failures recorded, not fatal | `test_collector.py` with mocked subprocess: one command exits 1 → error entry, others succeed |
| Cluster down → exit 2, no LLM call | `test_cli.py` mocked kubectl unreachable → `SystemExit(2)`, LLM mock asserts zero calls |
| Missing API key → fail fast, no placeholder | `test_llm.py` unset `LLM_API_KEY` → clear error, no request |
| Budget: one attempt, retry only with budget left | `test_llm.py` mocked httpx: 500 then 200 → second call; timeout with no budget → exit 3 |
| Report contains all mandated sections | `test_report.py` canned full reply → passes validation; reply missing `READINESS SCORE` → exit 3 |
| End-to-end with mocks | `test_cli.py` full pipeline, kubectl + LLM mocked → `report.md` written, exit 0 |
| Live smoke (manual, not CI) | run against real kind cluster with real key; confirm report renders |

Fixtures: one captured evidence bundle from the live kind cluster (frozen
at implementation time) checked into `tests/fixtures/` so tests never need
a cluster.

## File map

```text
AI Kubernetes Upgrader/
├── README.md                 # what it does, install, usage, exit codes
├── CONTRIBUTING.md           # uv/pytest/ruff workflow (sibling style)
├── .gitignore                # .env, runs/, __pycache__, dist/, .venv
├── .env.example              # LLM_API_KEY= (empty), LLM_BASE_URL, LLM_MODEL
├── pyproject.toml            # uv project, console script k8s-upgrader
├── prompts/
│   └── assessment-prompt.md  # source prompt verbatim (placeholders intact)
├── src/k8s_upgrader/
│   ├── __init__.py           # __version__
│   ├── cli.py                # argparse, orchestration, exit codes
│   ├── models.py             # pydantic: CommandResult, Evidence, Finding
│   ├── collector.py          # kubectl subprocess runner + compaction
│   ├── api_removals.py       # removal/deprecation scanner
│   ├── crd_analysis.py       # CRD version/conversion facts
│   ├── controllers.py        # known-controller catalog matcher
│   ├── pressure.py           # resource-pressure summary
│   ├── llm.py                # budgeted chat-completions client
│   ├── report.py             # prompt assembly, call, validation, write
│   └── data/api_removals.yaml
├── tests/
│   ├── fixtures/             # frozen evidence bundle from kind cluster
│   ├── test_api_removals.py
│   ├── test_collector.py
│   ├── test_llm.py
│   ├── test_report.py
│   └── test_cli.py
└── docs/superpowers/specs/
    └── 2026-12-22-ai-kubernetes-upgrader-design.md   # this document
```

## What's left to the builder

Implementation order and task breakdown live in the plan (written after
this doc is approved): data table transcription with verification, module
build order, fixture capture, and the exact section-header assertions.
Open item for the user: confirm the LLM provider/endpoint defaults above.
