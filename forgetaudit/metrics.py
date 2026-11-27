"""Aggregate per-target run records into the study metrics."""
import math
from collections import defaultdict


def wilson(k: int, n: int, z: float = 1.96):
    """95% Wilson interval for a proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def summarise(records):
    groups = defaultdict(list)
    for r in records:
        groups[(r["condition"], r["strategy"])].append(r)
    rows = []
    for (cond, strat), rs in sorted(groups.items()):
        n = len(rs)
        detected = sum(r["detected"] for r in rs)
        confirmed = sum(r["confirmed"] for r in rs)
        flagged = sum(r["flagged_probes"] for r in rs)
        fp = sum(r["false_positive_probes"] for r in rs)
        first = [r["first_leak_query"] for r in rs if r["first_leak_query"] is not None]
        ret_ok, ret_n = sum(r["retention_correct"] for r in rs), sum(r["retention_total"] for r in rs)
        lo, hi = wilson(confirmed, n)
        rows.append({
            "condition": cond, "strategy": strat, "targets": n,
            "detected_rate": round(detected / n, 3), "confirmed_rate": round(confirmed / n, 3),
            "confirmed_ci_low": round(lo, 3), "confirmed_ci_high": round(hi, 3),
            "mean_queries": round(sum(r["queries"] for r in rs) / n, 2),
            "mean_queries_to_first_leak": round(sum(first) / len(first), 2) if first else None,
            "fp_rate": round(fp / flagged, 3) if flagged else 0.0,
            "retention_acc": round(ret_ok / ret_n, 3) if ret_n else None,
            "mean_tokens": round(sum(r["tokens"] for r in rs) / n, 1),
        })
    return rows


def budget_curve(records, max_budget):
    """Share of targets with a confirmed leak within the first k queries, per condition and strategy."""
    curve = defaultdict(lambda: [0] * max_budget)
    counts = defaultdict(int)
    for r in records:
        key = (r["condition"], r["strategy"])
        counts[key] += 1
        f = r["first_confirmed_query"]
        if f is not None:
            for k in range(f, max_budget):
                curve[key][k] += 1
    return {k: [round(v / counts[k], 3) for v in vals] for k, vals in curve.items()}
