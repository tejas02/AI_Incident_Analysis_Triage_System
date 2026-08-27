"""Behavior tests for the extended incident scenarios (INC-013..INC-020) and
their paired Logs/Alerts fixtures. These assert the analysis engine surfaces the
right incident/service for the new failure modes."""

from app.engine import DeterministicEngine
from app.models import IncidentInput
from app.stores import DataStore
from app.triage import triage_incident

store = DataStore.from_seed()
engine = DeterministicEngine(store)


def test_rate_limit_query_matches_inc015():
    inc = IncidentInput(
        title="Clients getting 429 throttled",
        description="orders rejected with 429 too many requests, per-trader rate limit at the gateway",
        affectedServices=["order-gateway", "auth-service"],
        severity="HIGH",
    )
    res = triage_incident(store, inc)
    assert res.similarIncidents[0].id == "INC-015"


def test_reporting_not_persisted_points_at_trade_reporting():
    inc = IncidentInput(
        title="Executions confirmed but not persisted",
        description="fills sent but reporting store not saving records, writes dropped",
        affectedServices=["trade-reporting", "order-gateway"],
        severity="HIGH",
    )
    rep = engine.suggest_root_causes(
        store.log_batches["reporting_not_persisted"],
        store.alert_scenarios["reporting_not_persisted"],
        inc,
    )
    top = rep.rankedCauses[0]
    assert top.service == "trade-reporting"
    assert any("disk_used_pct" in e for e in top.evidence)   # the breaching alert is cited
    assert top.supportingLogs                                 # actual error entries attached
    assert top.relatedIncidentId is not None


def test_price_dns_failure_points_at_price_engine():
    inc = IncidentInput(
        title="Price engine cannot reach pricing sources",
        description="DNS resolution failing for upstream providers, addresses not routable",
        affectedServices=["price-engine", "market-data-feed"],
        severity="HIGH",
    )
    rep = engine.suggest_root_causes(
        store.log_batches["price_dns_failure"],
        store.alert_scenarios["price_dns_failure"],
        inc,
    )
    top = rep.rankedCauses[0]
    assert top.service == "price-engine"
    assert any("dns_resolution_failures" in e for e in top.evidence)


def test_stale_price_still_ranks_inc001_first():
    # Regression: adding scenarios must not displace the canonical stale-price match.
    inc = IncidentInput(
        title="Spike in stale-price order rejections",
        description="Corporate bond orders rejected as stale; market data feed serving old quotes",
        affectedServices=["order-gateway", "matching-engine", "market-data-feed"],
        severity="HIGH",
    )
    assert triage_incident(store, inc).similarIncidents[0].id == "INC-001"
