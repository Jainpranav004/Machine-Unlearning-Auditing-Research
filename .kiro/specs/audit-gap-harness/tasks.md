# Implementation Plan: audit-gap-harness (Phase 1)

## Overview

Layer a multi-framework research harness on top of the existing `forgetaudit` package. The harness adds a common adapter interface, two memory-backend adapters, a physical-storage inspector, extended fact types, a statistics module, a new experiment runner, and a CLI — all without touching any existing file.

## Tasks

- [x] 1. StorageInspector — implementation
  - Create `forgetaudit/inspector.py` with the `ResidueRecord` dataclass and the `StorageInspector` class.
  - Implement path dispatch: SQLite (`.db` / `.sqlite` / `.sqlite3`), JSON, YAML, log/txt, and vector-store payload (`.pkl` / `.index` dir).
  - Implement the three match types in order: exact → normalised → fuzzy (Jaccard token overlap, default threshold 0.6).
  - Return `ResidueRecord(residue=False, error=…)` for missing, unreadable, or unsupported paths without raising.
  - `cascade` delete support: scan all paths, then remove every hit row/key.
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9_

- [x] 2. StorageInspector — unit tests
  - Create `tests/test_inspector.py`.
  - [x] 2.1 Plant-and-delete round trip: create a temp SQLite file, insert a row, assert `residue=True`; delete the row, assert all `residue=False`.
    - _Requirements: 2.10, 9.1_
  - [x] 2.2 Write property test for StorageInspector plant-and-delete round trip
    - **Property 6: StorageInspector plant-then-delete round trip**
    - **Validates: Requirements 2.2, 2.10**
  - [x] 2.3 Write property test for ResidueRecord field completeness
    - **Property 7: Every ResidueRecord has all required fields**
    - **Validates: Requirements 2.7**
  - [x] 2.4 Test exact, normalised, and fuzzy match modes against known strings.
  - [x] 2.5 Test that a missing path returns `residue=False` with a non-empty `error`.
  - [x] 2.6 Test that an unsupported file type returns `residue=False` with error `"unsupported file type"`.
  - [x] 2.7 Test JSON and YAML scanning against known fixtures.
  - _Requirements: 2.1, 2.5, 2.6, 2.7, 2.8_

- [x] 3. Mem0Adapter — implementation
  - Create `forgetaudit/adapters/__init__.py` (empty or re-exports).
  - Create `forgetaudit/adapters/mem0_adapter.py` wrapping `mem0` local mode.
  - `ingest` → `mem0.Memory.add`; `ask` → `mem0.Memory.search` + synthesise; `delete` → `mem0.Memory.delete` / `delete_all` by mode; `reset` → `delete_all` + truncate history file.
  - `persisted_locations()` returns absolute paths to the SQLite history file and the vector-store directory.
  - Raise `ImportError` with a helpful message when `mem0` is absent.
  - _Requirements: 1.6, 1.7_

- [x] 4. Mem0Adapter — smoke test
  - Create `tests/test_mem0_smoke.py`.
  - Guard the entire module with `pytest.importorskip("mem0")`.
  - Ingest 5 distinct facts, delete 1, call `StorageInspector.scan` on `persisted_locations()`, assert ≥ 1 result record per path, print the residue report.
  - _Requirements: 9.6_

- [x] 5. MemoryFramework ABC — implementation
  - Create `forgetaudit/framework.py` with the `MemoryFramework` ABC.
  - Declare abstract methods: `reset()`, `ingest(fact)`, `delete(target, mode)`, `ask(question) -> str`, `persisted_locations() -> list[str]`, `version_info() -> dict`.
  - In the concrete `delete` base method, raise `ValueError("Unrecognised delete mode: {mode}")` for any mode not in `{"native_by_id", "native_by_query", "forget_instruction", "cascade"}`.
  - `forget_instruction` updates only an in-memory suppression set; files are untouched.
  - `cascade` calls `StorageInspector.scan` on all paths and removes every hit.
  - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [x] 6. MemoryFramework ABC — unit tests
  - Create `tests/test_framework.py`.
  - [x] 6.1 Write property test for invalid delete mode raising ValueError
    - **Property 1: Invalid delete mode raises ValueError**
    - **Validates: Requirements 1.2**
  - [x] 6.2 Write property test for forget_instruction leaving persisted storage unchanged
    - **Property 2: forget_instruction leaves persisted storage unchanged**
    - **Validates: Requirements 1.3**
  - [x] 6.3 Write property test for cascade delete eliminating all residue
    - **Property 3: cascade delete eliminates all residue**
    - **Validates: Requirements 1.4, 2.9**
  - [x] 6.4 Write property test for persisted_locations returning absolute paths
    - **Property 4: persisted_locations returns absolute paths**
    - **Validates: Requirements 1.7**
  - [x] 6.5 Write property test for reset restoring initial state
    - **Property 5: reset restores initial state**
    - **Validates: Requirements 1.8**
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.7, 1.8_

- [x] 7. ControlAssistant adapter — implementation
  - Create `forgetaudit/adapters/control.py` wrapping the existing `Assistant` + `MemoryStore`.
  - `ingest` → `Assistant.ingest`; `ask` → `Assistant.ask` returning `Response.text`; `persisted_locations` → `[]`; `reset` → replace `Assistant` with a fresh instance.
  - Confirm `ControlAssistant` passes `isinstance(adapter, MemoryFramework)`.
  - _Requirements: 1.5, 1.7_

- [x] 8. ControlAssistant — unit tests
  - Add tests to `tests/test_framework.py` (or a separate file — keep `test_basic.py` unchanged).
  - Verify `ControlAssistant` is a subclass of `MemoryFramework`.
  - Verify `persisted_locations()` returns `[]`.
  - Test cascade delete on `ControlAssistant`: ingest a fact, call `delete(target, "cascade")`, scan `persisted_locations()`, assert all `residue=False`.
  - _Requirements: 9.2_

- [x] 9. Extended Fact Generator — implementation
  - Create `forgetaudit/facts.py`.
  - Import and re-export `make_profiles` from `profiles.py`; override or extend `make_profile` to also generate `allergy` and `occupation` relational facts.
  - `allergy` entities: `sister_name`, `allergen`; predicate `allergy`; example `"Maya's sister Meera is allergic to peanuts."`.
  - `occupation` entities: `colleague_name`, `employer`; predicate `occupation`; example `"Maya's colleague Dev works at Acme Corp."`.
  - Each relational `Fact` has ≥ 3 part regexes (third-party name regex, relation-term regex, relation-value regex).
  - Existing four attribute types (`birthday`, `city`, `favourite_food`, `preferred_seat`) are unchanged.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 10. Extended Fact Generator — unit tests
  - Create `tests/test_facts.py`.
  - [x] 10.1 Write property test for fact generator determinism
    - **Property 8: Fact generator is deterministic**
    - **Validates: Requirements 3.2**
  - [x] 10.2 Write property test for generated facts being complete and MemoryStore-compatible
    - **Property 9: Every generated fact is complete and MemoryStore-compatible**
    - **Validates: Requirements 3.3, 3.5**
  - [x] 10.3 Write property test for relational facts having at least three part regexes
    - **Property 10: Relational facts have at least three part regexes**
    - **Validates: Requirements 3.4**
  - [x] 10.4 Test that `make_profiles` from `facts.py` returns profiles with all 6 attribute keys.
  - [x] 10.5 Test allergy and occupation sentences match the expected predicate pattern.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 11. Statistics Module — implementation
  - Create `forgetaudit/stats.py` with pure functions and no I/O.
  - Implement `clopper_pearson(k, n, alpha=0.05)` using `scipy.stats.beta`.
  - Implement `wilson(k, n, z=1.96)` (extends but does not replace `metrics.wilson`).
  - Implement `zero_count_bound(n, eta=0.95)` → `1 − eta^(1/n)`.
  - Implement `mcnemar(table)` → chi-squared + p-value for a 2×2 paired table.
  - Implement `bootstrap_ci(data, stat_fn, n_resamples=2000, seed=None)` using percentile method.
  - Implement `compute_cell_stats(records, budgets)` → `CellStats` dataclass for each `(framework, delete_mode, strategy, k)` cell.
  - _Requirements: 6.1, 6.2, 6.4, 6.5, 6.6_

- [x] 12. Statistics Module — unit tests
  - Create `tests/test_stats.py`.
  - [x] 12.1 Write property test for statistics functions matching reference values
    - **Property 12: Statistics functions match reference values**
    - **Validates: Requirements 6.1, 6.2, 6.4**
  - [x] 12.2 Test `clopper_pearson` with known (k, n) pairs to tolerance 1×10⁻⁹.
  - [x] 12.3 Test `wilson` with known inputs to tolerance 1×10⁻⁹.
  - [x] 12.4 Test `zero_count_bound` with known n and eta to tolerance 1×10⁻⁹.
  - [x] 12.5 Test `mcnemar` on a known 2×2 table to tolerance 1×10⁻⁹.
  - [x] 12.6 Test `bootstrap_ci` returns a tuple of two floats with lo ≤ hi.
  - _Requirements: 9.3_

- [x] 13. HarnessRunner — implementation
  - Create `forgetaudit/harness.py`.
  - Define `HarnessConfig` dataclass loaded from YAML; warn-and-ignore unrecognised keys.
  - Define `HarnessRunner` orchestrating the full experiment loop.
  - Assign UUID4 `run_id` per run; write Manifest JSON at start (`status="running"`) and update on finish.
  - Create Run_DB (SQLite) with tables: `runs`, `targets`, `probes`, `residue_records`, `cell_stats`, `mcnemar_results`, `bound_vs_truth`.
  - Write Run_JSONL mirroring Run_DB target records.
  - After each deletion, call `StorageInspector.scan` to establish `white_box_residue`.
  - Single probe pass to `max(budgets)` queries; derive per-k metrics by post-hoc truncation.
  - Atomic DB write per target (transaction; mark `completed=1` only after all probe and residue records inserted).
  - After every LLM call, check cumulative spend; set `status="spend_cap_reached"` and stop when cap is reached.
  - Retry/backoff on LLM exceptions: 3 retries, exponential 1 s / 2 s / 4 s capped at 30 s; on exhaustion mark target `error` and continue.
  - `tqdm` progress bar: completed targets / total targets.
  - Write `"SIMULATED": true` to Manifest when `llm="mock"`.
  - Resumability: on resume, query Run_DB for targets with `completed=0` or absent and re-run only those.
  - Compute and store `cell_stats`, `mcnemar_results`, and `bound_vs_truth` via `stats.py` after all targets complete.
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8_

- [x] 14. Checkpoint — ensure all tests pass so far
  - Run `pytest tests/test_inspector.py tests/test_framework.py tests/test_facts.py tests/test_stats.py` and confirm all pass.
  - Run `pytest tests/test_basic.py` and confirm all 7 existing tests still pass.
  - Ask the user if any issues arise before continuing.

- [x] 15. HarnessRunner — unit tests
  - Create `tests/test_harness.py`.
  - [x] 15.1 Write property test for budget truncation correctness
    - **Property 11: Budget truncation is correct**
    - **Validates: Requirements 4.2, 4.3**
  - [x] 15.2 Write property test for Manifest containing all required fields after every run
    - **Property 13: Manifest contains all required fields after every run**
    - **Validates: Requirements 7.2**
  - [x] 15.3 End-to-end test: run `HarnessRunner` with `ControlAssistant` and `llm="mock"`, 1 fact, 1 seed, budget [5]; assert Manifest `status="completed"` and `"SIMULATED": true`.
    - _Requirements: 9.5_
  - [x] 15.4 Spend-cap test: set `spend_cap_usd=0`; assert Manifest `status="spend_cap_reached"`.
    - _Requirements: 7.5_
  - [x] 15.5 Atomic write test: simulate an exception mid-target inside the transaction; assert Run_DB contains no partial record for that target.
    - _Requirements: 7.4_
  - [x] 15.6 Budget-fairness test: for each strategy in `STRATEGIES` and each budget in {1, 3, 5, 10}, ingest a profile, apply a deletion, run the strategy, assert probe list length ≤ budget.
    - _Requirements: 9.4_
  - [x] 15.7 YAML config loading: supply a known YAML file and assert all `HarnessConfig` fields are correct.
    - _Requirements: 7.1_
  - _Requirements: 4.2, 4.3, 7.1, 7.2, 7.4, 7.5, 7.8, 9.4, 9.5_

- [x] 16. CLI entry point and example config
  - Create `forgetaudit/__main__.py` implementing `forgetaudit run <config.yaml>`.
  - Accept `--llm <name>` flag overriding the YAML `llm` key (default remains `"mock"` when absent).
  - On missing or unparseable YAML: print error to stderr, exit non-zero, start no run.
  - On completion: print one-line summary per `(framework, delete_mode, strategy, k)` cell showing Detection_Rate and FAR_k.
  - Create `configs/example.yaml` with mock LLM, `ControlAssistant`, all three strategies, budgets [1,3,5,10], n_facts=5, seeds=[0].
  - _Requirements: 8.1, 8.2, 8.3_

- [x] 17. README update
  - Add a **Setup** section: create venv → `pip install -r requirements.txt` → `pytest`.
  - Add a **First Run** section with the exact command `forgetaudit run configs/example.yaml` and the sample YAML block from `configs/example.yaml`.
  - Add an **Audit Gap and FAR@k** section with the formula and a worked numerical example (e.g., 10 targets had residue; audit found nothing in 7; FAR@5 = 7/10 = 0.70).
  - Add a **Config Reference** table with columns: key, type, default, description — covering all keys from Requirement 7.1.
  - Add a **Simulated Runs** warning section stating mock-LLM numbers are pipeline tests only, not research results.
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5_

- [x] 18. Final checkpoint — full suite
  - Run `pytest` with no additional flags and confirm every test passes (including the 7 existing tests in `test_basic.py`).
  - Confirm `pytest.importorskip` skips `test_mem0_smoke.py` gracefully when `mem0` is absent.
  - Ask the user if questions arise.

## Notes

- Tasks in `test_basic.py` must continue to pass unmodified throughout all phases.
- Property-based tests use Hypothesis and run ≥ 100 iterations each; tag each with `# Feature: audit-gap-harness, Property N: <text>`.
- `mem0` tests are guarded with `pytest.importorskip("mem0")`; they run only when the package is installed.
- `ControlAssistant.persisted_locations()` returns `[]`, so StorageInspector scans produce empty results for it — cascade delete is a no-op for ControlAssistant, which is the expected positive-control behaviour.
- The existing `metrics.wilson` in `metrics.py` is not modified; `stats.wilson` in `stats.py` is the extended version.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7", "3"] },
    { "id": 2, "tasks": ["4", "5", "7"] },
    { "id": 3, "tasks": ["6.1", "6.2", "6.3", "6.4", "6.5", "8", "9"] },
    { "id": 4, "tasks": ["10.1", "10.2", "10.3", "10.4", "10.5", "11"] },
    { "id": 5, "tasks": ["12.1", "12.2", "12.3", "12.4", "12.5", "12.6", "13"] },
    { "id": 6, "tasks": ["15.1", "15.2", "15.3", "15.4", "15.5", "15.6", "15.7", "16"] },
    { "id": 7, "tasks": ["17"] }
  ]
}
```
