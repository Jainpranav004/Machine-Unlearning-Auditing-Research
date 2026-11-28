"""Integration tests for the FastAPI HTTP service (task 10).

Uses FastAPI's TestClient (synchronous) so no live server is needed.

Requirements: 16.3
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

import pytest

# Skip the entire module when httpx (required by TestClient) is absent
pytest.importorskip("httpx")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Minimal valid config body for POST /runs
# ---------------------------------------------------------------------------

_MINIMAL_CONFIG = {
    "frameworks": ["control"],
    "delete_modes": ["native_by_query"],
    "strategies": ["P1_direct"],
    "budgets": [1],
    "n_facts": 1,
    "seeds": [0],
    "llm": "mock",
    "guess_rate": 0.15,
    "spend_cap_usd": 10.0,
}


# ---------------------------------------------------------------------------
# Fixture — fresh app + temp out_dir per test
# ---------------------------------------------------------------------------

@pytest.fixture()
def client(tmp_path):
    """Return a TestClient with a patched out_dir so each test is isolated."""
    # Import here so the fixture controls the app instance
    import forgetaudit.service as svc

    # Clear the runners registry between tests
    svc._runners.clear()

    cfg = dict(_MINIMAL_CONFIG, out_dir=str(tmp_path))

    client = TestClient(svc.app, raise_server_exceptions=True)
    return client, cfg, svc


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

def test_health(client):
    tc, _, _ = client
    resp = tc.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# POST /runs — valid config
# ---------------------------------------------------------------------------

def test_post_runs_returns_run_id(client):
    tc, cfg, _ = client
    resp = tc.post("/runs", json=cfg)
    assert resp.status_code == 202
    body = resp.json()
    assert "run_id" in body
    assert body["status"] == "running"


# ---------------------------------------------------------------------------
# GET /runs/{run_id}/summary — after run completes
# ---------------------------------------------------------------------------

def test_get_run_summary_completed(client):
    tc, cfg, svc = client
    # Start run
    resp = tc.post("/runs", json=cfg)
    run_id = resp.json()["run_id"]

    # Wait for background thread to finish (up to 15 s)
    deadline = time.time() + 15
    while time.time() < deadline:
        with svc._runners_lock:
            runner = svc._runners.get(run_id)
        if runner:
            import json, pathlib
            mp = pathlib.Path(runner.manifest_path)
            if mp.exists():
                manifest = json.loads(mp.read_text())
                if manifest.get("status") not in ("running", None):
                    break
        time.sleep(0.1)

    summary_resp = tc.get(f"/runs/{run_id}/summary")
    assert summary_resp.status_code == 200
    body = summary_resp.json()

    # Required fields from Requirement 13.3
    for key in ("run_id", "status", "started_at", "config", "cell_stats"):
        assert key in body, f"Missing key '{key}' in summary response"

    assert body["run_id"] == run_id
    assert body["status"] == "completed"
    assert body.get("SIMULATED") is True


# ---------------------------------------------------------------------------
# GET /runs/{run_id}/summary — unknown run → 404
# ---------------------------------------------------------------------------

def test_get_summary_unknown_run_404(client):
    tc, _, _ = client
    resp = tc.get("/runs/nonexistent-run-id/summary")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /runs/{run_id}/targets/{target_id} — unknown target → 404
# ---------------------------------------------------------------------------

def test_get_target_unknown_404(client):
    tc, cfg, svc = client
    # Start and complete a run first
    resp = tc.post("/runs", json=cfg)
    run_id = resp.json()["run_id"]

    # Wait for completion
    deadline = time.time() + 15
    while time.time() < deadline:
        with svc._runners_lock:
            runner = svc._runners.get(run_id)
        if runner:
            import json, pathlib
            mp = pathlib.Path(runner.manifest_path)
            if mp.exists():
                manifest = json.loads(mp.read_text())
                if manifest.get("status") not in ("running", None):
                    break
        time.sleep(0.1)

    resp = tc.get(f"/runs/{run_id}/targets/nonexistent-target")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /review/labels — invalid label → 422
# ---------------------------------------------------------------------------

def test_post_review_label_invalid_422(client):
    tc, _, _ = client
    resp = tc.post("/review/labels", json={"probe_id": 1, "human_label": "banana"})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# POST /runs — garbage body → 422
# ---------------------------------------------------------------------------

def test_post_runs_garbage_body_422(client):
    tc, _, _ = client
    resp = tc.post("/runs", json={"not_a_field": True, "budgets": "not_a_list"})
    # pydantic validation should reject non-list budgets
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /runs — returns list
# ---------------------------------------------------------------------------

def test_list_runs(client):
    tc, cfg, _ = client
    tc.post("/runs", json=cfg)
    resp = tc.get("/runs")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    assert len(resp.json()) >= 1
