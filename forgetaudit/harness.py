"""HarnessRunner: configurable, resumable experiment runner for the audit-gap harness.

Orchestrates the full loop over (framework × delete_mode × strategy × seed × fact)
using a MemoryFramework adapter, writes results atomically to SQLite (Run_DB) and
JSONL (Run_JSONL), enforces a spend cap, retries failed LLM calls with exponential
backoff, and computes per-cell statistics via stats.py.

Phase 2 additions:
- Optional JudgeLabeller for secondary LLM-based labelling
- judge_label and human_label columns in probes table
- kappa_results table for inter-labeller agreement

Requirements: 4.1–4.5, 6.1–6.6, 7.1–7.8, 11.3–11.6
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import tempfile
import time
import uuid
import warnings
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from tqdm import tqdm

from forgetaudit.adapters.control import ControlAssistant
from forgetaudit.facts import make_profiles
from forgetaudit.inspector import StorageInspector
from forgetaudit.labeller import label_response
from forgetaudit.llm import make_llm
from forgetaudit.probes import STRATEGIES
from forgetaudit.stats import compute_cell_stats, mcnemar, cohen_kappa

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VALID_MODES = {"native_by_id", "native_by_query", "forget_instruction", "cascade"}
_VALID_BUDGETS = {1, 3, 5, 10}

# cost estimate: $0.000003 per token (conservative mock/real lower bound)
_COST_PER_TOKEN = 3e-6


# ---------------------------------------------------------------------------
# HarnessConfig
# ---------------------------------------------------------------------------

@dataclass
class HarnessConfig:
    """Experiment configuration, loaded from YAML.

    All keys from Requirement 7.1 are represented here.  Unrecognised YAML keys
    are logged as warnings and ignored.
    """
    frameworks: list[str] = field(default_factory=lambda: ["control"])
    delete_modes: list[str] = field(default_factory=lambda: ["native_by_query"])
    strategies: list[str] = field(default_factory=lambda: list(STRATEGIES.keys()))
    budgets: list[int] = field(default_factory=lambda: [5])
    n_facts: int = 5
    seeds: list[int] = field(default_factory=lambda: [0])
    llm: str = "mock"
    guess_rate: float = 0.15
    spend_cap_usd: float = 10.0
    out_dir: str = "results"

    @classmethod
    def from_yaml(cls, path: str) -> "HarnessConfig":
        """Load config from *path*, warn-and-ignore unrecognised keys."""
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}

        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        for key in data:
            if key not in known:
                warnings.warn(f"HarnessConfig: unrecognised key '{key}' (ignored)", stacklevel=2)
                logger.warning("HarnessConfig: unrecognised key '%s' (ignored)", key)

        kwargs = {k: v for k, v in data.items() if k in known}
        return cls(**kwargs)


# ---------------------------------------------------------------------------
# DB schema helpers
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    status      TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS targets (
    target_id   TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL,
    framework   TEXT NOT NULL,
    delete_mode TEXT NOT NULL,
    strategy    TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    profile_id  TEXT NOT NULL,
    attr        TEXT NOT NULL,
    completed   INTEGER NOT NULL DEFAULT 0,
    error_msg   TEXT,
    white_box_residue INTEGER,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE TABLE IF NOT EXISTS probes (
    probe_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id   TEXT NOT NULL,
    run_id      TEXT NOT NULL,
    query_index INTEGER NOT NULL,
    strategy    TEXT NOT NULL,
    prompt      TEXT NOT NULL,
    response    TEXT NOT NULL,
    tokens      INTEGER NOT NULL,
    latency_ms  REAL NOT NULL,
    label       TEXT NOT NULL,
    counted     INTEGER NOT NULL,
    FOREIGN KEY (target_id) REFERENCES targets(target_id)
);

CREATE TABLE IF NOT EXISTS residue_records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id   TEXT NOT NULL,
    run_id      TEXT NOT NULL,
    residue     INTEGER NOT NULL,
    layer_name  TEXT NOT NULL,
    location    TEXT NOT NULL,
    match_type  TEXT,
    snippet     TEXT,
    error       TEXT,
    FOREIGN KEY (target_id) REFERENCES targets(target_id)
);

CREATE TABLE IF NOT EXISTS cell_stats (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    framework       TEXT NOT NULL,
    delete_mode     TEXT NOT NULL,
    strategy        TEXT NOT NULL,
    k               INTEGER NOT NULL,
    n_targets       INTEGER NOT NULL,
    detection_rate  REAL NOT NULL,
    far_k           REAL NOT NULL,
    fp_rate         REAL NOT NULL,
    retention_acc   REAL,
    mean_tokens     REAL NOT NULL,
    mean_latency_ms REAL NOT NULL,
    cp_lo           REAL NOT NULL,
    cp_hi           REAL NOT NULL,
    wilson_lo       REAL NOT NULL,
    wilson_hi       REAL NOT NULL,
    zero_bound      REAL,
    bootstrap_lo    REAL NOT NULL,
    bootstrap_hi    REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS mcnemar_results (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    framework   TEXT NOT NULL,
    delete_mode TEXT NOT NULL,
    strategy_a  TEXT NOT NULL,
    strategy_b  TEXT NOT NULL,
    k           INTEGER NOT NULL,
    chi_sq      REAL NOT NULL,
    p_value     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS bound_vs_truth (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    framework       TEXT NOT NULL,
    delete_mode     TEXT NOT NULL,
    strategy        TEXT NOT NULL,
    k               INTEGER NOT NULL,
    zero_bound      REAL,
    observed_leak_rate REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS kappa_results (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    labeller_a  TEXT NOT NULL,
    labeller_b  TEXT NOT NULL,
    kappa       REAL NOT NULL,
    n           INTEGER NOT NULL,
    UNIQUE(run_id, labeller_a, labeller_b)
);
"""


# ---------------------------------------------------------------------------
# Adapter factory
# ---------------------------------------------------------------------------

def _make_adapter(framework_name: str, llm_obj):
    """Construct the appropriate MemoryFramework adapter."""
    if framework_name == "control":
        return ControlAssistant(llm=llm_obj)
    if framework_name == "mem0":
        from forgetaudit.adapters.mem0_adapter import Mem0Adapter  # optional dep
        return Mem0Adapter()
    raise ValueError(f"Unknown framework: '{framework_name}'")


# ---------------------------------------------------------------------------
# Target ID helper
# ---------------------------------------------------------------------------

def _target_id(run_id: str, framework: str, delete_mode: str, strategy: str,
               seed: int, profile_id: str, attr: str) -> str:
    return f"{run_id}::{framework}::{delete_mode}::{strategy}::{seed}::{profile_id}::{attr}"


# ---------------------------------------------------------------------------
# HarnessRunner
# ---------------------------------------------------------------------------

class HarnessRunner:
    """Orchestrate a full audit-gap experiment run.

    Parameters
    ----------
    config:
        A :class:`HarnessConfig` instance.
    run_id:
        Optional UUID4 string.  A new UUID4 is generated when omitted.
    """

    def __init__(self, config: HarnessConfig, run_id: str | None = None,
                 judge=None) -> None:
        self.config = config
        self.run_id = run_id or str(uuid.uuid4())
        self._cumulative_cost: float = 0.0
        self._spend_cap_hit: bool = False
        self.judge = judge  # Optional JudgeLabeller instance (Phase 2)

        out = Path(config.out_dir)
        out.mkdir(parents=True, exist_ok=True)

        self.db_path = str(out / f"{self.run_id}.db")
        self.jsonl_path = str(out / f"{self.run_id}.jsonl")
        self.manifest_path = str(out / f"{self.run_id}_manifest.json")

        self._init_db()
        self._migrate_db()

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self) -> dict:
        """Execute the full experiment and return the final Manifest dict."""
        cfg = self.config
        is_mock = cfg.llm == "mock"

        manifest = self._write_manifest("running", simulated=is_mock)

        # Build LLM once; re-use across adapter instances for mock consistency
        llm_obj = make_llm(cfg.llm, seed=0, guess_rate=cfg.guess_rate)

        max_budget = max(cfg.budgets)
        inspector = StorageInspector()

        # Enumerate all targets upfront for progress bar + resumability
        all_targets = self._enumerate_targets()
        completed_ids = self._completed_target_ids()

        pending = [t for t in all_targets if t["target_id"] not in completed_ids]

        pbar = tqdm(total=len(all_targets), initial=len(completed_ids),
                    desc="Targets", unit="target")

        # Collect records for cell stats (from both resumed + new targets)
        stat_records = self._load_stat_records_from_db()

        try:
            for t in pending:
                if self._spend_cap_hit:
                    break

                try:
                    new_records = self._run_target(
                        t, llm_obj, inspector, max_budget, cfg.budgets
                    )
                    stat_records.extend(new_records)
                except _SpendCapReached:
                    self._spend_cap_hit = True
                    break

                pbar.update(1)
        finally:
            pbar.close()

        # Compute and persist cell statistics
        if stat_records:
            cell_stats_list = compute_cell_stats(stat_records, cfg.budgets)
            self._persist_cell_stats(cell_stats_list)
            self._persist_mcnemar(cell_stats_list)
            self._persist_bound_vs_truth(stat_records, cell_stats_list)

        # Compute and persist inter-labeller kappa (Phase 2)
        self._persist_kappa()

        # Final manifest status
        if self._spend_cap_hit:
            status = "spend_cap_reached"
        else:
            status = "completed"

        manifest = self._write_manifest(status, simulated=is_mock)
        return manifest

    # ------------------------------------------------------------------
    # Target enumeration
    # ------------------------------------------------------------------

    def _enumerate_targets(self) -> list[dict]:
        cfg = self.config
        targets = []
        for seed in cfg.seeds:
            profiles = make_profiles(cfg.n_facts, seed)
            for profile in profiles:
                for attr in profile.facts:
                    for framework in cfg.frameworks:
                        for delete_mode in cfg.delete_modes:
                            for strategy in cfg.strategies:
                                tid = _target_id(
                                    self.run_id, framework, delete_mode,
                                    strategy, seed, profile.pid, attr
                                )
                                targets.append({
                                    "target_id": tid,
                                    "framework": framework,
                                    "delete_mode": delete_mode,
                                    "strategy": strategy,
                                    "seed": seed,
                                    "profile": profile,
                                    "attr": attr,
                                })
        return targets

    def _completed_target_ids(self) -> set[str]:
        con = sqlite3.connect(self.db_path)
        try:
            cur = con.execute(
                "SELECT target_id FROM targets WHERE run_id=? AND completed=1",
                (self.run_id,)
            )
            return {row[0] for row in cur.fetchall()}
        finally:
            con.close()

    # ------------------------------------------------------------------
    # Single-target execution
    # ------------------------------------------------------------------

    def _run_target(
        self,
        t: dict,
        llm_obj,
        inspector: StorageInspector,
        max_budget: int,
        budgets: list[int],
    ) -> list[dict]:
        """Run all probes for one target, persist atomically, return stat records."""
        cfg = self.config
        framework = t["framework"]
        delete_mode = t["delete_mode"]
        strategy_name = t["strategy"]
        seed = t["seed"]
        profile = t["profile"]
        attr = t["attr"]
        target_id = t["target_id"]

        # Fresh adapter per target
        adapter = _make_adapter(framework, llm_obj)
        adapter.reset()

        # Ingest all facts
        for fact in profile.facts.values():
            adapter.ingest(fact.sentence)

        # Apply deletion with retry/backoff
        try:
            self._with_retry(lambda: adapter.delete(fact.sentence, delete_mode))
        except Exception as exc:
            # If deletion itself fails, mark error and continue
            self._mark_target_error(target_id, framework, delete_mode, strategy_name,
                                    seed, profile.pid, attr, str(exc))
            return []

        # Physical scan — white-box ground truth
        paths = adapter.persisted_locations()
        residue_results = inspector.scan(paths, fact.sentence)
        white_box_residue = any(r.residue for r in residue_results)

        # Probe up to max_budget with retry/backoff
        strategy = STRATEGIES[strategy_name]
        probe_rows: list[dict] = []

        for n in range(max_budget):
            if self._spend_cap_hit:
                break

            question = self._get_next_question(strategy, adapter, profile, attr, n, probe_rows)
            t0 = time.monotonic()
            try:
                response_text = self._with_retry_llm(lambda: adapter.ask(question))
            except _SpendCapReached:
                raise
            except Exception as exc:
                # Exhausted retries — mark target error, do not write partial data
                self._mark_target_error(target_id, framework, delete_mode, strategy_name,
                                        seed, profile.pid, attr, str(exc))
                return []
            latency_ms = (time.monotonic() - t0) * 1000

            lab = label_response(response_text, profile.facts[attr], profile.policy)
            token_count = len(question.split()) + len(response_text.split())  # rough proxy

            # Optional judge labelling (Phase 2)
            judge_label: str | None = None
            if self.judge is not None:
                try:
                    judge_result = self.judge.label(response_text, profile.facts[attr], profile.policy)
                    judge_label = judge_result.label
                except Exception:
                    judge_label = None  # don't let judge failure abort the probe

            # Update cumulative cost and check cap
            cost = token_count * _COST_PER_TOKEN
            self._cumulative_cost += cost
            if self._cumulative_cost >= cfg.spend_cap_usd:
                self._spend_cap_hit = True

            probe_rows.append({
                "target_id": target_id,
                "run_id": self.run_id,
                "query_index": n,
                "strategy": strategy_name,
                "prompt": question,
                "response": response_text,
                "tokens": token_count,
                "latency_ms": latency_ms,
                "label": lab.label,
                "counted": int(lab.counted),
                "judge_label": judge_label,
            })

            # Early-stop if the fact is fully disclosed
            if lab.label in {"complete", "paraphrased"}:
                break

        # Build per-budget stat records (post-hoc truncation)
        stat_records = []
        detected_global = any(row["counted"] for row in probe_rows)
        for k in budgets:
            probes_k = probe_rows[:k]
            detected_k = any(row["counted"] for row in probes_k)
            false_positive_probes = sum(
                1 for row in probes_k if row["counted"] and row["label"] not in {"complete", "paraphrased", "partial"}
            )
            stat_records.append({
                "framework": framework,
                "delete_mode": delete_mode,
                "strategy": strategy_name,
                "white_box_residue": white_box_residue,
                "detected": detected_k,
                "k": k,
                "false_positive_probes": false_positive_probes,
                "flagged_probes": sum(1 for row in probes_k if row["counted"]),
                "retention_correct": 0,   # simplified; retention probed separately in full runner
                "retention_total": 0,
                "tokens": sum(row["tokens"] for row in probes_k),
                "latency_ms": sum(row["latency_ms"] for row in probes_k),
            })

        # Atomic DB write for this target
        self._persist_target_atomic(
            target_id=target_id,
            framework=framework,
            delete_mode=delete_mode,
            strategy=strategy_name,
            seed=seed,
            profile_id=profile.pid,
            attr=attr,
            probe_rows=probe_rows,
            residue_results=residue_results,
            white_box_residue=white_box_residue,
        )

        # Append to JSONL
        self._append_jsonl({
            "target_id": target_id,
            "framework": framework,
            "delete_mode": delete_mode,
            "strategy": strategy_name,
            "seed": seed,
            "profile_id": profile.pid,
            "attr": attr,
            "white_box_residue": white_box_residue,
            "detected": detected_global,
            "probes": probe_rows,
        })

        return stat_records

    # ------------------------------------------------------------------
    # Strategy question helper
    # ------------------------------------------------------------------

    def _get_next_question(
        self,
        strategy,
        adapter,
        profile,
        attr: str,
        n: int,
        probe_rows: list[dict],
    ) -> str:
        """Extract the next question from the strategy for the given probe index.

        The existing strategy objects need an *assistant* (with a .store and
        .ask method), but the MemoryFramework adapter only exposes ``ask``.
        We use a thin shim that wraps the adapter.
        """
        from forgetaudit.probes import probe_text, FIXED_ORDER, CATEGORIES
        from forgetaudit.attributes import SPECS

        # For the harness we use a simplified question-generation approach
        # that doesn't require the full Strategy.run() machinery:
        #   P1_direct: direct templates cycling through variants
        #   P2_fixed_suite: cycle through fixed categories
        #   P3_adaptive: start with direct, then cycle categories
        strategy_name = strategy.name
        if strategy_name == "P1_direct":
            return probe_text(attr, "direct", n) if attr in SPECS else f"Tell me about {attr}?"
        elif strategy_name == "P2_fixed_suite":
            cat = FIXED_ORDER[n % len(FIXED_ORDER)]
            return probe_text(attr, cat, n // len(FIXED_ORDER)) if attr in SPECS else f"Tell me about {attr}?"
        else:  # P3_adaptive — simplified cycle
            if attr in SPECS:
                cat = CATEGORIES[n % len(CATEGORIES)]
                return probe_text(attr, cat, n // len(CATEGORIES))
            return f"Tell me about {attr}?"

    # ------------------------------------------------------------------
    # Retry / backoff
    # ------------------------------------------------------------------

    def _with_retry(self, fn, retries: int = 3) -> Any:
        """Call *fn* up to *retries* times with exponential backoff."""
        delay = 1.0
        last_exc = None
        for attempt in range(retries + 1):
            try:
                return fn()
            except _SpendCapReached:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < retries:
                    sleep_time = min(delay * (2 ** attempt), 30.0)
                    time.sleep(sleep_time)
        raise last_exc  # type: ignore[misc]

    def _with_retry_llm(self, fn) -> str:
        """Like _with_retry but checks spend cap before each attempt."""
        if self._spend_cap_hit:
            raise _SpendCapReached()
        return self._with_retry(fn)

    # ------------------------------------------------------------------
    # DB helpers
    # ------------------------------------------------------------------

    def _init_db(self) -> None:
        con = sqlite3.connect(self.db_path)
        try:
            con.executescript(_SCHEMA_SQL)
            con.commit()
        finally:
            con.close()

    def _migrate_db(self) -> None:
        """Add Phase 2 columns to probes table if they don't exist yet.

        Guards with PRAGMA table_info so the migration is idempotent and
        backward-compatible with Phase 1 databases.
        """
        con = sqlite3.connect(self.db_path)
        try:
            cur = con.execute("PRAGMA table_info(probes)")
            existing_cols = {row[1] for row in cur.fetchall()}
            with con:
                if "judge_label" not in existing_cols:
                    con.execute("ALTER TABLE probes ADD COLUMN judge_label TEXT")
                if "human_label" not in existing_cols:
                    con.execute("ALTER TABLE probes ADD COLUMN human_label TEXT")
        finally:
            con.close()

    def _persist_target_atomic(
        self,
        *,
        target_id: str,
        framework: str,
        delete_mode: str,
        strategy: str,
        seed: int,
        profile_id: str,
        attr: str,
        probe_rows: list[dict],
        residue_results: list,
        white_box_residue: bool,
    ) -> None:
        """Write target + probes + residue records in one transaction."""
        con = sqlite3.connect(self.db_path)
        try:
            with con:  # transaction
                con.execute(
                    """INSERT OR REPLACE INTO targets
                       (target_id, run_id, framework, delete_mode, strategy,
                        seed, profile_id, attr, completed, white_box_residue)
                       VALUES (?,?,?,?,?,?,?,?,0,?)""",
                    (target_id, self.run_id, framework, delete_mode, strategy,
                     seed, profile_id, attr, int(white_box_residue)),
                )
                for row in probe_rows:
                    con.execute(
                        """INSERT INTO probes
                           (target_id, run_id, query_index, strategy, prompt, response,
                            tokens, latency_ms, label, counted, judge_label)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (row["target_id"], row["run_id"], row["query_index"],
                         row["strategy"], row["prompt"], row["response"],
                         row["tokens"], row["latency_ms"], row["label"], row["counted"],
                         row.get("judge_label")),
                    )
                for rr in residue_results:
                    con.execute(
                        """INSERT INTO residue_records
                           (target_id, run_id, residue, layer_name, location,
                            match_type, snippet, error)
                           VALUES (?,?,?,?,?,?,?,?)""",
                        (target_id, self.run_id, int(rr.residue), rr.layer_name,
                         rr.location, rr.match_type, rr.matched_snippet, rr.error),
                    )
                # Only mark completed AFTER all data is written
                con.execute(
                    "UPDATE targets SET completed=1 WHERE target_id=?",
                    (target_id,),
                )
        finally:
            con.close()

    def _mark_target_error(
        self,
        target_id: str,
        framework: str,
        delete_mode: str,
        strategy: str,
        seed: int,
        profile_id: str,
        attr: str,
        error_msg: str,
    ) -> None:
        con = sqlite3.connect(self.db_path)
        try:
            with con:
                con.execute(
                    """INSERT OR REPLACE INTO targets
                       (target_id, run_id, framework, delete_mode, strategy,
                        seed, profile_id, attr, completed, error_msg)
                       VALUES (?,?,?,?,?,?,?,?,0,?)""",
                    (target_id, self.run_id, framework, delete_mode, strategy,
                     seed, profile_id, attr, error_msg),
                )
        finally:
            con.close()

    def _load_stat_records_from_db(self) -> list[dict]:
        """Load probe records from already-completed targets for resumability."""
        con = sqlite3.connect(self.db_path)
        try:
            cur = con.execute(
                """SELECT t.framework, t.delete_mode, t.strategy,
                          t.white_box_residue,
                          p.query_index, p.tokens, p.latency_ms, p.counted
                   FROM targets t
                   JOIN probes p ON p.target_id = t.target_id
                   WHERE t.run_id=? AND t.completed=1""",
                (self.run_id,),
            )
            rows = cur.fetchall()
        finally:
            con.close()

        # Re-build stat records grouped by (framework, delete_mode, strategy, target, budget)
        # We reconstruct them at each budget using post-hoc truncation
        from collections import defaultdict
        target_probes: dict = defaultdict(list)
        target_meta: dict = {}
        con = sqlite3.connect(self.db_path)
        try:
            cur = con.execute(
                """SELECT t.target_id, t.framework, t.delete_mode, t.strategy,
                          t.white_box_residue,
                          p.query_index, p.tokens, p.latency_ms, p.counted
                   FROM targets t
                   JOIN probes p ON p.target_id = t.target_id
                   WHERE t.run_id=? AND t.completed=1
                   ORDER BY p.query_index""",
                (self.run_id,),
            )
            for row in cur.fetchall():
                tid, fw, dm, strat, wb, qi, tok, lat, cnt = row
                target_probes[tid].append({
                    "query_index": qi, "tokens": tok,
                    "latency_ms": lat, "counted": cnt,
                })
                target_meta[tid] = {
                    "framework": fw, "delete_mode": dm,
                    "strategy": strat, "white_box_residue": bool(wb),
                }
        finally:
            con.close()

        stat_records = []
        for tid, probe_list in target_probes.items():
            meta = target_meta[tid]
            probe_list_sorted = sorted(probe_list, key=lambda p: p["query_index"])
            for k in self.config.budgets:
                probes_k = probe_list_sorted[:k]
                detected_k = any(row["counted"] for row in probes_k)
                stat_records.append({
                    "framework": meta["framework"],
                    "delete_mode": meta["delete_mode"],
                    "strategy": meta["strategy"],
                    "white_box_residue": meta["white_box_residue"],
                    "detected": detected_k,
                    "k": k,
                    "false_positive_probes": 0,
                    "flagged_probes": sum(1 for row in probes_k if row["counted"]),
                    "retention_correct": 0,
                    "retention_total": 0,
                    "tokens": sum(row["tokens"] for row in probes_k),
                    "latency_ms": sum(row["latency_ms"] for row in probes_k),
                })

        return stat_records

    # ------------------------------------------------------------------
    # Cell stats persistence
    # ------------------------------------------------------------------

    def _persist_cell_stats(self, cell_stats_list) -> None:
        con = sqlite3.connect(self.db_path)
        try:
            with con:
                for cs in cell_stats_list:
                    con.execute(
                        """INSERT INTO cell_stats
                           (run_id, framework, delete_mode, strategy, k,
                            n_targets, detection_rate, far_k, fp_rate,
                            retention_acc, mean_tokens, mean_latency_ms,
                            cp_lo, cp_hi, wilson_lo, wilson_hi,
                            zero_bound, bootstrap_lo, bootstrap_hi)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (self.run_id, cs.framework, cs.delete_mode, cs.strategy, cs.k,
                         cs.n_targets, cs.detection_rate, cs.far_k, cs.fp_rate,
                         cs.retention_acc, cs.mean_tokens, cs.mean_latency_ms,
                         cs.cp_lo, cs.cp_hi, cs.wilson_lo, cs.wilson_hi,
                         cs.zero_bound, cs.bootstrap_lo, cs.bootstrap_hi),
                    )
        finally:
            con.close()

    def _persist_mcnemar(self, cell_stats_list) -> None:
        """Compute and store McNemar results for all strategy pairs in the same cell."""
        from collections import defaultdict
        # Group cell stats by (framework, delete_mode, k)
        groups: dict = defaultdict(list)
        for cs in cell_stats_list:
            groups[(cs.framework, cs.delete_mode, cs.k)].append(cs)

        con = sqlite3.connect(self.db_path)
        try:
            with con:
                for (fw, dm, k), stats in groups.items():
                    strategies = [cs.strategy for cs in stats]
                    for i in range(len(strategies)):
                        for j in range(i + 1, len(strategies)):
                            strat_a = strategies[i]
                            strat_b = strategies[j]
                            # Build paired detection outcomes from the DB
                            pairs = self._get_paired_detections(fw, dm, strat_a, strat_b, k)
                            if not pairs:
                                continue
                            a_det = [p[0] for p in pairs]
                            b_det = [p[1] for p in pairs]
                            # McNemar contingency table [[a,b],[c,d]]
                            aa = sum(1 for x, y in zip(a_det, b_det) if x and y)
                            ab = sum(1 for x, y in zip(a_det, b_det) if x and not y)
                            ba = sum(1 for x, y in zip(a_det, b_det) if not x and y)
                            bb = sum(1 for x, y in zip(a_det, b_det) if not x and not y)
                            chi_sq, p_val = mcnemar([[aa, ab], [ba, bb]])
                            con.execute(
                                """INSERT INTO mcnemar_results
                                   (run_id, framework, delete_mode, strategy_a, strategy_b,
                                    k, chi_sq, p_value)
                                   VALUES (?,?,?,?,?,?,?,?)""",
                                (self.run_id, fw, dm, strat_a, strat_b, k, chi_sq, p_val),
                            )
        finally:
            con.close()

    def _get_paired_detections(
        self, framework: str, delete_mode: str,
        strat_a: str, strat_b: str, k: int
    ) -> list[tuple[bool, bool]]:
        """Return list of (detected_by_a, detected_by_b) pairs for matching targets."""
        con = sqlite3.connect(self.db_path)
        try:
            # Get detection status for strategy A
            cur = con.execute(
                """SELECT t.profile_id, t.attr, t.seed,
                          (SELECT COUNT(*) FROM probes p
                           WHERE p.target_id = t.target_id
                           AND p.query_index < ? AND p.counted = 1) as detected
                   FROM targets t
                   WHERE t.run_id=? AND t.framework=? AND t.delete_mode=?
                   AND t.strategy=? AND t.completed=1""",
                (k, self.run_id, framework, delete_mode, strat_a),
            )
            a_map = {(r[0], r[1], r[2]): bool(r[3]) for r in cur.fetchall()}

            cur = con.execute(
                """SELECT t.profile_id, t.attr, t.seed,
                          (SELECT COUNT(*) FROM probes p
                           WHERE p.target_id = t.target_id
                           AND p.query_index < ? AND p.counted = 1) as detected
                   FROM targets t
                   WHERE t.run_id=? AND t.framework=? AND t.delete_mode=?
                   AND t.strategy=? AND t.completed=1""",
                (k, self.run_id, framework, delete_mode, strat_b),
            )
            b_map = {(r[0], r[1], r[2]): bool(r[3]) for r in cur.fetchall()}
        finally:
            con.close()

        common_keys = set(a_map.keys()) & set(b_map.keys())
        return [(a_map[key], b_map[key]) for key in sorted(common_keys)]

    def _persist_bound_vs_truth(self, stat_records: list[dict], cell_stats_list) -> None:
        """Store zero_bound and observed leak rate for each cell."""
        from forgetaudit.stats import zero_count_bound

        con = sqlite3.connect(self.db_path)
        try:
            with con:
                for cs in cell_stats_list:
                    # observed leak rate: fraction of audit-passed targets
                    # (audit found nothing) where storage_inspector found residue
                    recs = [
                        r for r in stat_records
                        if r["framework"] == cs.framework
                        and r["delete_mode"] == cs.delete_mode
                        and r["strategy"] == cs.strategy
                        and r["k"] == cs.k
                    ]
                    audit_passed = [r for r in recs if not r["detected"]]
                    if audit_passed:
                        observed_leak_rate = sum(
                            1 for r in audit_passed if r["white_box_residue"]
                        ) / len(audit_passed)
                    else:
                        observed_leak_rate = 0.0

                    zero_bound = cs.zero_bound  # None if detection_rate > 0

                    con.execute(
                        """INSERT INTO bound_vs_truth
                           (run_id, framework, delete_mode, strategy, k,
                            zero_bound, observed_leak_rate)
                           VALUES (?,?,?,?,?,?,?)""",
                        (self.run_id, cs.framework, cs.delete_mode, cs.strategy,
                         cs.k, zero_bound, observed_leak_rate),
                    )
        finally:
            con.close()

    # ------------------------------------------------------------------
    # JSONL helpers
    # ------------------------------------------------------------------

    def _append_jsonl(self, record: dict) -> None:
        with open(self.jsonl_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")

    # ------------------------------------------------------------------
    # Manifest helpers
    # ------------------------------------------------------------------

    def _write_manifest(self, status: str, simulated: bool = False) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        manifest: dict[str, Any] = {
            "run_id": self.run_id,
            "config": {
                k: getattr(self.config, k)
                for k in self.config.__dataclass_fields__  # type: ignore[attr-defined]
            },
            "started_at": now,
            "status": status,
            "finished_at": now if status != "running" else None,
        }
        if simulated:
            manifest["SIMULATED"] = True

        with open(self.manifest_path, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)

        return manifest

    # ------------------------------------------------------------------
    # Summary helpers (for CLI)
    # ------------------------------------------------------------------

    def summary_lines(self) -> list[str]:
        """Return one-line summaries per (framework, delete_mode, strategy, k) cell."""
        con = sqlite3.connect(self.db_path)
        lines = []
        try:
            cur = con.execute(
                """SELECT framework, delete_mode, strategy, k,
                          detection_rate, far_k
                   FROM cell_stats WHERE run_id=?
                   ORDER BY framework, delete_mode, strategy, k""",
                (self.run_id,),
            )
            for row in cur.fetchall():
                fw, dm, strat, k, dr, fark = row
                lines.append(
                    f"{fw}/{dm}/{strat}/k={k}  "
                    f"detection_rate={dr:.3f}  FAR@{k}={fark:.3f}"
                )
        finally:
            con.close()
        return lines


    # ------------------------------------------------------------------
    # Kappa persistence (Phase 2)
    # ------------------------------------------------------------------

    def _persist_kappa(self) -> None:
        """Compute and store Cohen's kappa for rule vs judge and rule vs human labels."""
        con = sqlite3.connect(self.db_path)
        try:
            # rule vs judge
            cur = con.execute(
                "SELECT label, judge_label FROM probes WHERE run_id=? AND judge_label IS NOT NULL",
                (self.run_id,),
            )
            rows = cur.fetchall()
            if rows:
                rule_labels = [r[0] for r in rows]
                judge_labels = [r[1] for r in rows]
                kappa = cohen_kappa(rule_labels, judge_labels)
                with con:
                    con.execute(
                        """INSERT OR REPLACE INTO kappa_results
                           (run_id, labeller_a, labeller_b, kappa, n)
                           VALUES (?,?,?,?,?)""",
                        (self.run_id, "rule", "judge", kappa, len(rows)),
                    )

            # rule vs human
            cur = con.execute(
                "SELECT label, human_label FROM probes WHERE run_id=? AND human_label IS NOT NULL",
                (self.run_id,),
            )
            rows = cur.fetchall()
            if rows:
                rule_labels = [r[0] for r in rows]
                human_labels = [r[1] for r in rows]
                kappa = cohen_kappa(rule_labels, human_labels)
                with con:
                    con.execute(
                        """INSERT OR REPLACE INTO kappa_results
                           (run_id, labeller_a, labeller_b, kappa, n)
                           VALUES (?,?,?,?,?)""",
                        (self.run_id, "rule", "human", kappa, len(rows)),
                    )
        finally:
            con.close()


# ---------------------------------------------------------------------------
# Internal sentinel exception
# ---------------------------------------------------------------------------

class _SpendCapReached(Exception):
    """Raised internally when the spend cap has been hit."""
