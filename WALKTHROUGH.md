# Walkthrough

A plain-language tour of the **AI-Powered Incident Analysis & Triage System** —
what it does, how to run it, every module, every tool, and how each algorithm
works. No prior context needed.

---

## 1. What this is / how to run

This service helps a support engineer on a high-volume trading platform triage
incidents faster. It does three things:

1. **Log analysis** — takes a batch of log entries and returns error *clusters*,
   *anomalies* (error-rate spikes), and a human-readable summary.
2. **Incident triage** — takes a new incident and returns a *priority score*, a
   suggested *service to check first*, and *similar past incidents* with their
   root causes and resolutions.
3. **Root-cause suggestion** — takes logs + active alerts + an incident and
   returns *ranked probable causes* with confidence, supporting evidence
   (including the actual `supportingLogs` that back each cause), next steps, and a
   `playbook` of start-here actions for the top cause.

All "AI" is deterministic stdlib logic (pattern matching + similarity scoring).
There are **no LLM or network calls**.

Run it (any Python 3.10+; use whatever `python3` points at on your machine):

```bash
pip install -r requirements.txt
python main.py          # starts the REST API on http://127.0.0.1:8000
```

Then open **http://127.0.0.1:8000/** for a lightweight web UI (edit the sample
JSON, click a button, see the result), or **http://127.0.0.1:8000/docs** for the
interactive Swagger API docs.

Or use the CLI over the same engine:

```bash
python main.py demo                              # run all three on seed data
python main.py analyze-logs Seed_Data/Logs/error_spike.json
python main.py triage path/to/incident.json
python main.py root-cause path/to/request.json
python main.py analyze-logs Seed_Data/Logs/error_spike.json --format text
```

Every result is available as **JSON (default, machine/LLM-friendly)** or a
**human-readable text summary**: pass `--format text` to any CLI command, or on a
POST endpoint either add `?format=text` or send an `Accept: text/plain` header
(`?format=json` / `Accept: application/json` / no preference → JSON). The
root-cause result also includes a **`playbook`** — an ordered "start here"
runbook for the top suspected cause.

Run the tests:

```bash
pytest -q
```

---

## 2. Tools used and why

| Tool | Role | Why |
|------|------|-----|
| **FastAPI** | REST routing + request validation | Declarative routes; validates JSON bodies against the models for free; auto-generates `/docs`. |
| **uvicorn** | ASGI server | Runs the FastAPI app (`python main.py`). |
| **pydantic v2** | Typed models | One set of models is the contract for the API, CLI, and seed loading; validates data at every trust boundary. |
| **pytest** | Test runner | Behavior tests assert exact clusters/scores/rankings on fixed inputs. |
| **httpx** | HTTP client for tests | Powers FastAPI's `TestClient` in `tests/test_api.py`. |
| stdlib **logging** | Structured stage logs | Emits `stage <name> start/done` lines so the pipeline is watchable live. |
| stdlib **argparse** | CLI parsing | Thin command dispatch, no extra dependency. |
| stdlib **json / pathlib / re / statistics / collections** | Core logic | Clustering, normalization, medians, counting — all hand-written, no ML libraries. |

Everything else (similarity, clustering, spike detection, scoring) is plain
Python, kept small and pure so results are reproducible and testable.

---

## 3. Seed data (`Seed_Data/`)

The seed data simulates a trading firm and is loaded into memory at startup. It
is plain JSON so you can read and edit it directly.

```
Seed_Data/
  topology.json                     # {service: [dependencies]} dependency graph
  Incidents/
    historical_incidents.json       # 20 past incidents (title/description/rootCause/resolution/...)
  Logs/
    error_cascade.json              # cross-service cascade
    error_spike.json                # dense error burst in one minute (stale-price)
    quiet_baseline.json             # near-all-INFO, no errors
    intermittent.json               # sporadic errors, no spike
    resource_exhaustion.json        # escalating errors ending in FATAL
    full_outage.json  reporting_not_persisted.json  rate_limit_429.json  fix_cert_expiry.json
    market_open_surge.json  unredacted_logs.json  price_dns_failure.json  canary_load.json
    rfq_flow.json                   # realistic RFQ trade lifecycle (production-shaped fields)
  Alerts/
    stale_price.json                # breaching feed/staleness alerts
    resource_exhaustion.json        # breaching heap/GC alerts
    full_outage.json  reporting_not_persisted.json  rate_limit_429.json  fix_cert_expiry.json
    market_open_surge.json  unredacted_logs.json  price_dns_failure.json  canary_load.json
```

`DataStore.from_seed()` (in `app/stores.py`) loads it:

- `topology.json` → a `ServiceTopology`.
- Every `*.json` under `Incidents/` → validated `HistoricalIncident` list.
- Every `*.json` under `Logs/` → a batch **keyed by the filename stem**
  (`error_spike.json` → `log_batches["error_spike"]`).
- Every `*.json` under `Alerts/` → a scenario **keyed by the filename stem**.

Adding a new log batch or alert scenario is just dropping a new `*.json` in the
folder — no code change. A missing or malformed file raises a clear error at
startup rather than running with empty data. Every `service` value in every file
must be one of the six services in `topology.json`; `tests/test_seed_data.py`
enforces this.

**Production-shaped fields.** To look like real production logs, many entries
carry extra fields beyond the required `timestamp/level/service/message/traceId`
— e.g. `spanId`, `env`, `region`, `host`, a structured `event` name, and a nested
`data` payload (`rfq_id`, `cusip`, `isin`, `client_id`, `side`, `size_millions`,
`dealer`, `yield`, `price`, `trade_id`, `clearing_house`, …). The Pydantic models
use the default `extra="ignore"`, so these are accepted at load and simply not
surfaced — realism with **zero code change**. `rfq_flow.json` is a full
request-for-quote lifecycle modeled on a real Tradeweb log sample. Alerts add
`id`, `firedAt`, `priority`, `runbookUrl`, `status` and incidents add
`detectedAt`, `ticket`, `owner`, `mttrMinutes` the same way (ignored at load).

---

## 4. Directory map

```
main.py                 # entrypoint: no args -> REST server; args -> CLI
requirements.txt        # dependencies (Python 3.10+)
conftest.py             # puts repo root on sys.path for pytest
PROMPTS.md              # session prompts, in order (project requirement)
WALKTHROUGH.md          # this document
Seed_Data/              # in-memory data, loaded at startup (see section 3)
app/
  __init__.py           # package marker + overview docstring
  models.py             # Pydantic models + enums (the shared contract)
  observability.py      # configure_logging() + stage_timer() (logs + timings)
  similarity.py         # tokenize(), jaccard(), cosine_tf()
  stores.py             # ServiceTopology + DataStore.from_seed()
  engine.py             # AnalysisEngine (interface) + DeterministicEngine
  log_analysis.py       # analyze_logs(): clustering + spikes + summary
  triage.py             # triage_incident(): similarity + priority + start point
  root_cause.py         # suggest_root_causes(): ranked causes + evidence
  api.py                # create_app(engine) -> FastAPI routes
  cli.py                # argparse commands over the engine
  render.py             # plain-text rendering of results (?format=text)
  static/index.html     # single-page web UI served at "/"
tests/
  test_similarity.py    test_log_analysis.py  test_triage.py
  test_root_cause.py    test_seed_data.py     test_api.py    test_render.py
  test_new_scenarios.py
```

---

## 5. Request-to-response flow

Both interfaces are thin adapters over one shared engine:

```mermaid
flowchart LR
  Client -->|HTTP or CLI| Adapter[api.py / cli.py]
  Adapter --> Engine[DeterministicEngine]
  Engine --> Cap[log_analysis / triage / root_cause]
  Cap --> Store[DataStore <- Seed_Data/]
  Cap -->|timed stages + logs| Result[response models]
```

- **API path**: `api.py` validates the JSON body against a model, calls the
  matching `engine` method, and returns the model FastAPI serializes to JSON.
- **CLI path**: `cli.py` reads a JSON file (or builds the `demo` inputs from
  seed), validates it into a model, calls the same `engine` method, and prints
  `model_dump_json(indent=2)`.
- Inside each capability, every stage is wrapped in `stage_timer(...)`, which
  logs `stage <name> start` / `stage <name> done in <ms>ms` and records the
  elapsed milliseconds. Those timings are returned in each response as
  `timingsMs`, so you can see the performance profile per request. The stages
  are: log analysis `ingest → cluster → detect → summarize`; triage
  `similarity → score → investigate`; root cause `alerts → logs → history →
  topology → rank`.

---

## 6. How each algorithm works, in plain English

### Similarity (`similarity.py`)
- `tokenize` lowercases text, keeps alphanumeric words, drops common stopwords
  and very short tokens, and folds a single trailing `s` (so "rejection" and
  "rejections" match).
- `jaccard(a, b)` = size of intersection ÷ size of union of two sets — used to
  compare *affected-service* sets.
- `cosine_tf(a, b)` = cosine similarity of word-frequency vectors — used to
  compare incident *text*.

### Log clustering (`log_analysis.py`)
- Only `ERROR`/`FATAL` entries are clustered.
- `normalize_message` turns a concrete message into a template by masking
  timestamps (`<ts>`), long hex ids (`<id>`), numbers (`<n>`), and quoted spans
  (`<val>`). Messages differing only by ids/numbers collapse to the same
  template.
- Entries are grouped by `(service, template)`. Each cluster reports its count,
  a representative message (most frequent, earliest on ties), the highest
  severity seen, the first/last timestamp, and up to three sample trace ids.
  Clusters are sorted by count (largest first).

### Spike detection (`log_analysis.py`)
- Errors are bucketed into **60-second** windows per service.
- A service's **baseline** is the median of its per-bucket error counts over the
  buckets it was active in (quiet buckets pull the baseline down).
- A bucket is a spike when it has **≥ 5 errors AND ≥ 3 × max(baseline, 1)**.
  Contiguous spike buckets merge into one anomaly window. A global (`"*"`)
  aggregate is added only when more than one service produced errors.

### Priority score (`triage.py`)
Deterministic and monotonic. `priorityScore = base + bonuses`, capped at 100:

| Factor | Value |
|--------|-------|
| Severity base | LOW 15, MEDIUM 35, HIGH 55, CRITICAL 75 |
| Affected services | `min((count − 1) × 3, 12)` |
| Time of day | +8 during market hours (13:00–21:00 UTC), else 0 |
| Similarity to past high-impact incidents | `min(round(5 × topSim), 5)` |

Bands: `≥80 CRITICAL, ≥60 HIGH, ≥35 MEDIUM, else LOW`. Higher severity or more
services always yields a higher (or equal) score.

### Similarity matching + investigation start (`triage.py`)
- Each historical incident scores `0.7 × textCosine + 0.3 × serviceJaccard`;
  the top 3 (≥ 0.05) are returned.
- The **service to check first** is the affected service the most other affected
  services transitively depend on (the likely cascade origin), breaking ties by
  greater dependency depth then alphabetically — computed by
  `ServiceTopology.most_depended_upon`.

### Root-cause ranking (`root_cause.py`)
Each service accumulates a confidence from four independent signals, then
services are ranked and the top 5 returned with merged evidence:

| Signal | Contribution |
|--------|--------------|
| Breaching alert | `0.40 × min(1, (current − threshold) / threshold)` (strongest per service) |
| Error log cluster | `0.35 × min(1, largestClusterCount / 20)`, **+0.10** if the service is in a spike |
| Similar past incident | `0.35 × topSimilarity` (if ≥ 0.20), attributed to that incident's origin service; sets `relatedIncidentId` |
| Topology origin | **+0.15** to the deepest dependency among services producing errors |

Confidence is capped at 1.0. The dominant signal names the cause; next steps
come from a per-service table.

---

## 7. The LLM seam

`app/engine.py` defines the interface `AnalysisEngine` with three methods:
`analyze_logs`, `triage_incident`, `suggest_root_causes`. The shipped
`DeterministicEngine` implements them with the stdlib logic above.

To plug in a real LLM later, write `class LlmEngine(AnalysisEngine)` implementing
the same three methods (it can call a model, then still return the same response
models), and change the **one line** in `main.py` that constructs the engine:

```python
engine = DeterministicEngine(DataStore.from_seed())   # -> LlmEngine(...)
```

The API, CLI, and response models are unchanged — they depend only on the
interface, so nothing else in the codebase needs to move. This is the single
point of pluggability.

---

## 8. Testing

Run `pytest -q` from the repo root. What each file defends:

- **test_similarity.py** — `jaccard`/`cosine_tf` values and tokenizer behavior
  (stopwords dropped, plural folding).
- **test_seed_data.py** — seed invariants: ≥10 incidents with unique ids, every
  referenced service exists in the topology, valid enums, expected batches and
  the `stale_price` scenario present, `error_spike` has a burst / `quiet_baseline`
  has none, and topology transitivity.
- **test_log_analysis.py** — normalization masks numbers/ids; errors cluster by
  service+template with correct counts; `byLevel` totals; a dense burst raises an
  `error_spike`; the quiet batch stays silent; the intermittent batch clusters
  but does not spike.
- **test_triage.py** — a stale-price query ranks `INC-001` first; priority is
  strictly increasing in severity; more services raises the score; band
  boundaries (34/35, 59/60, 79/80); the suggested service is the dependency
  origin.
- **test_root_cause.py** — the stale-price scenario ranks `market-data-feed` top
  with the alert and a log cluster cited and a related incident id; a no-signal
  input yields no causes.
- **test_api.py** — each endpoint returns 200 with the expected shape over seed
  data; a malformed body returns 422; `?format=text` / `Accept: text/plain` return plain text.
- **test_render.py** — the text renderers produce the expected headers and put
  supporting logs before the playbook.
- **test_new_scenarios.py** — the extended incidents (INC-013..INC-020) resolve
  correctly: a 429 query matches INC-015, the reporting-not-persisted scenario
  ranks `trade-reporting`, the DNS scenario ranks `price-engine`, and the
  canonical stale-price query still ranks INC-001 first (regression guard).
