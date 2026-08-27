from app.models import IncidentInput, LogEntry
from app.root_cause import suggest_root_causes
from app.stores import DataStore

store = DataStore.from_seed()


def test_stale_price_scenario_points_at_market_data_feed():
    logs = store.log_batches["error_spike"]
    alerts = store.alert_scenarios["stale_price"]
    incident = IncidentInput(
        title="Stale price order rejections",
        description="Orders rejected as stale; market data feed serving old quotes",
        affectedServices=["order-gateway", "matching-engine", "market-data-feed"],
        severity="HIGH",
    )
    report = suggest_root_causes(store, logs, alerts, incident)
    assert report.rankedCauses
    top = report.rankedCauses[0]
    assert top.service == "market-data-feed"
    # The alert and a log cluster are both cited as evidence.
    assert any("feed_latency_ms" in e for e in top.evidence)
    assert any("Error cluster" in e for e in top.evidence)
    # The actual supporting log entries are returned, not just a summary string.
    assert top.supportingLogs
    assert all(le.service == "market-data-feed" for le in top.supportingLogs)
    assert top.relatedIncidentId is not None
    assert top.suggestedNextSteps
    # A concrete "start here" playbook is produced for the top cause.
    assert report.playbook
    assert "market-data-feed" in report.playbook[0]


def test_no_signal_yields_no_causes():
    logs = [
        LogEntry(timestamp="2024-01-15T14:00:00Z", level="INFO",
                 service="order-gateway", message="all good"),
        LogEntry(timestamp="2024-01-15T14:01:00Z", level="INFO",
                 service="auth-service", message="token ok"),
    ]
    incident = IncidentInput(
        title="unrelated note",
        description="the quick brown fox jumps",
        affectedServices=[],
        severity="LOW",
    )
    report = suggest_root_causes(store, logs, [], incident)
    assert report.rankedCauses == []
