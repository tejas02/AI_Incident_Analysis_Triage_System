from fastapi.testclient import TestClient

from app.api import create_app
from app.engine import DeterministicEngine
from app.stores import DataStore

store = DataStore.from_seed()
client = TestClient(create_app(DeterministicEngine(store)))


def test_root_serves_html_ui():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/logs/analyze" in r.text  # the UI references the endpoints


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_topology_lists_services():
    r = client.get("/topology")
    assert r.status_code == 200
    assert "order-gateway" in r.json()


def test_logs_analyze_returns_clusters_and_spike():
    body = [e.model_dump(mode="json") for e in store.log_batches["error_spike"]]
    r = client.post("/logs/analyze", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["clusters"]
    assert any(a["type"] == "error_spike" for a in data["anomalies"])
    assert "timingsMs" in data


def test_triage_returns_priority_band():
    body = {
        "title": "Stale price order rejections",
        "description": "market data feed serving old quotes; orders rejected",
        "affectedServices": ["order-gateway", "matching-engine", "market-data-feed"],
        "severity": "HIGH",
        "occurredAt": "2024-01-15T14:35:00Z",
    }
    r = client.post("/incidents/triage", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["priorityBand"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    assert data["suggestedServiceToCheck"] == "market-data-feed"


def test_root_cause_returns_ranked_causes():
    body = {
        "logs": [e.model_dump(mode="json") for e in store.log_batches["error_spike"]],
        "alerts": [a.model_dump(mode="json") for a in store.alert_scenarios["stale_price"]],
        "incident": {
            "title": "Stale price order rejections",
            "description": "market data feed serving old quotes",
            "affectedServices": ["order-gateway", "market-data-feed"],
            "severity": "HIGH",
        },
    }
    r = client.post("/root-cause", json=body)
    assert r.status_code == 200
    assert r.json()["rankedCauses"][0]["service"] == "market-data-feed"


def test_malformed_body_is_422():
    r = client.post("/incidents/triage", json={"title": "missing fields"})
    assert r.status_code == 422


def test_text_format_returns_plain_text():
    body = [e.model_dump(mode="json") for e in store.log_batches["error_spike"]]
    r = client.post("/logs/analyze?format=text", json=body)
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert r.text.startswith("LOG ANALYSIS")


def test_accept_header_selects_text():
    body = [e.model_dump(mode="json") for e in store.log_batches["error_spike"]]
    r = client.post("/logs/analyze", json=body, headers={"Accept": "text/plain"})
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert r.text.startswith("LOG ANALYSIS")
