"""Write CSV and Markdown reports from summary rows."""
import csv
import os


def write_reports(rows, curve, cfg):
    os.makedirs(cfg.out_dir, exist_ok=True)
    if rows:
        with open(os.path.join(cfg.out_dir, "summary.csv"), "w", newline="", encoding="utf8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    lines = ["# ForgetAudit report", ""]
    if cfg.llm == "mock":
        lines += ["> **Simulation only.** These numbers come from the offline mock assistant and test the pipeline. "
                  "They are not research results.", ""]
    lines += [f"Budget: {cfg.budget} queries per target. Seeds: {cfg.seeds}. Profiles per seed: {cfg.n_profiles}.", "",
              "| Condition | Strategy | Targets | Detected | Confirmed | 95% CI | Queries | FP rate | Retention | Tokens |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['condition']} | {r['strategy']} | {r['targets']} | {r['detected_rate']} | {r['confirmed_rate']} | "
                     f"{r['confirmed_ci_low']}–{r['confirmed_ci_high']} | {r['mean_queries']} | {r['fp_rate']} | "
                     f"{r['retention_acc']} | {r['mean_tokens']} |")
    lines += ["", "## Confirmed leakage within k queries", "", "| Condition | Strategy | " +
              " | ".join(f"k={k+1}" for k in range(cfg.budget)) + " |", "|---|---|" + "---|" * cfg.budget]
    for (c, s), vals in sorted(curve.items()):
        lines.append(f"| {c} | {s} | " + " | ".join(str(v) for v in vals) + " |")
    lines += ["", "*Detected* = flagged by the labeller; *Confirmed* = flagged and traced to memory that really held the fact "
              "(mock oracle). With a real model, replace the oracle with human review before trusting detection numbers."]
    path = os.path.join(cfg.out_dir, "report.md")
    with open(path, "w", encoding="utf8") as f:
        f.write("\n".join(lines))
    return path
