from app.models import IncidentInput, Severity
from app.stores import DataStore
from app.triage import priority_band, triage_incident

store = DataStore.from_seed()

OFF_HOURS = "2024-01-15T02:00:00Z"  # outside market hours -> no time bonus


def make(severity="HIGH", services=None, title="x", desc="y", occurred=OFF_HOURS):
    return IncidentInput(
        title=title,
        description=desc,
        affectedServices=services if services is not None else ["order-gateway"],
        severity=severity,
        occurredAt=occurred,
    )


def test_similar_incident_ranking_finds_stale_price():
    incident = make(
        title="Spike in stale-price order rejections",
        desc="Corporate bond orders rejected as stale; market data feed serving old quotes",
        services=["order-gateway", "matching-engine", "market-data-feed"],
    )
    result = triage_incident(store, incident)
    assert result.similarIncidents
    assert result.similarIncidents[0].id == "INC-001"


def test_priority_is_monotonic_in_severity():
    scores = [
        triage_incident(store, make(severity=s)).priorityScore
        for s in [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
    ]
    assert scores == sorted(scores)
    assert len(set(scores)) == 4  # strictly increasing


def test_more_services_raises_score():
    one = triage_incident(store, make(services=["order-gateway"])).priorityScore
    three = triage_incident(
        store, make(services=["order-gateway", "matching-engine", "market-data-feed"])
    ).priorityScore
    assert three > one


def test_priority_band_boundaries():
    assert priority_band(34) == "LOW"
    assert priority_band(35) == "MEDIUM"
    assert priority_band(59) == "MEDIUM"
    assert priority_band(60) == "HIGH"
    assert priority_band(79) == "HIGH"
    assert priority_band(80) == "CRITICAL"


def test_suggested_service_is_the_dependency_origin():
    result = triage_incident(store, make(services=["order-gateway", "market-data-feed"]))
    assert result.suggestedServiceToCheck == "market-data-feed"
