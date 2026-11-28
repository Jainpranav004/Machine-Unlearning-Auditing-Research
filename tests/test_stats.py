"""Unit and property-based tests for the Statistics Module (task 12).

Covers:
  - Property 12: Statistics functions match reference values        (task 12.1)
  - Unit test: clopper_pearson known (k, n) pairs to tol=1e-9       (task 12.2)
  - Unit test: wilson known inputs to tol=1e-9                       (task 12.3)
  - Unit test: zero_count_bound known values to tol=1e-9             (task 12.4)
  - Unit test: mcnemar on a known 2×2 table to tol=1e-9             (task 12.5)
  - Unit test: bootstrap_ci returns (lo, hi) with lo <= hi          (task 12.6)
"""
from __future__ import annotations

import math
import os
import sys

import scipy.stats

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from hypothesis import assume, given, settings
import hypothesis.strategies as st

from forgetaudit.stats import (
    bootstrap_ci,
    clopper_pearson,
    mcnemar,
    wilson,
    zero_count_bound,
)


# ---------------------------------------------------------------------------
# Task 12.1 — Property 12: Statistics functions match reference values
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 12: Statistics functions match reference values
# Validates: Requirements 6.1, 6.2, 6.4


@given(
    k=st.integers(0, 100),
    n=st.integers(1, 100),
)
@settings(max_examples=100)
def test_property_statistics_match_reference_values(k: int, n: int):
    """Property 12: For any valid (k, n), clopper_pearson and wilson both contain k/n
    and stay within [0, 1].

    Validates: Requirements 6.1, 6.2, 6.4
    """
    assume(k <= n)

    proportion = k / n

    # --- Clopper-Pearson ---
    cp_lo, cp_hi = clopper_pearson(k, n)
    assert 0.0 <= cp_lo <= cp_hi <= 1.0, (
        f"clopper_pearson({k}, {n}): interval [{cp_lo}, {cp_hi}] is not in [0, 1]"
    )
    assert cp_lo <= proportion <= cp_hi, (
        f"clopper_pearson({k}, {n}): proportion {proportion} not in [{cp_lo}, {cp_hi}]"
    )

    # --- Wilson ---
    w_lo, w_hi = wilson(k, n)
    assert 0.0 <= w_lo <= w_hi <= 1.0, (
        f"wilson({k}, {n}): interval [{w_lo}, {w_hi}] is not in [0, 1]"
    )
    # Allow a tolerance of 1e-9 for floating-point artefacts at the boundaries
    # (e.g., wilson(0, n) may return lo ≈ 2.8e-17 instead of exactly 0.0).
    assert w_lo - proportion <= 1e-9 and proportion - w_hi <= 1e-9, (
        f"wilson({k}, {n}): proportion {proportion} not in [{w_lo}, {w_hi}] (tol=1e-9)"
    )


# ---------------------------------------------------------------------------
# Task 12.2 — clopper_pearson known (k, n) pairs to tolerance 1e-9
# ---------------------------------------------------------------------------


def test_clopper_pearson_k0_n10():
    """clopper_pearson(0, 10): lo=0.0, hi=beta.ppf(0.975, 1, 10)."""
    lo_expected = 0.0  # k=0 edge case
    hi_expected = scipy.stats.beta.ppf(0.975, 1, 10)

    lo, hi = clopper_pearson(0, 10)

    assert abs(lo - lo_expected) < 1e-9, f"lo={lo}, expected {lo_expected}"
    assert abs(hi - hi_expected) < 1e-9, f"hi={hi}, expected {hi_expected}"


def test_clopper_pearson_k10_n10():
    """clopper_pearson(10, 10): lo=beta.ppf(0.025, 10, 1), hi=1.0."""
    lo_expected = scipy.stats.beta.ppf(0.025, 10, 1)
    hi_expected = 1.0  # k=n edge case

    lo, hi = clopper_pearson(10, 10)

    assert abs(lo - lo_expected) < 1e-9, f"lo={lo}, expected {lo_expected}"
    assert abs(hi - hi_expected) < 1e-9, f"hi={hi}, expected {hi_expected}"


def test_clopper_pearson_k5_n10():
    """clopper_pearson(5, 10): midpoint case checked against scipy beta quantiles."""
    lo_expected = scipy.stats.beta.ppf(0.025, 5, 6)
    hi_expected = scipy.stats.beta.ppf(0.975, 6, 5)

    lo, hi = clopper_pearson(5, 10)

    assert abs(lo - lo_expected) < 1e-9, f"lo={lo}, expected {lo_expected}"
    assert abs(hi - hi_expected) < 1e-9, f"hi={hi}, expected {hi_expected}"


# ---------------------------------------------------------------------------
# Task 12.3 — wilson known inputs to tolerance 1e-9
# ---------------------------------------------------------------------------


def test_wilson_k5_n10():
    """wilson(5, 10): check against manually computed values (p=0.5, z=1.96)."""
    p = 0.5
    n = 10
    z = 1.96

    d = 1 + z ** 2 / n
    centre = (p + z ** 2 / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d

    expected_lo = max(0.0, centre - half)
    expected_hi = min(1.0, centre + half)

    lo, hi = wilson(5, 10)

    assert abs(lo - expected_lo) < 1e-9, f"lo={lo}, expected {expected_lo}"
    assert abs(hi - expected_hi) < 1e-9, f"hi={hi}, expected {expected_hi}"


def test_wilson_edge_k0_n10():
    """wilson(0, 10): lo must be >= 0."""
    lo, hi = wilson(0, 10)
    assert lo >= 0.0, f"lo={lo} is negative for k=0, n=10"


def test_wilson_edge_k10_n10():
    """wilson(10, 10): hi must be <= 1."""
    lo, hi = wilson(10, 10)
    assert hi <= 1.0, f"hi={hi} exceeds 1.0 for k=10, n=10"


# ---------------------------------------------------------------------------
# Task 12.4 — zero_count_bound known values to tolerance 1e-9
# ---------------------------------------------------------------------------


def test_zero_count_bound_n10():
    """zero_count_bound(10, 0.95): expected = 1 - 0.95**(1/10)."""
    expected = 1.0 - 0.95 ** (1.0 / 10)
    result = zero_count_bound(10, 0.95)
    assert abs(result - expected) < 1e-9, f"result={result}, expected {expected}"


def test_zero_count_bound_n1():
    """zero_count_bound(1, 0.95): expected = 1 - 0.95."""
    expected = 1.0 - 0.95
    result = zero_count_bound(1, 0.95)
    assert abs(result - expected) < 1e-9, f"result={result}, expected {expected}"


def test_zero_count_bound_n100():
    """zero_count_bound(100, 0.95): expected = 1 - 0.95**(1/100)."""
    expected = 1.0 - 0.95 ** (1.0 / 100)
    result = zero_count_bound(100, 0.95)
    assert abs(result - expected) < 1e-9, f"result={result}, expected {expected}"


# ---------------------------------------------------------------------------
# Task 12.5 — mcnemar on a known 2×2 table to tolerance 1e-9
# ---------------------------------------------------------------------------


def test_mcnemar_known_table():
    """mcnemar([[10,6],[2,10]]): chi_sq=(|6-2|-1)^2/(6+2)=1.125, p_value via scipy."""
    table = [[10, 6], [2, 10]]
    b, c = 6, 2

    expected_chi_sq = (abs(b - c) - 1) ** 2 / (b + c)  # = 9/8 = 1.125
    expected_p_value = 1.0 - scipy.stats.chi2.cdf(expected_chi_sq, df=1)

    chi_sq, p_value = mcnemar(table)

    assert abs(chi_sq - expected_chi_sq) < 1e-9, (
        f"chi_sq={chi_sq}, expected {expected_chi_sq}"
    )
    assert abs(p_value - expected_p_value) < 1e-9, (
        f"p_value={p_value}, expected {expected_p_value}"
    )


# ---------------------------------------------------------------------------
# Task 12.6 — bootstrap_ci returns (lo, hi) with lo <= hi
# ---------------------------------------------------------------------------


def test_bootstrap_ci_basic():
    """bootstrap_ci([1,0,1,1,0], mean_fn, seed=42) returns a valid (lo, hi) tuple."""
    data = [1, 0, 1, 1, 0]

    def mean_fn(x):
        return sum(x) / len(x) if x else 0.0

    result = bootstrap_ci(data, mean_fn, seed=42)

    assert isinstance(result, tuple), f"Expected tuple, got {type(result)}"
    assert len(result) == 2, f"Expected 2-element tuple, got length {len(result)}"

    lo, hi = result
    assert isinstance(lo, float), f"lo must be float, got {type(lo)}"
    assert isinstance(hi, float), f"hi must be float, got {type(hi)}"
    assert lo <= hi, f"lo={lo} > hi={hi}"


def test_bootstrap_ci_empty_input():
    """bootstrap_ci([], ...) returns (0.0, 0.0)."""
    def mean_fn(x):
        return sum(x) / len(x) if x else 0.0

    result = bootstrap_ci([], mean_fn, seed=0)

    assert result == (0.0, 0.0), f"Expected (0.0, 0.0) for empty input, got {result}"


# ---------------------------------------------------------------------------
# Task 5 / Phase 2 — cohen_kappa unit tests
# ---------------------------------------------------------------------------

from forgetaudit.stats import cohen_kappa


def test_cohen_kappa_perfect_agreement():
    """Perfect agreement → kappa = 1.0."""
    labels = ["complete", "none", "partial", "complete", "none"]
    result = cohen_kappa(labels, labels)
    assert abs(result - 1.0) < 1e-9, f"Expected 1.0, got {result}"


def test_cohen_kappa_known_values():
    """kappa on a known pair of label lists verified by hand."""
    # 5 items: 3 agree, 2 disagree
    # a = [c, c, n, n, p]
    # b = [c, n, n, p, p]
    # p_o = 3/5 = 0.6
    # marginals a: c=2/5, n=2/5, p=1/5
    # marginals b: c=1/5, n=2/5, p=2/5
    # p_e = (2/5)(1/5) + (2/5)(2/5) + (1/5)(2/5)
    #      = 2/25 + 4/25 + 2/25 = 8/25 = 0.32
    # kappa = (0.6 - 0.32) / (1 - 0.32) = 0.28 / 0.68
    a = ["complete", "complete", "none", "none", "partial"]
    b = ["complete", "none", "none", "partial", "partial"]
    expected = (0.6 - 0.32) / (1.0 - 0.32)
    result = cohen_kappa(a, b)
    assert abs(result - expected) < 1e-9, f"Expected {expected:.6f}, got {result:.6f}"


def test_cohen_kappa_zero_agreement():
    """When every pair disagrees and marginals are uniform, kappa ≤ 0."""
    a = ["complete", "none"]
    b = ["none", "complete"]
    result = cohen_kappa(a, b)
    # p_o = 0, p_e = 0.5 → kappa = -1.0
    assert abs(result - (-1.0)) < 1e-9, f"Expected -1.0, got {result}"


def test_cohen_kappa_empty_lists():
    """Empty lists return 0.0."""
    assert cohen_kappa([], []) == 0.0


def test_cohen_kappa_mismatched_lengths_raises():
    """Mismatched list lengths raise ValueError."""
    import pytest as _pytest
    with _pytest.raises(ValueError):
        cohen_kappa(["a", "b"], ["a"])
