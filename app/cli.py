"""CLI adapter. Thin layer over the same engine the API uses.

Commands:
  analyze-logs PATH   analyze a JSON log batch (bare array or {"entries": [...]})
  triage PATH         triage an incident (IncidentInput JSON)
  root-cause PATH     rank root causes (RootCauseRequest JSON)
  demo                run all three against the seed data (no file needed)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from app.engine import AnalysisEngine
from app.models import IncidentInput, LogEntry, RootCauseRequest
from app.render import to_text

_LOGS = TypeAdapter(list[LogEntry])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("analyze-logs", "triage", "root-cause"):
        p = sub.add_parser(name)
        p.add_argument("path", help="path to the input JSON file")
        p.add_argument("--format", choices=("json", "text"), default="json",
                       help="output format (default: json)")
    sub.add_parser("demo", help="run all capabilities against the seed data")
    return parser


def main(argv: list[str], engine: AnalysisEngine) -> None:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "analyze-logs":
            entries = _parse_logs(_read_json(args.path))
            _emit(engine.analyze_logs(entries), args.format)
        elif args.command == "triage":
            incident = IncidentInput.model_validate(_read_json(args.path))
            _emit(engine.triage_incident(incident), args.format)
        elif args.command == "root-cause":
            req = RootCauseRequest.model_validate(_read_json(args.path))
            _emit(engine.suggest_root_causes(req.logs, req.alerts, req.incident), args.format)
        elif args.command == "demo":
            _run_demo(engine)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)


def _read_json(path: str):
    text = Path(path).read_text()  # FileNotFoundError bubbles up to main
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def _parse_logs(data) -> list[LogEntry]:
    # Accept either a bare array or an {"entries": [...]} wrapper.
    if isinstance(data, dict) and "entries" in data:
        data = data["entries"]
    return _LOGS.validate_python(data)


def _emit(result, fmt: str = "json") -> None:
    print(to_text(result) if fmt == "text" else result.model_dump_json(indent=2))


def _run_demo(engine: AnalysisEngine) -> None:
    store = getattr(engine, "store", None)
    if store is None:
        raise ValueError("demo requires an engine backed by seed data")

    print("=== analyze-logs (error_cascade batch) ===")
    _emit(engine.analyze_logs(store.log_batches["error_cascade"]), "text")

    incident = IncidentInput(
        title="Stale price order rejections",
        description="Corporate bond orders rejected as stale; market data feed lagging",
        affectedServices=["order-gateway", "matching-engine", "market-data-feed"],
        severity="HIGH",
        occurredAt="2024-01-15T14:35:00Z",
    )
    print("\n=== triage (sample incident) ===")
    _emit(engine.triage_incident(incident), "text")

    print("\n=== root-cause (stale-price scenario) ===")
    _emit(
        engine.suggest_root_causes(
            store.log_batches["error_spike"],
            store.alert_scenarios["stale_price"],
            incident,
        ),
        "text",
    )
