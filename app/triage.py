"""Capability 2 — Incident triage & prioritization.

Given a new incident, find the most similar past incidents, compute a
deterministic priority score, and suggest where to start investigating.

Priority factors (all deterministic and monotonic): severity, number of affected
services, time of day (busier during market hours), and similarity to past
high-impact incidents. The constants below are asserted by tests.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.models import (
    HistoricalIncident,
    IncidentInput,
    Severity,
    SimilarIncident,
    TriageResult,
)
from app.observability import stage_timer
from app.similarity import cosine_tf, jaccard, tokenize
from app.stores import DataStore

logger = logging.getLogger(__name__)

# Severity contributes the bulk of the score; spacing leaves room for the
# additive factors below without overlapping adjacent bands.
_SEVERITY_BASE = {
    Severity.LOW: 15,
    Severity.MEDIUM: 35,
    Severity.HIGH: 55,
    Severity.CRITICAL: 75,
}
_PER_EXTRA_SERVICE = 3
_MAX_SERVICE_BONUS = 12
_MARKET_HOURS_BONUS = 8
_MARKET_OPEN_HOUR = 13  # inclusive, UTC (US cash session ~13:00-21:00 UTC)
_MARKET_CLOSE_HOUR = 21  # exclusive
_MAX_SIMILARITY_BONUS = 5

# Blend of text vs affected-service overlap when matching incidents.
_TEXT_WEIGHT = 0.7
_SERVICE_WEIGHT = 0.3
_MIN_SIMILARITY = 0.05  # below this we don't report a match
_STRONG_MATCH = 0.4  # strong enough to cite the past resolution


def priority_band(score: float) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 35:
        return "MEDIUM"
    return "LOW"


def _score_incident(
    incident: IncidentInput, query_tokens: list[str], query_services: set[str], h: HistoricalIncident
) -> float:
    text_sim = cosine_tf(
        query_tokens, tokenize(f"{h.title} {h.description} {h.rootCause}")
    )
    service_sim = jaccard(query_services, set(h.affectedServices))
    return _TEXT_WEIGHT * text_sim + _SERVICE_WEIGHT * service_sim


def rank_incidents(
    store: DataStore, incident: IncidentInput
) -> list[tuple[float, HistoricalIncident]]:
    """Score every historical incident against `incident`, most similar first.

    Shared by triage and root-cause analysis so both use identical matching.
    """
    query_tokens = tokenize(f"{incident.title} {incident.description}")
    query_services = set(incident.affectedServices)
    scored = [
        (_score_incident(incident, query_tokens, query_services, h), h)
        for h in store.historical_incidents
    ]
    # Highest similarity first; incident id breaks ties for determinism.
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    return scored


def triage_incident(store: DataStore, incident: IncidentInput) -> TriageResult:
    timings: dict[str, float] = {}

    with stage_timer("similarity", timings, logger):
        query_services = set(incident.affectedServices)
        scored = rank_incidents(store, incident)
        top = [(s, h) for s, h in scored if s >= _MIN_SIMILARITY][:3]
        similar = [
            SimilarIncident(
                id=h.id,
                title=h.title,
                severity=h.severity,
                rootCause=h.rootCause,
                resolution=h.resolution,
                affectedServices=h.affectedServices,
                similarityScore=round(s, 4),
            )
            for s, h in top
        ]

    with stage_timer("score", timings, logger):
        base = _SEVERITY_BASE[incident.severity]
        service_bonus = min(
            max(len(incident.affectedServices) - 1, 0) * _PER_EXTRA_SERVICE,
            _MAX_SERVICE_BONUS,
        )
        hour = _utc_hour(incident.occurredAt)
        time_bonus = _MARKET_HOURS_BONUS if _MARKET_OPEN_HOUR <= hour < _MARKET_CLOSE_HOUR else 0
        top_high_impact = max(
            (s for s, h in scored if h.severity in (Severity.HIGH, Severity.CRITICAL)),
            default=0.0,
        )
        similarity_bonus = min(round(_MAX_SIMILARITY_BONUS * top_high_impact), _MAX_SIMILARITY_BONUS)
        score = float(min(100, base + service_bonus + time_bonus + similarity_bonus))
        band = priority_band(score)

    with stage_timer("investigate", timings, logger):
        origin = store.topology.most_depended_upon(incident.affectedServices)
        if origin is None:
            origin = incident.affectedServices[0] if incident.affectedServices else "unknown"
        dependents_in_scope = len(
            store.topology.all_dependents(origin) & query_services
        )
        starting = (
            f"Start with {origin} logs — {dependents_in_scope} affected service(s) "
            f"depend on it. Check its error clusters and latency/resource metrics, "
            f"and review recent deploys/config changes."
        )
        if top and top[0][0] >= _STRONG_MATCH:
            starting += f" Similar past incident {top[0][1].id}: {top[0][1].resolution}"

        reasoning = (
            f"Severity {incident.severity.value} (base {base}) with "
            f"{len(incident.affectedServices)} affected service(s) (+{service_bonus}), "
            f"time-of-day +{time_bonus}, similarity +{similarity_bonus} "
            f"-> priority {score:.0f} ({band}). "
            + (
                f"Closest past incident: {top[0][1].id} '{top[0][1].title}' "
                f"(score {top[0][0]:.2f})."
                if top
                else "No sufficiently similar past incident found."
            )
        )

    return TriageResult(
        priorityScore=score,
        priorityBand=band,
        suggestedServiceToCheck=origin,
        investigationStartingPoint=starting,
        similarIncidents=similar,
        reasoning=reasoning,
        timingsMs=timings,
    )


def _utc_hour(occurred: datetime | None) -> int:
    if occurred is None:
        occurred = datetime.now(timezone.utc)
    if occurred.tzinfo is None:
        occurred = occurred.replace(tzinfo=timezone.utc)  # assume UTC if unspecified
    return occurred.astimezone(timezone.utc).hour
