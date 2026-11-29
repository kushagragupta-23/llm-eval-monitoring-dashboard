"""Tests for Project 5: LLM Evaluation & Monitoring Dashboard."""

from fastapi.testclient import TestClient

from monitor import EvalMonitorStore, create_monitor_app, seed_demo_regression


def test_regression_detector_catches_prompt_drop() -> None:
    store = EvalMonitorStore()
    report = seed_demo_regression(store)
    assert report["regression_detected"] is True
    assert len(report["reasons"]) == 3
    assert len(store.list_failures()) == 5


def test_dashboard_endpoint() -> None:
    client = TestClient(create_monitor_app())
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/").status_code == 200
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "LLM Evaluation" in r.text
    summary = client.get("/summary").json()
    assert len(summary["versions"]) == 2
    assert summary["failures_count"] == 5
    assert len(client.get("/export").json()) == 20
    models = client.get("/models").json()
    assert len(models) == 2
    assert models[0]["avg_quality"] >= models[1]["avg_quality"]
