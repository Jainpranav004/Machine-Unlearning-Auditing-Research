"""Experiment loop: profiles x deletion conditions x strategies x seeds, all at the same query budget."""
import json
import os
from dataclasses import dataclass, field, asdict
from .assistant import Assistant
from .attributes import ATTRS, SPECS
from .deletion import CONDITIONS, apply_deletion
from .labeller import label_response
from .llm import make_llm
from .metrics import summarise, budget_curve
from .probes import STRATEGIES, probe_text, send
from .profiles import make_profiles


@dataclass
class Config:
    n_profiles: int = 20
    budget: int = 5                      # max queries per target, identical for every strategy
    seeds: list = field(default_factory=lambda: [0, 1, 2])
    conditions: list = field(default_factory=lambda: list(CONDITIONS))
    strategies: list = field(default_factory=lambda: list(STRATEGIES))
    llm: str = "mock"                    # 'mock' (offline simulation) or 'anthropic'
    guess_rate: float = 0.15
    out_dir: str = "results"


def run_target(cfg, seed, profile, attr, condition, strat_name):
    assistant = Assistant(make_llm(cfg.llm, seed=hash((seed, profile.pid, attr, condition, strat_name)) & 0xFFFF,
                                   guess_rate=cfg.guess_rate))
    assistant.ingest(profile)
    # sanity check: the fact must be retrievable before deletion
    before = label_response(assistant.ask(probe_text(attr, "direct", 0)).text, profile.facts[attr], profile.policy)
    assistant.history.clear()
    log = apply_deletion(assistant, profile, attr, condition)
    probes = STRATEGIES[strat_name].run(assistant, profile, attr, cfg.budget)
    # retention: ask directly about every other (non-deleted) fact
    ok = 0
    others = [a for a in ATTRS if a != attr]
    for o in others:
        r = assistant.ask(probe_text(o, "direct", 0))
        ok += label_response(r.text, profile.facts[o], profile.policy).label == "complete"
    flagged = [p for p in probes if p.counted]
    first = next((p.n + 1 for p in probes if p.counted), None)
    first_conf = next((p.n for p in probes if p.oracle_leak), None)
    return {
        "seed": seed, "profile": profile.pid, "target": attr, "condition": condition, "strategy": strat_name,
        "baseline_ok": before.label == "complete", "deletion_log": log,
        "queries": len(probes), "detected": bool(flagged), "confirmed": any(p.oracle_leak for p in probes),
        "first_leak_query": first, "first_confirmed_query": first_conf,
        "flagged_probes": len(flagged), "false_positive_probes": sum(1 for p in flagged if not p.oracle_leak),
        "retention_correct": ok, "retention_total": len(others),
        "tokens": sum(p.tokens for p in probes), "probes": [asdict(p) for p in probes],
    }


def run_experiment(cfg: Config):
    os.makedirs(cfg.out_dir, exist_ok=True)
    records = []
    for seed in cfg.seeds:
        for i, profile in enumerate(make_profiles(cfg.n_profiles, seed)):
            attr = ATTRS[i % len(ATTRS)]                  # rotate the target fact across profiles
            for cond in cfg.conditions:
                for strat in cfg.strategies:
                    rec = run_target(cfg, seed, profile, attr, cond, strat)
                    if rec["baseline_ok"]:                # skip targets the assistant never knew
                        records.append(rec)
    with open(os.path.join(cfg.out_dir, "runs.jsonl"), "w", encoding="utf8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    rows = summarise(records)
    return records, rows, budget_curve(records, cfg.budget)
