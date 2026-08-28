# AI-Powered Incident Analysis & Triage System

> Deterministic, in-memory incident analysis and triage for a high-volume,
> Tradeweb-style fixed-income trading platform — a REST API **and** a CLI over one
> shared engine. No LLM API keys, no network calls, runs out of the box.

## Project Description

During a production incident a support engineer needs answers fast. This service
ingests **logs, active alerts, and historical incidents** and returns AI-assisted
analysis across three capabilities:

1. **Log Ingestion & Analysis** — groups errors into clusters, detects error-rate
   spikes, and writes a human-readable summary.
2. **Incident Triage & Prioritization** — computes a deterministic priority score,
   suggests which service to check first, and returns similar past incidents with
   their root causes and resolutions.
3. **Root Cause Suggestion** — combines alerts, log clusters, incident similarity,
   and service topology into a ranked list of probable causes with confidence
   scores, cited evidence, the actual supporting logs, and a start-here **playbook**.

Design highlights:

- **All "AI" is deterministic** (pattern matching + Jaccard/cosine similarity) behind
  a single swappable `AnalysisEngine` interface — a real LLM can be plugged in later
  without changing the API contract. No API keys, no network.
- **In-memory only** — realistic seed data (`Seed_Data/`) is loaded at startup; no database.
- **Observability** — every pipeline stage is logged and timed (`timingsMs` in each response).
- **Dual output** — every endpoint returns JSON (default) or a human-readable text summary.
- **Tested** — `pytest` behavior tests for clustering, spike detection, similarity
  ranking, priority monotonicity, and root-cause evidence.

## Table of Contents

- [Project Description](#project-description)
- [Installation / Getting Started](#installation--getting-started)
  - [Prerequisites](#prerequisites)
  - [1. Get the code & create a virtual environment](#1-get-the-code--create-a-virtual-environment)
  - [2. Install and run](#2-install-and-run)
  - [3. Run via the CLI](#3-run-via-the-cli)
- [Using the API](#using-the-api)
- [Testing](#testing)
- [Project Structure & Docs](#project-structure--docs)

## Installation / Getting Started

### Prerequisites

- **Python 3.10+** (any recent `python3`; no specific micro-version required).
- macOS / Linux / WSL. A working `python3` on your `PATH`.

### 1. Get the code & create a virtual environment (recommended)

A virtual environment keeps dependencies isolated so the one-command setup below
works cleanly on any machine.

```bash
git clone https://github.com/tejas02/AI_Incident_Analysis_Triage_System.git
cd AI_Incident_Analysis_Triage_System
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
```

Your prompt now shows `(.venv)`, and `python` / `pip` point inside it. Leave the
environment later with `deactivate`.

### 2. Install and run

Inside the venv, the project runs with the single command from the brief:

```bash
pip install -r requirements.txt && python main.py
```

You'll see a startup banner and `Uvicorn running on http://127.0.0.1:8000`.
Open in a browser:

- **Web UI:** <http://127.0.0.1:8000/> — simple forms to try each endpoint.
- **Interactive API docs (Swagger):** <http://127.0.0.1:8000/docs>
- **Health check:** <http://127.0.0.1:8000/health>

Change the port with `PORT=8001 python main.py`.

> Inside an activated venv, `pip` and `python` are the venv's, so the exact command
> above works as-is. If you are **not** using a venv, call them as
> `python3 -m pip install -r requirements.txt && python3 main.py` so both resolve
> to the same interpreter.

### 3. Run via the CLI

The CLI uses the same engine — no server needed.

```bash
python main.py demo                                   # run all three capabilities on seed data
python main.py analyze-logs Seed_Data/Logs/error_spike.json
python main.py triage path/to/incident.json
python main.py root-cause path/to/request.json

# add --format text for a human-readable summary instead of JSON:
python main.py analyze-logs Seed_Data/Logs/error_spike.json --format text
```

Root cause needs **logs + active alerts + an incident** together, so build a
request file and run it:

```bash
cat > /tmp/root_cause_request.json <<'JSON'
{
  "logs": [
    {"timestamp": "2024-01-15T14:30:05Z", "level": "ERROR", "service": "market-data-feed", "message": "Stale price detected for instrument BOND-1001, age 5200ms exceeds 1000ms threshold"},
    {"timestamp": "2024-01-15T14:30:10Z", "level": "ERROR", "service": "market-data-feed", "message": "Stale price detected for instrument BOND-1002, age 5310ms exceeds 1000ms threshold"}
  ],
  "alerts": [
    {"service": "market-data-feed", "metric": "feed_latency_ms", "threshold": 1000, "currentValue": 5200}
  ],
  "incident": {
    "title": "Stale price order rejections",
    "description": "orders rejected as stale; market data feed serving old quotes",
    "affectedServices": ["order-gateway", "market-data-feed"],
    "severity": "HIGH"
  }
}
JSON

python main.py root-cause /tmp/root_cause_request.json                 # JSON
python main.py root-cause /tmp/root_cause_request.json --format text   # human-readable + playbook
```

## Using the API

All analysis endpoints accept `POST` with a JSON body and return **JSON by default**.
For a **human-readable text** response, add `?format=text` or send `Accept: text/plain`.

| Method & path | Purpose |
|---|---|
| `POST /logs/analyze` | Analyze a batch of log entries (clusters, spikes, summary) |
| `POST /incidents/triage` | Priority score, investigation start, similar incidents |
| `POST /root-cause` | Ranked causes with confidence, evidence, supporting logs, playbook |
| `GET /topology` | Service dependency map |
| `GET /health` | Liveness check |
| `GET /` | Lightweight web UI |

Examples (with the server running):

```bash
# Health
curl -s localhost:8000/health

# Log analysis — post a seed batch directly (JSON)
curl -s -X POST localhost:8000/logs/analyze \
  -H 'content-type: application/json' \
  -d @Seed_Data/Logs/error_spike.json

# Same, but human-readable text
curl -s -X POST 'localhost:8000/logs/analyze?format=text' \
  -H 'content-type: application/json' \
  -d @Seed_Data/Logs/error_spike.json

# Incident triage
curl -s -X POST localhost:8000/incidents/triage \
  -H 'content-type: application/json' \
  -d '{"title":"Stale price order rejections",
       "description":"orders rejected as stale; market data feed serving old quotes",
       "affectedServices":["order-gateway","matching-engine","market-data-feed"],
       "severity":"HIGH","occurredAt":"2024-01-15T14:35:00Z"}'
```

## Testing

```bash
pytest -q
```

Tests assert observable behavior: clustering groups the right errors, spike
detection fires on a burst and stays quiet otherwise, similarity ranking returns
the expected historical match, priority scoring is monotonic, and root-cause
surfaces the correct service with cited evidence.

## Project Structure & Docs

```
main.py            # entrypoint: no args -> REST API; args -> CLI
app/               # models, engine (LLM seam), capabilities, api, cli, render
Seed_Data/         # in-memory seed: topology.json, Incidents/, Logs/, Alerts/
tests/             # pytest behavior tests
WALKTHROUGH.md     # plain-language explanation of every module + algorithm
docs/diagrams/     # slide-ready architecture & logic diagrams (SVG + Mermaid)
PROMPTS.md         # session prompts (project requirement)
```

- **Deep dive:** see [`WALKTHROUGH.md`](WALKTHROUGH.md) for how each module and
  algorithm (clustering, spike detection, Jaccard/cosine similarity, priority
  scoring, root-cause ranking) works and why.
- **Diagrams:** see [`docs/diagrams/`](docs/diagrams/) for the code flow, function
  call graph, and confidence-score derivation.
