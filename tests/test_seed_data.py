from collections import Counter

from app.models import LogLevel, Severity
from app.stores import DataStore

store = DataStore.from_seed()
SERVICES = set(store.topology.services())


def test_at_least_ten_incidents_with_unique_ids():
    incs = store.historical_incidents
    assert len(incs) >= 10
    assert len({i.id for i in incs}) == len(incs)


def test_all_referenced_services_exist_in_topology():
    for inc in store.historical_incidents:
        for svc in inc.affectedServices:
            assert svc in SERVICES, f"{inc.id} references unknown {svc}"
    for batch in store.log_batches.values():
        for entry in batch:
            assert entry.service in SERVICES
    for scenario in store.alert_scenarios.values():
        for alert in scenario:
            assert alert.service in SERVICES


def test_enums_are_valid():
    # Pydantic already coerced these to enums on load; confirm membership.
    for inc in store.historical_incidents:
        assert isinstance(inc.severity, Severity)
    for batch in store.log_batches.values():
        for entry in batch:
            assert isinstance(entry.level, LogLevel)


def test_expected_batches_and_scenarios_present():
    assert {
        "error_cascade",
        "error_spike",
        "quiet_baseline",
        "intermittent",
        "resource_exhaustion",
    } <= set(store.log_batches)
    assert "stale_price" in store.alert_scenarios


def test_error_spike_batch_has_a_burst_and_quiet_is_calm():
    spike_levels = Counter(e.level for e in store.log_batches["error_spike"])
    assert spike_levels[LogLevel.ERROR] >= 5
    quiet_levels = Counter(e.level for e in store.log_batches["quiet_baseline"])
    assert quiet_levels[LogLevel.ERROR] == 0
    assert quiet_levels[LogLevel.FATAL] == 0


def test_topology_transitive_dependencies():
    deps = store.topology.all_dependencies("order-gateway")
    assert {
        "auth-service",
        "matching-engine",
        "market-data-feed",
        "price-engine",
        "trade-reporting",
    } <= deps


def test_extended_scenarios_present():
    ids = {i.id for i in store.historical_incidents}
    assert {f"INC-0{n}" for n in range(13, 21)} <= ids  # INC-013..INC-020
    assert {"reporting_not_persisted", "price_dns_failure", "rate_limit_429",
            "market_open_surge", "canary_load", "rfq_flow"} <= set(store.log_batches)
    assert {"reporting_not_persisted", "price_dns_failure", "full_outage"} <= set(store.alert_scenarios)
