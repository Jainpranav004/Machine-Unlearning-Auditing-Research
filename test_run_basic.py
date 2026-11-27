"""Run test_basic.py tests manually without pytest."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))

from tests.test_basic import (
    test_fact_known_before_deletion,
    test_d3_removes_every_copy,
    test_d2_leaves_summary_copy,
    test_d1_blocks_direct_but_not_indirect,
    test_labeller_levels,
    test_budget_is_respected_by_all_strategies,
    test_experiment_runs_and_d3_has_no_confirmed_leaks,
)

tests = [
    test_fact_known_before_deletion,
    test_d3_removes_every_copy,
    test_d2_leaves_summary_copy,
    test_d1_blocks_direct_but_not_indirect,
    test_labeller_levels,
    test_budget_is_respected_by_all_strategies,
    test_experiment_runs_and_d3_has_no_confirmed_leaks,
]

passed = failed = 0
for t in tests:
    try:
        t()
        print(f"  PASS  {t.__name__}")
        passed += 1
    except Exception as e:
        print(f"  FAIL  {t.__name__}: {e}")
        failed += 1

print(f"\n{passed} passed, {failed} failed")
if failed:
    sys.exit(1)
