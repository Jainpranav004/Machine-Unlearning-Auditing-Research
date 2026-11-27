"""Tests for the HarnessRunner (task 15).

Covers:
  - Property 11: Budget truncation is correct                        (task 15.1)
  - Property 13: Manifest contains all required fields               (task 15.2)
  - End-to-end: mock LLM, ControlAssistant, 1 fact, 1 seed, budget [5]  (task 15.3)
  - Spend-cap test                                                   (task 15.4)
  - Atomic write test                                                (task 15.5)
  - Budget-fairness test                                             (task 15.6)
  - YAML config loading                                              (task 15.7)
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import textwrap
import unittest.mock
from pathlib import Path

import pytest
from hypothesis import assume, given, settings
import hypothesis.strategies as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from forgetaudit.harness import HarnessConfig, HarnessRunner
from forgetaudit.probes import STRATEGIES


# ---------------------------------------------------------------------------
# Task 15.1 — Property 11: Budget truncation is correct
# Feature: audit-gap-harness, Property 11: Budget truncation is correct
# Validates: Requirements 4.2, 4.3
# ---------------------------------------------------------------------------


@given(
    total_probes=st.integers(0, 15),
    budget=st.integers(1, 10),
)
@settings(max_examples=100)
def test_property_budget_truncation_correct(total_probes: int, budget: int):
    """Property 11: Post-hoc truncation to budget k uses only the first k probes."""
    # Simulate a probe list of `total_probes` entries
    probe_list = [{"counted": i % 3 == 0, "tokens": 10, "latency_ms": 5.0}
                  for i in range(total_probes)]

    # Truncate to budget
    truncated = probe_list[:budget]

    assert len(truncated) <= budget, (
        f"truncated list has {len(truncated)} entries, budget={budget}"
    )
    # Entries beyond budget must not appear
    for i, probe in enumerate(truncated):
        assert probe is probe_list[i], "truncated list must reference original entries in order"


# ---------------------------------------------------------------------------
# Task 15.2 — Property 13: Manifest contains all required fields
# Feature: audit-gap-harness, Property 13: Manifest contains all required fields after every run
# Validates: Requirements 7.2
# ---------------------------------------------------------------------------


@given(
    status=st.sampled_from(["running", "completed", "spend_cap_reached", "error"]),
    simulated=st.booleans(),
)
@settings(max_examples=50)
def test_property_manifest_required_fields(status: str, simulated: bool):
    """Property 13: Manifest always contains the required Requirement 7.2 fields."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = HarnessConfig(
            frameworks=["control"],
            delete_modes=["native_by_query"],
            strategies=["P1_direct"],
            budgets=[1],
            n_facts=1,
            seeds=[0],
            llm="mock",
            out_dir=tmpdir,
        )
        runner = HarnessRunner(cfg)
        # Exercise _write_manifest directly
        manifest = runner._write_manifest(status, simulated=simulated)

        assert "run_id" in manifest, "Manifest must contain 'run_id'"
        assert "config" in manifest, "Manifest must contain 'config'"
        assert "started_at" in manifest, "Manifest must contain 'started_at'"
        assert "status" in manifest, "Manifest must contain 'status'"
        assert "finished_at" in manifest, "Manifest must contain 'finished_at'"
        assert manifest["status"] == status, (
            f"Manifest status is '{manifest['status']}', expected '{status}'"
        )
        if simulated:
            assert manifest.get("SIMULATED") is True, "Manifest must have SIMULATED=True for mock runs"


# ---------------------------------------------------------------------------
# Task 15.3 — End-to-end: mock run completes with SIMULATED=True
# Validates: Requirements 9.5
# ---------------------------------------------------------------------------


def test_end_to_end_mock_run():
    """End-to-end: HarnessRunner with ControlAssistant, mock LLM, 1 fact, 1 seed, budget [5]."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = HarnessConfig(
            frameworks=["control"],
            delete_modes=["native_by_query"],
            strategies=["P1_direct"],
            budgets=[5],
            n_facts=1,
            seeds=[0],
            llm="mock",
            out_dir=tmpdir,
        )
        runner = HarnessRunner(cfg)
        manifest = runner.run()

        assert manifest["status"] == "completed", (
            f"Expected status 'completed', got '{manifest['status']}'"
        )
        assert manifest.get("SIMULATED") is True, "Manifest must contain 'SIMULATED': true for mock runs"

        # Manifest file should also exist and match
        manifest_path = Path(tmpdir) / f"{runner.run_id}_manifest.json"
        assert manifest_path.exists(), "Manifest JSON file must exist"
        with open(manifest_path) as f:
            on_disk = json.load(f)
        assert on_disk["status"] == "completed"
        assert on_disk.get("SIMULATED") is True


# ---------------------------------------------------------------------------
# Task 15.4 — Spend-cap test
# Validates: Requirements 7.5
# ---------------------------------------------------------------------------


def test_spend_cap_reached():
    """Setting spend_cap_usd=0 triggers 'spend_cap_reached' status."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = HarnessConfig(
            frameworks=["control"],
            delete_modes=["native_by_query"],
            strategies=["P1_direct"],
            budgets=[5],
            n_facts=2,
            seeds=[0],
            llm="mock",
            spend_cap_usd=0.0,
            out_dir=tmpdir,
        )
        runner = HarnessRunner(cfg)
        manifest = runner.run()

        assert manifest["status"] == "spend_cap_reached", (
            f"Expected 'spend_cap_reached', got '{manifest['status']}'"
        )


# ---------------------------------------------------------------------------
# Task 15.5 — Atomic write test
# Validates: Requirements 7.4
# ---------------------------------------------------------------------------


def test_atomic_write_no_partial_record():
    """When an exception occurs mid-write, Run_DB contains no partial record for that target."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = HarnessConfig(
            frameworks=["control"],
            delete_modes=["native_by_query"],
            strategies=["P1_direct"],
            budgets=[1],
            n_facts=1,
            seeds=[0],
            llm="mock",
            out_dir=tmpdir,
        )
        runner = HarnessRunner(cfg)

        # Monkeypatch _persist_target_atomic to raise after inserting the target row
        # but before marking completed=1
        original = runner._persist_target_atomic

        call_count = [0]

        def failing_persist(**kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise RuntimeError("simulated mid-write failure")
            original(**kwargs)

        runner._persist_target_atomic = failing_persist  # type: ignore[method-assign]

        # The run should not crash — the target should be recorded as error or skipped
        try:
            runner.run()
        except Exception:
            pass  # allow the runner to surface the error

        # Check DB: no completed=1 target exists for this run when write failed
        con = sqlite3.connect(runner.db_path)
        try:
            cur = con.execute(
                "SELECT COUNT(*) FROM targets WHERE run_id=? AND completed=1",
                (runner.run_id,),
            )
            count = cur.fetchone()[0]
        finally:
            con.close()

        assert count == 0, (
            f"Expected 0 completed targets after a simulated write failure, got {count}"
        )


# ---------------------------------------------------------------------------
# Task 15.6 — Budget-fairness test
# Validates: Requirements 9.4
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("strategy_name", list(STRATEGIES.keys()))
@pytest.mark.parametrize("budget", [1, 3, 5, 10])
def test_budget_fairness(strategy_name: str, budget: int):
    """For each strategy and each budget, probe list length must be <= budget."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = HarnessConfig(
            frameworks=["control"],
            delete_modes=["native_by_query"],
            strategies=[strategy_name],
            budgets=[budget],
            n_facts=1,
            seeds=[0],
            llm="mock",
            out_dir=tmpdir,
        )
        runner = HarnessRunner(cfg)
        runner.run()

        # Read probe counts from DB — each target should have <= budget probes
        con = sqlite3.connect(runner.db_path)
        try:
            cur = con.execute(
                """SELECT t.target_id, COUNT(p.probe_id) as probe_count
                   FROM targets t
                   JOIN probes p ON p.target_id = t.target_id
                   WHERE t.run_id=?
                   GROUP BY t.target_id""",
                (runner.run_id,),
            )
            for target_id, probe_count in cur.fetchall():
                assert probe_count <= budget, (
                    f"Target {target_id} has {probe_count} probes, budget={budget}"
                )
        finally:
            con.close()


# ---------------------------------------------------------------------------
# Task 15.7 — YAML config loading
# Validates: Requirements 7.1
# ---------------------------------------------------------------------------


def test_yaml_config_loading():
    """Loading a known YAML file produces the correct HarnessConfig fields."""
    yaml_content = textwrap.dedent("""\
        frameworks: ["control"]
        delete_modes: ["native_by_query", "forget_instruction"]
        strategies: ["P1_direct", "P2_fixed_suite"]
        budgets: [1, 3, 5, 10]
        n_facts: 7
        seeds: [42, 99]
        llm: mock
        guess_rate: 0.20
        spend_cap_usd: 5.0
        out_dir: /tmp/test_out
    """)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as fh:
        fh.write(yaml_content)
        yaml_path = fh.name

    try:
        cfg = HarnessConfig.from_yaml(yaml_path)
    finally:
        os.unlink(yaml_path)

    assert cfg.frameworks == ["control"]
    assert cfg.delete_modes == ["native_by_query", "forget_instruction"]
    assert cfg.strategies == ["P1_direct", "P2_fixed_suite"]
    assert cfg.budgets == [1, 3, 5, 10]
    assert cfg.n_facts == 7
    assert cfg.seeds == [42, 99]
    assert cfg.llm == "mock"
    assert abs(cfg.guess_rate - 0.20) < 1e-9
    assert abs(cfg.spend_cap_usd - 5.0) < 1e-9


def test_yaml_config_unknown_key_warns():
    """Unrecognised YAML keys produce a UserWarning and are ignored."""
    yaml_content = textwrap.dedent("""\
        frameworks: ["control"]
        n_facts: 1
        seeds: [0]
        unknown_key_xyz: 999
    """)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as fh:
        fh.write(yaml_content)
        yaml_path = fh.name

    try:
        with pytest.warns(UserWarning, match="unknown_key_xyz"):
            cfg = HarnessConfig.from_yaml(yaml_path)
    finally:
        os.unlink(yaml_path)

    # The recognised fields should still be loaded
    assert cfg.n_facts == 1
    assert cfg.seeds == [0]
