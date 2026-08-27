"""Capability 3 — Root cause suggestion.

Combines four independent signals into a per-service confidence score, then ranks
the likeliest root causes with the evidence that justified each:

  * breaching alerts        (weight up to 0.40)
  * error log clusters/spikes (weight up to 0.45)
  * similarity to past incidents (weight up to 0.35)
  * dependency topology origin  (weight 0.15)

Deterministic: the same logs/alerts/incident always produce the same ranking.
"""

from __future__ import annotations

import logging
from collections import defaultdict

from app.log_analysis import analyze_logs
from app.models import (
    Alert,
    IncidentInput,
    LogEntry,
    LogLevel,
    RootCauseReport,
    RootCauseSuggestion,
)
from app.observability import stage_timer
from app.stores import DataStore
from app.triage import rank_incidents

logger = logging.getLogger(__name__)

_ALERT_WEIGHT = 0.4
_LOG_CLUSTER_WEIGHT = 0.35
_LOG_CLUSTER_SATURATION = 20  # cluster size that reaches full log weight
_SPIKE_BONUS = 0.1
_MAX_SUPPORTING_LOGS = 5  # actual error entries cited per cause
_HISTORY_WEIGHT = 0.35
_HISTORY_MIN_SIM = 0.2
_TOPOLOGY_BONUS = 0.15
_ERROR_LEVELS = {LogLevel.ERROR, LogLevel.FATAL}

# Concrete remediation steps per service; generic fallback covers the rest.
NEXT_STEPS_BY_SERVICE = {
    "market-data-feed": [
        "Verify the price-engine subscription is live and quotes are fresh",
        "Restart the feed handler if quote age exceeds the staleness threshold",
    ],
    "price-engine": [
        "Check reference data freshness and force a reload if stale",
        "Inspect GC/CPU pauses that could delay quote computation",
    ],
    "matching-engine": [
        "Check heap/thread-pool utilization and recent order volume",
        "Review the latest deploy for order-book regressions",
    ],
    "order-gateway": [
        "Inspect upstream dependencies (auth, matching, market data) for failures",
        "Confirm routing configuration points at the correct endpoints",
    ],
    "auth-service": [
        "Check certificate expiry and token validation error rates",
        "Verify the auth database connection pool is not saturated",
    ],
    "trade-reporting": [
        "Check reporting database connectivity and write latency",
        "Inspect batch job progress against the regulatory deadline",
    ],
}
_GENERIC_STEPS = ["Review recent deploys/config changes", "Correlate error logs with active alerts"]

_CAUSE_LABELS = {
    "alert": "Metric threshold breach",
    "logs": "Error surge in service logs",
    "history": "Recurrence of a known incident",
    "topology": "Upstream dependency cascade origin",
}


def suggest_root_causes(
    store: DataStore, logs: list[LogEntry], alerts: list[Alert], incident: IncidentInput
) -> RootCauseReport:
    timings: dict[str, float] = {}
    # Per service: contribution from each signal + accumulated evidence.
    acc: dict[str, dict] = defaultdict(
        lambda: {"alert": 0.0, "logs": 0.0, "history": 0.0, "topology": 0.0,
                 "evidence": [], "related": None, "logs_entries": []}
    )

    with stage_timer("alerts", timings, logger):
        for a in alerts:
            if a.currentValue <= a.threshold:
                continue  # not breaching
            ratio = 1.0 if a.threshold <= 0 else min(1.0, (a.currentValue - a.threshold) / a.threshold)
            contrib = _ALERT_WEIGHT * ratio
            entry = acc[a.service]
            entry["alert"] = max(entry["alert"], contrib)  # strongest alert wins
            entry["evidence"].append(
                f"{a.metric} {a.currentValue} exceeds threshold {a.threshold} on {a.service}"
            )

    with stage_timer("logs", timings, logger):
        analysis = analyze_logs(store, logs)
        # Actual ERROR/FATAL entries per service, cited as supporting data.
        logs_by_service: dict[str, list[LogEntry]] = defaultdict(list)
        for e in logs:
            if e.level in _ERROR_LEVELS:
                logs_by_service[e.service].append(e)
        largest_by_service: dict[str, tuple[int, str]] = {}
        for c in analysis.clusters:
            best = largest_by_service.get(c.service)
            if best is None or c.count > best[0]:
                largest_by_service[c.service] = (c.count, c.representativeMessage)
        spiking = {a.service for a in analysis.anomalies if a.type == "error_spike"}
        for svc, (count, message) in largest_by_service.items():
            contrib = _LOG_CLUSTER_WEIGHT * min(1.0, count / _LOG_CLUSTER_SATURATION)
            entry = acc[svc]
            entry["logs"] = contrib
            entry["logs_entries"] = logs_by_service[svc][:_MAX_SUPPORTING_LOGS]
            entry["evidence"].append(f"Error cluster on {svc}: '{message}' ({count}x)")
            if svc in spiking:
                entry["logs"] += _SPIKE_BONUS
                entry["evidence"].append(f"Error-rate spike detected on {svc}")

    with stage_timer("history", timings, logger):
        scored = rank_incidents(store, incident)
        if scored and scored[0][0] >= _HISTORY_MIN_SIM:
            sim, h = scored[0]
            origin = store.topology.most_depended_upon(h.affectedServices)
            if origin is None:
                origin = h.affectedServices[0] if h.affectedServices else incident.affectedServices[0]
            entry = acc[origin]
            entry["history"] = max(entry["history"], _HISTORY_WEIGHT * sim)
            entry["evidence"].append(f"Resembles incident {h.id}: {h.rootCause}")
            entry["related"] = h.id

    with stage_timer("topology", timings, logger):
        failing = {e.service for e in logs if e.level in _ERROR_LEVELS}
        origin = store.topology.most_depended_upon(list(failing))
        if origin is not None:
            entry = acc[origin]
            entry["topology"] += _TOPOLOGY_BONUS
            entry["evidence"].append(
                f"{origin} is the deepest failing dependency (likely cascade origin)"
            )

    with stage_timer("rank", timings, logger):
        suggestions = _rank(acc)
        playbook = _build_playbook(suggestions)

    summary = (
        f"Top suspected cause: {suggestions[0].cause} on {suggestions[0].service} "
        f"(confidence {suggestions[0].confidence:.2f})."
        if suggestions
        else "No probable root cause identified from the provided signals."
    )
    return RootCauseReport(
        rankedCauses=suggestions, summary=summary, playbook=playbook, timingsMs=timings
    )


def _build_playbook(suggestions: list[RootCauseSuggestion]) -> list[str]:
    """Ordered 'start here' steps derived from the top-ranked cause."""
    if not suggestions:
        return ["No probable cause found; widen the log/alert window and re-run."]
    top = suggestions[0]
    steps = [
        f"Investigate {top.service} first — {top.cause} (confidence {top.confidence:.2f})."
    ]
    steps.extend(top.suggestedNextSteps)
    if top.relatedIncidentId:
        steps.append(
            f"Compare with past incident {top.relatedIncidentId} and reuse its resolution."
        )
    return steps


def _rank(acc: dict[str, dict]) -> list[RootCauseSuggestion]:
    suggestions: list[RootCauseSuggestion] = []
    for svc, e in acc.items():
        total = e["alert"] + e["logs"] + e["history"] + e["topology"]
        if total <= 0:
            continue
        dominant = max(("alert", "logs", "history", "topology"), key=lambda k: e[k])
        suggestions.append(
            RootCauseSuggestion(
                cause=_CAUSE_LABELS[dominant],
                service=svc,
                confidence=round(min(1.0, total), 4),
                evidence=e["evidence"],
                supportingLogs=e["logs_entries"],
                suggestedNextSteps=NEXT_STEPS_BY_SERVICE.get(svc, _GENERIC_STEPS),
                relatedIncidentId=e["related"],
            )
        )
    # Highest confidence first; service name breaks ties deterministically.
    suggestions.sort(key=lambda s: (-s.confidence, s.service))
    return suggestions[:5]
