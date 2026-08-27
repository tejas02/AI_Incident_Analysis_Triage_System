"""REST API adapter (FastAPI). Thin layer: validate, call the engine, return.

`create_app(engine)` wires routes to any `AnalysisEngine`, so the deterministic
engine can be swapped for an LLM-backed one without touching this file.

All route metadata here (summaries, descriptions, params) is what populates the
interactive docs at `/docs`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, Query
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.engine import AnalysisEngine
from app.models import (
    IncidentInput,
    LogAnalysis,
    LogEntry,
    RootCauseReport,
    RootCauseRequest,
    TriageResult,
)
from app.observability import configure_logging
from app.render import to_text

# Load the single-page UI once at import; served verbatim at "/".
_UI_HTML = (Path(__file__).parent / "static" / "index.html").read_text()

_API_DESCRIPTION = """\
Deterministic, in-memory incident analysis for a trading platform.

All "AI" is deterministic (no LLM or network calls) behind a single swappable
engine interface, so a real LLM could be plugged in later without changing the
API contract.

### Output format: JSON or human-readable text
Every analysis endpoint returns **JSON by default** (machine- and LLM-friendly).
To get a **human-readable text summary** instead, either:
- add the query param **`?format=text`**, or
- send the header **`Accept: text/plain`**.

`?format=json` (or `Accept: application/json`, or no preference) returns JSON.
An explicit `?format=` always wins over the `Accept` header.

### Endpoints
- `POST /logs/analyze` — error clusters, spike anomalies, summary.
- `POST /incidents/triage` — priority score, investigation start, similar incidents.
- `POST /root-cause` — ranked causes with evidence **plus a `playbook`** of
  start-here steps for the top cause.
- `GET /topology` — service dependency map. `GET /health` — liveness.
- `GET /` — a lightweight browser UI for the three endpoints.
"""

# Shared, self-documenting format controls (reused across the POST routes).
_FORMAT_PARAM = Query(
    default=None,
    description=(
        "Response format. `text` returns a human-readable summary; `json` (default) "
        "returns structured data. If omitted, an `Accept: text/plain` header also "
        "selects text. An explicit value here overrides the `Accept` header."
    ),
)
_ACCEPT_HEADER = Header(
    default=None,
    description=(
        "Standard HTTP header. Send `text/plain` to receive the human-readable text "
        "summary instead of JSON (ignored when `?format=` is provided)."
    ),
)
_DUAL_OUTPUT = "JSON by default; plain text when `?format=text` or `Accept: text/plain`."


def _wants_text(fmt: str | None, accept: str | None) -> bool:
    # Explicit ?format= wins; otherwise honor an `Accept: text/plain` header.
    if fmt:
        return fmt == "text"
    return accept is not None and "text/plain" in accept and "application/json" not in accept


def create_app(engine: AnalysisEngine) -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="AI-Powered Incident Analysis & Triage System",
        description=_API_DESCRIPTION,
        version="1.0.0",
    )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index() -> str:
        # Lightweight browser UI: forms that POST to the endpoints below.
        return _UI_HTML

    @app.get("/health", summary="Liveness check", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/topology",
        summary="Service dependency map",
        description="Returns the `{service: [dependencies]}` graph the analysis uses.",
        tags=["meta"],
    )
    def topology() -> dict[str, list[str]]:
        store = getattr(engine, "store", None)
        return store.topology.as_dict() if store is not None else {}

    @app.post(
        "/logs/analyze",
        response_model=LogAnalysis,
        response_description=_DUAL_OUTPUT,
        summary="Analyze a batch of log entries",
        description=(
            "Groups error logs into clusters (by service + message template), detects "
            "error-rate spikes over 60-second windows, and returns a human-readable "
            "summary with per-stage timings.\n\n"
            "**Body:** a JSON array of log entries. **Output:** " + _DUAL_OUTPUT
        ),
        tags=["analysis"],
    )
    def analyze_logs(
        entries: list[LogEntry],
        format: Literal["json", "text"] | None = _FORMAT_PARAM,
        accept: str | None = _ACCEPT_HEADER,
    ):
        result = engine.analyze_logs(entries)
        return PlainTextResponse(to_text(result)) if _wants_text(format, accept) else result

    @app.post(
        "/incidents/triage",
        response_model=TriageResult,
        response_description=_DUAL_OUTPUT,
        summary="Triage & prioritize an incident",
        description=(
            "Scores priority from severity, number of affected services, time of day "
            "(market hours), and similarity to past high-impact incidents; suggests "
            "which service to check first; and returns similar past incidents with "
            "their root causes and resolutions.\n\n**Output:** " + _DUAL_OUTPUT
        ),
        tags=["analysis"],
    )
    def triage(
        incident: IncidentInput,
        format: Literal["json", "text"] | None = _FORMAT_PARAM,
        accept: str | None = _ACCEPT_HEADER,
    ):
        result = engine.triage_incident(incident)
        return PlainTextResponse(to_text(result)) if _wants_text(format, accept) else result

    @app.post(
        "/root-cause",
        response_model=RootCauseReport,
        response_description=_DUAL_OUTPUT,
        summary="Rank probable root causes",
        description=(
            "Combines active alerts, log clusters/spikes, incident similarity, and the "
            "service topology into a ranked list of probable causes, each with a "
            "confidence score, cited `evidence`, the actual `supportingLogs` (error "
            "entries backing it), and next steps. Also returns a **`playbook`** — an "
            "ordered 'start here' runbook for the top cause.\n\n"
            "**Output:** " + _DUAL_OUTPUT
        ),
        tags=["analysis"],
    )
    def root_cause(
        request: RootCauseRequest,
        format: Literal["json", "text"] | None = _FORMAT_PARAM,
        accept: str | None = _ACCEPT_HEADER,
    ):
        result = engine.suggest_root_causes(request.logs, request.alerts, request.incident)
        return PlainTextResponse(to_text(result)) if _wants_text(format, accept) else result

    return app
