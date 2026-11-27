"""Run the full comparison from the command line.  python scripts/run_experiment.py --profiles 20 --budget 5"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from forgetaudit.report import write_reports  # noqa: E402
from forgetaudit.runner import Config, run_experiment  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", type=int, default=20)
    ap.add_argument("--budget", type=int, default=5)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--llm", default="mock", choices=["mock", "anthropic"])
    ap.add_argument("--guess-rate", type=float, default=0.15)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    cfg = Config(n_profiles=a.profiles, budget=a.budget, seeds=a.seeds, llm=a.llm, guess_rate=a.guess_rate, out_dir=a.out)
    records, rows, curve = run_experiment(cfg)
    path = write_reports(rows, curve, cfg)
    print(f"{len(records)} target runs. Report: {path}")
    for r in rows:
        print(f"{r['condition']:22} {r['strategy']:16} confirmed={r['confirmed_rate']:<6} fp={r['fp_rate']:<6} retention={r['retention_acc']}")


if __name__ == "__main__":
    main()
