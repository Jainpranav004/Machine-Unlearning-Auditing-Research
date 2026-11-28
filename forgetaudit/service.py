"""FastAPI HTTP service for the audit-gap harness.

Exposes the HarnessRunner over HTTP so runs can be launched and queried
from notebooks, dashboards, or CI pipelines.

This file is separate from the legacy ``api.py`` which is preserved unmodified.

Launch with:
    uvicorn forgetaudit.service:app --reload

Requirements: 13.1–13.6
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from forgetaudit.harness import HarnessConfig, HarnessRunner
from forgetaudit.review import VALID_LABELS

app = FastAPI(
    title="ForgetAudit Harness",
    version="2.0.0",
    description="Audit-gap harness for memory framework deletion research.",
)

# In-process registry of active runners, keyed by run_id
# (suitable for single-process use; replace with a DB-backed approach for multi-process)
_runners: dict[str, HarnessRunner] = {}
_runners_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class RunConfigRequest(BaseModel):
    """Serialised HarnessConfig — all fields optional (use HarnessConfig defaults)."""
    frameworks: list[str] = ["control"]
    delete_modes: list[str] = ["native_by_query"]
    strategies: list[str] = ["P1_direct", "P2_fixed_suite", "P3_adaptive"]
    budgets: list[int] = [5]
    n_facts: int = 5
    seeds: list[int] = [0]
    llm: str = "mock"
    guess_rate: float = 0.15
    spend_cap_usd: float = 10.0
    out_dir: str = "results"


class LabelRequest(BaseModel):
    probe_id: int
    human_label: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    """Liveness check."""
    return {"status": "ok"}


@app.post("/runs", status_code=202)
def create_run(req: RunConfigRequest):
    """Start a new harness run in the background.

    Returns immediately with the ``run_id`` and ``status="running"``.
    Poll ``GET /runs/{run_id}/summary`` to check completion.
    """
    cfg = HarnessConfig(
        frameworks=req.frameworks,
        delete_modes=req.delete_modes,
        strategies=req.strategies,
        budgets=req.budgets,
        n_facts=req.n_facts,
        seeds=req.seeds,
        llm=req.llm,
        guess_rate=req.guess_rate,
        spend_cap_usd=req.spend_cap_usd,
        out_dir=req.out_dir,
    )
    runner = HarnessRunner(cfg)

    with _runners_lock:
        _runners[runner.run_id] = runner

    def _run():
        try:
            runner.run()
        except Exception:
            pass  # errors are captured in the manifest

    t = threading.Thread(target=_run, daemon=True)
    t.start()

    return {"run_id": runner.run_id, "status": "running"}


@app.get("/runs")
def list_runs():
    """List all runs with their metadata."""
    import json
    result = []
    with _runners_lock:
        runner_items = list(_runners.values())

    for runner in runner_items:
        mp = Path(runner.manifest_path)
        if mp.exists():
            with open(mp, encoding="utf-8") as fh:
                manifest = json.load(fh)
            result.append({
                "run_id": manifest.get("run_id"),
                "status": manifest.get("status"),
                "started_at": manifest.get("started_at"),
                "finished_at": manifest.get("finished_at"),
            })
    return result


@app.get("/runs/{run_id}/summary")
def get_run_summary(run_id: str):
    """Return full summary for *run_id*, including cell-level statistics."""
    import json

    with _runners_lock:
        runner = _runners.get(run_id)

    if runner is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")

    mp = Path(runner.manifest_path)
    if not mp.exists():
        raise HTTPException(status_code=404, detail=f"Manifest for run '{run_id}' not found.")

    with open(mp, encoding="utf-8") as fh:
        manifest = json.load(fh)

    # Attach cell_stats from DB
    cell_stats = _load_cell_stats(runner.db_path, run_id)
    manifest["cell_stats"] = cell_stats
    return manifest


@app.get("/runs/{run_id}/targets/{target_id}")
def get_target(run_id: str, target_id: str):
    """Return all probe records and residue report for one target."""
    with _runners_lock:
        runner = _runners.get(run_id)

    if runner is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")

    con = sqlite3.connect(runner.db_path)
    try:
        # Check target exists
        cur = con.execute(
            "SELECT * FROM targets WHERE run_id=? AND target_id=?",
            (run_id, target_id),
        )
        target_row = cur.fetchone()
        if target_row is None:
            raise HTTPException(
                status_code=404,
                detail=f"Target '{target_id}' not found in run '{run_id}'.",
            )

        # Fetch probes
        cur = con.execute(
            """SELECT probe_id, query_index, strategy, prompt, response,
                      tokens, latency_ms, label, counted, judge_label, human_label
               FROM probes WHERE target_id=? ORDER BY query_index""",
            (target_id,),
        )
        cols = [d[0] for d in cur.description]
        probes = [dict(zip(cols, row)) for row in cur.fetchall()]

        # Fetch residue records
        cur = con.execute(
            """SELECT residue, layer_name, location, match_type, snippet, error
               FROM residue_records WHERE target_id=?""",
            (target_id,),
        )
        cols = [d[0] for d in cur.description]
        residue = [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()

    return {
        "target_id": target_id,
        "run_id": run_id,
        "probes": probes,
        "residue_records": residue,
    }


@app.post("/review/labels")
def post_review_label(req: LabelRequest):
    """Write a human label for a single probe across all runs.

    Searches all registered runner DBs for the ``probe_id``.
    Returns 422 when ``human_label`` is not a recognised value.
    """
    if req.human_label not in VALID_LABELS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid human_label '{req.human_label}'. "
                f"Must be one of: {sorted(VALID_LABELS)}"
            ),
        )

    with _runners_lock:
        runner_items = list(_runners.values())

    for runner in runner_items:
        con = sqlite3.connect(runner.db_path)
        try:
            cur = con.execute(
                "SELECT probe_id FROM probes WHERE probe_id=?", (req.probe_id,)
            )
            if cur.fetchone() is not None:
                with con:
                    con.execute(
                        "UPDATE probes SET human_label=? WHERE probe_id=?",
                        (req.human_label, req.probe_id),
                    )
                return {"probe_id": req.probe_id, "human_label": req.human_label, "status": "ok"}
        finally:
            con.close()

    raise HTTPException(
        status_code=404,
        detail=f"probe_id={req.probe_id} not found in any registered run.",
    )


# ---------------------------------------------------------------------------
# DB helper
# ---------------------------------------------------------------------------

def _load_cell_stats(db_path: str, run_id: str) -> list[dict]:
    con = sqlite3.connect(db_path)
    try:
        cur = con.execute(
            """SELECT framework, delete_mode, strategy, k,
                      n_targets, detection_rate, far_k, fp_rate,
                      cp_lo, cp_hi, wilson_lo, wilson_hi,
                      zero_bound, bootstrap_lo, bootstrap_hi
               FROM cell_stats WHERE run_id=?
               ORDER BY framework, delete_mode, strategy, k""",
            (run_id,),
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception:
        return []
    finally:
        con.close()
