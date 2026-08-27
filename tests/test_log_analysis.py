from app.log_analysis import analyze_logs, normalize_message
from app.models import LogEntry
from app.stores import DataStore

store = DataStore.from_seed()


def le(ts: str, level: str, service: str, message: str, trace=None) -> LogEntry:
    return LogEntry(timestamp=ts, level=level, service=service, message=message, traceId=trace)


def test_normalize_masks_numbers_and_ids():
    a = normalize_message("Stale price for BOND-1001, age 5200ms")
    b = normalize_message("Stale price for BOND-2002, age 9999ms")
    assert a == b == "stale price for bond-<n>, age <n>ms"


def test_clusters_group_by_service_and_template():
    entries = []
    for i in range(6):
        entries.append(le(f"2024-01-15T14:0{i}:00Z", "ERROR", "matching-engine",
                           f"Order {i} failed to book"))
    for i in range(6):
        entries.append(le(f"2024-01-15T14:1{i}:00Z", "ERROR", "market-data-feed",
                           f"Quote {i} dropped"))
    result = analyze_logs(store, entries)
    assert len(result.clusters) == 2
    assert all(c.count == 6 for c in result.clusters)
    services = {c.service for c in result.clusters}
    assert services == {"matching-engine", "market-data-feed"}


def test_bylevel_totals_match():
    entries = [
        le("2024-01-15T14:00:00Z", "INFO", "order-gateway", "ok"),
        le("2024-01-15T14:00:01Z", "WARN", "order-gateway", "slow"),
        le("2024-01-15T14:00:02Z", "ERROR", "order-gateway", "boom 1"),
    ]
    result = analyze_logs(store, entries)
    assert result.totalEntries == 3
    assert sum(result.byLevel.values()) == 3
    assert result.byLevel["ERROR"] == 1


def test_spike_fires_on_dense_burst():
    entries = [
        le("2024-01-15T14:29:00Z", "INFO", "market-data-feed", "connected"),
    ]
    for s in range(0, 40, 5):  # 8 errors inside the 14:30 bucket
        entries.append(le(f"2024-01-15T14:30:{s:02d}Z", "ERROR", "market-data-feed",
                          f"Stale price {s}"))
    entries.append(le("2024-01-15T14:31:00Z", "INFO", "market-data-feed", "recovering"))
    result = analyze_logs(store, entries)
    spikes = [a for a in result.anomalies if a.type == "error_spike"]
    assert spikes, "expected an error_spike anomaly"
    assert any(a.service == "market-data-feed" and a.errorCount == 8 for a in spikes)


def test_spike_stays_quiet_on_baseline():
    result = analyze_logs(store, store.log_batches["quiet_baseline"])
    assert result.anomalies == []
    assert result.clusters == []


def test_intermittent_has_clusters_but_no_spike():
    result = analyze_logs(store, store.log_batches["intermittent"])
    assert result.clusters, "sporadic errors should still cluster"
    assert [a for a in result.anomalies if a.type == "error_spike"] == []
