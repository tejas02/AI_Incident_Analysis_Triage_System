# CLAUDE.md

Guidance for Claude when working in this repo. Full requirements live in `AI_SUPPORT_ENGINEER_CHALLENGE.md`; the essentials plus this session's explicit constraints are below.

## What we're building

An **AI-Powered Incident Analysis & Triage System** for a high-volume trading platform (Tradeweb-style). It ingests logs, alerts, and historical incidents and returns AI-assisted analysis to help a support engineer triage and resolve issues faster.

Three capabilities (REST endpoints or CLI commands):
1. **Log Ingestion & Analysis** — batch of structured log entries → error clusters, anomaly detection (error-rate spikes/unusual patterns), human-readable summary.
2. **Incident Triage & Prioritization** — new incident → priority score, investigation starting point, similar past incidents with root causes/resolutions.
3. **Root Cause Suggestion** — logs + active alerts + incident description → ranked probable root causes with confidence scores, supporting evidence, and next steps.

## Hard rules for this project

- **Python.** Must run out of the box with a single simple command: `pip install -r requirements.txt && python main.py`. Do not break that command.
- **Modular, commented, walkable code.** Thin API/CLI layer → service layer (real logic) → in-memory stores + seed data. Small pure functions over clever abstractions. Comment the *why* at each non-obvious step so a reviewer can follow control flow live.
- **No AI / LLM API calls.** All "AI" behavior is deterministic and derived from the **seed data** — pattern matching, keyword extraction, similarity scoring (e.g. Jaccard/cosine over incident text). No API keys, no network calls. Put this logic behind one interface so a real LLM *could* be swapped in later, but ship only the deterministic implementation.
- **In-memory only.** No database or persistence layer; seed data loaded at startup.
- **Logging at every step.** Emit structured log lines as the code runs each stage (ingest → cluster → detect → score → rank), so a support engineer can watch the pipeline live. Use the stdlib `logging` module.
- **Performance profiling.** Identify and record the performance profile of the code — time the main stages (e.g. `time.perf_counter` around each stage, or `cProfile`), log the timings, and be ready to explain hot paths and how you'd improve them.
- **Prompts captured.** Every prompt given to the AI during this session MUST be saved to `PROMPTS.md` at the repo root, in order. Keep it updated as you go.
- **LLM Plugability.** The code should be written where if needed we should be able to plugin any LLM model in the background and make agents work with live data.

## Seed data (graded for realism)

Simulate a real high-volume trading firm like Tradeweb. Include:
- **≥10 historical incidents** — title, description, root cause, resolution, affected services. Use realistic scenarios: stale-price order rejections, matching-engine outages, market-data-feed latency spikes, auth-service failures, resource exhaustion, error cascades, intermittent connectivity, bad deploy/config change.
- **Sample log batches** exhibiting realistic patterns (error cascades, intermittent failures, resource exhaustion).
- **Service topology** — dependency map, e.g. `order-gateway` → `auth-service`, `matching-engine`, `market-data-feed`; `market-data-feed` → `price-engine`; `matching-engine` → `trade-reporting`.

## Data shapes

- **Log entry:** `timestamp` (ISO 8601), `level` (`DEBUG|INFO|WARN|ERROR|FATAL`), `service`, `message`, optional `traceId`.
- **Incident:** `title`, `description`, `affectedServices[]`, `severity` (`LOW|MEDIUM|HIGH|CRITICAL`).
- **Alert:** `service`, `metric`, `threshold`, `currentValue`.
- Service names are kebab-case (`order-gateway`, `matching-engine`, `market-data-feed`).

## Priority scoring factors

Number of affected services, severity, time of day, and similarity to past high-impact incidents. Make it deterministic and monotonic (higher severity / more services → higher score).

## Testing

Use `pytest`. Test behavior, not plumbing: clustering groups the right entries, anomaly detection fires on spikes and stays quiet otherwise, similarity ranking returns expected historical matches, priority scoring is monotonic, root-cause ranking surfaces the correct cause with cited evidence. Determinism means you can assert exact scores/orderings on fixed inputs.

## Before finishing

Run the exact command `pip install -r requirements.txt && python main.py` from a clean state, exercise each capability against the seed data, confirm logs and stage timings print, and confirm `PROMPTS.md` is current.
