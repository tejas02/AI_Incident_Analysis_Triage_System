from app.engine import DeterministicEngine
from app.models import IncidentInput
from app.render import to_text
from app.stores import DataStore

store = DataStore.from_seed()
engine = DeterministicEngine(store)

INCIDENT = IncidentInput(
    title="Stale price order rejections",
    description="market data feed serving old quotes",
    affectedServices=["order-gateway", "market-data-feed"],
    severity="HIGH",
)


def test_log_analysis_text():
    txt = to_text(engine.analyze_logs(store.log_batches["error_spike"]))
    assert txt.startswith("LOG ANALYSIS")
    assert "ANOMALIES" in txt  # error_spike has a spike


def test_triage_text():
    txt = to_text(engine.triage_incident(INCIDENT))
    assert txt.startswith("TRIAGE")
    assert "Check first:" in txt


def test_root_cause_text_has_playbook():
    report = engine.suggest_root_causes(
        store.log_batches["error_spike"], store.alert_scenarios["stale_price"], INCIDENT
    )
    txt = to_text(report)
    # Confidence is clearly stated on the very first line.
    first_line = txt.splitlines()[0]
    assert first_line.startswith("ROOT CAUSE") and "confidence" in first_line
    assert "Supporting Logs" in txt                      # underlined sub-header
    assert "market-data-feed" in txt
    # Supporting data is shown before the playbook.
    assert txt.index("Supporting Logs") < txt.index("PLAYBOOK TO START")
