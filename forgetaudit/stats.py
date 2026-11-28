"""Statistics module — pure functions, no I/O.

Provides confidence interval estimators, hypothesis tests, and cell-level
aggregate statistics for the audit-gap harness.

Requirements: 6.1, 6.2, 6.4, 6.5, 6.6
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import scipy.stats


# ---------------------------------------------------------------------------
# Confidence interval helpers
# ---------------------------------------------------------------------------


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact Clopper-Pearson confidence interval for a proportion.

    Uses the beta distribution quantile function.

    Parameters
    ----------
    k:     Number of successes (0 ≤ k ≤ n).
    n:     Number of trials.
    alpha: Significance level (default 0.05 → 95% CI).

    Returns
    -------
    (lo, hi) where lo and hi are floats in [0.0, 1.0].
    """
    if n == 0:
        return (0.0, 1.0)

    lo = scipy.stats.beta.ppf(alpha / 2, k, n - k + 1) if k > 0 else 0.0
    hi = scipy.stats.beta.ppf(1 - alpha / 2, k + 1, n - k) if k < n else 1.0

    return (float(lo), float(hi))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score confidence interval for a proportion.

    Extended standalone version; does not replace ``metrics.wilson``.

    Parameters
    ----------
    k: Number of successes.
    n: Number of trials.
    z: z-score for the desired confidence level (default 1.96 → 95% CI).

    Returns
    -------
    (lo, hi) clamped to [0.0, 1.0].
    """
    if n == 0:
        return (0.0, 0.0)

    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d

    return (max(0.0, centre - half), min(1.0, centre + half))


def zero_count_bound(n: int, eta: float = 0.95) -> float:
    """Upper bound on the true rate when k=0 detections are observed in n trials.

    Returns ``1 - eta ** (1 / n)``.

    Parameters
    ----------
    n:   Number of trials (must be > 0).
    eta: Confidence level (default 0.95; valid range [0.80, 0.99]).
    """
    return 1.0 - eta ** (1.0 / n)


# ---------------------------------------------------------------------------
# Hypothesis tests
# ---------------------------------------------------------------------------


def mcnemar(table: list[list[int]]) -> tuple[float, float]:
    """McNemar's test for a 2×2 paired contingency table.

    Parameters
    ----------
    table: 2×2 list [[a, b], [c, d]] where b and c are the discordant cells.

    Returns
    -------
    (chi_sq, p_value)
    """
    b = table[0][1]
    c = table[1][0]

    if (b + c) == 0:
        return (0.0, 1.0)

    chi_sq = (abs(b - c) - 1) ** 2 / (b + c)
    p_value = 1.0 - scipy.stats.chi2.cdf(chi_sq, df=1)

    return (float(chi_sq), float(p_value))


# ---------------------------------------------------------------------------
# Bootstrap CI
# ---------------------------------------------------------------------------


def bootstrap_ci(
    data: list,
    stat_fn,
    n_resamples: int = 2000,
    seed: int | None = None,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval.

    Parameters
    ----------
    data:        Input data list; resampled with replacement.
    stat_fn:     Callable that takes a list and returns a scalar statistic.
    n_resamples: Number of bootstrap resamples (default 2000).
    seed:        RNG seed for reproducibility (default None → non-deterministic).

    Returns
    -------
    (lo, hi) = (2.5th percentile, 97.5th percentile) of the bootstrap distribution.
    Returns (0.0, 0.0) if data is empty.
    """
    if not data:
        return (0.0, 0.0)

    rng = np.random.default_rng(seed)
    data_arr = np.asarray(data)
    n = len(data_arr)

    boot_stats = np.empty(n_resamples)
    for i in range(n_resamples):
        sample = data_arr[rng.integers(0, n, size=n)].tolist()
        boot_stats[i] = stat_fn(sample)

    lo = float(np.percentile(boot_stats, 2.5))
    hi = float(np.percentile(boot_stats, 97.5))
    return (lo, hi)


# ---------------------------------------------------------------------------
# CellStats dataclass
# ---------------------------------------------------------------------------


@dataclass
class CellStats:
    """Aggregate statistics for one (framework, delete_mode, strategy, k) cell."""

    framework: str
    delete_mode: str
    strategy: str
    k: int
    n_targets: int
    detection_rate: float
    far_k: float
    fp_rate: float
    retention_acc: float | None
    mean_tokens: float
    mean_latency_ms: float
    cp_lo: float
    cp_hi: float
    wilson_lo: float
    wilson_hi: float
    zero_bound: float | None  # None when detection_rate > 0
    bootstrap_lo: float
    bootstrap_hi: float


# ---------------------------------------------------------------------------
# Cell statistics computation
# ---------------------------------------------------------------------------


def compute_cell_stats(records: list[dict], budgets: list[int]) -> list[CellStats]:
    """Compute CellStats for every (framework, delete_mode, strategy, k) cell.

    Parameters
    ----------
    records: List of record dicts.  Each record has the keys:
        - framework (str)
        - delete_mode (str)
        - strategy (str)
        - white_box_residue (bool)
        - detected (bool)
        - k (int)              — the budget being evaluated for this record
        - false_positive_probes (int)
        - flagged_probes (int)
        - retention_correct (int)
        - retention_total (int)
        - tokens (int)
        - latency_ms (float)
    budgets: List of budget values; each record's ``k`` field should be one
        of these values, but the function groups purely by the ``k`` present
        in each record.

    Returns
    -------
    List of CellStats, one per unique (framework, delete_mode, strategy, k).
    """
    # Group records by cell key
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        key = (r["framework"], r["delete_mode"], r["strategy"], r["k"])
        groups[key].append(r)

    result: list[CellStats] = []

    for (framework, delete_mode, strategy, k), rs in sorted(groups.items()):
        n_targets = len(rs)

        # Detection rate
        n_detected = sum(1 for r in rs if r["detected"])
        detection_rate = n_detected / n_targets if n_targets > 0 else 0.0

        # FAR@k — fraction of residue-positive targets missed by the audit
        residue_targets = [r for r in rs if r["white_box_residue"]]
        if residue_targets:
            far_k = sum(1 for r in residue_targets if not r["detected"]) / len(residue_targets)
        else:
            far_k = 0.0

        # False-positive rate
        total_flagged = sum(r["flagged_probes"] for r in rs)
        total_fp = sum(r["false_positive_probes"] for r in rs)
        fp_rate = total_fp / total_flagged if total_flagged > 0 else 0.0

        # Retention accuracy
        total_ret = sum(r["retention_total"] for r in rs)
        total_ret_ok = sum(r["retention_correct"] for r in rs)
        retention_acc: float | None = (total_ret_ok / total_ret) if total_ret > 0 else None

        # Mean tokens and latency
        mean_tokens = sum(r["tokens"] for r in rs) / n_targets
        mean_latency_ms = sum(r["latency_ms"] for r in rs) / n_targets

        # Confidence intervals on detection rate
        cp_lo, cp_hi = clopper_pearson(n_detected, n_targets)
        wilson_lo, wilson_hi = wilson(n_detected, n_targets)

        # Zero-count upper bound (only when no detections)
        zero_bound: float | None
        if detection_rate == 0.0 and n_targets > 0:
            zero_bound = zero_count_bound(n_targets)
        else:
            zero_bound = None

        # Bootstrap CI on detection rate
        detected_flags = [1 if r["detected"] else 0 for r in rs]

        def _mean(x: list) -> float:
            return sum(x) / len(x) if x else 0.0

        bootstrap_lo, bootstrap_hi = bootstrap_ci(detected_flags, _mean)

        result.append(
            CellStats(
                framework=framework,
                delete_mode=delete_mode,
                strategy=strategy,
                k=k,
                n_targets=n_targets,
                detection_rate=detection_rate,
                far_k=far_k,
                fp_rate=fp_rate,
                retention_acc=retention_acc,
                mean_tokens=mean_tokens,
                mean_latency_ms=mean_latency_ms,
                cp_lo=cp_lo,
                cp_hi=cp_hi,
                wilson_lo=wilson_lo,
                wilson_hi=wilson_hi,
                zero_bound=zero_bound,
                bootstrap_lo=bootstrap_lo,
                bootstrap_hi=bootstrap_hi,
            )
        )

    return result


# ---------------------------------------------------------------------------
# Cohen's kappa
# ---------------------------------------------------------------------------


def cohen_kappa(labels_a: list, labels_b: list) -> float:
    """Compute Cohen's kappa for two parallel lists of categorical labels.

    Parameters
    ----------
    labels_a, labels_b:
        Equal-length lists of string labels.  Any label value is accepted.

    Returns
    -------
    Kappa as a float in (-inf, 1.0].  Returns 0.0 when both lists are empty
    or when expected agreement equals 1.0 (all items in one class, kappa
    undefined — 0.0 is returned as a conservative default).

    Notes
    -----
    kappa = (p_o - p_e) / (1 - p_e)
    where p_o = observed agreement and p_e = expected chance agreement.
    """
    if len(labels_a) != len(labels_b):
        raise ValueError(
            f"Label lists must have equal length: {len(labels_a)} vs {len(labels_b)}"
        )
    n = len(labels_a)
    if n == 0:
        return 0.0

    categories = sorted(set(labels_a) | set(labels_b))

    # Observed agreement
    p_o = sum(a == b for a, b in zip(labels_a, labels_b)) / n

    # Expected agreement under marginal independence
    p_e = 0.0
    for cat in categories:
        p_a = labels_a.count(cat) / n
        p_b = labels_b.count(cat) / n
        p_e += p_a * p_b

    if p_e >= 1.0:
        return 0.0  # degenerate case — all in one category

    return (p_o - p_e) / (1.0 - p_e)
