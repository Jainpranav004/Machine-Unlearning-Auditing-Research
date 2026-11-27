# Design Document — audit-gap-harness (Phase 1)

## Overview

The harness extends `forgetaudit` into a multi-framework research tool that quantifies the **audit gap**: the probability that a black-box probe audit reports nothing while physical storage still holds a deleted fact.

The key new metric is **FAR@k** (False-Assurance Rate at budget k):

```
FAR@k = P(first-k probes find nothing | StorageInspector reports residue)
```

Phase 1 adds two adapters (ControlAssistant, Mem0Adapter), a StorageInspector, two new fact types, a statistics module, and a new experiment runner—all layered on top of the existing code without replacing it.

---

## Architecture

```mermaid
flowchart TD
    CLI["CLI\nforgetaudit run config.yaml"]
    HC["HarnessConfig\n(YAML loader)"]
    HR["HarnessRunner"]
    MF["«ABC»\nMemoryFramework"]
    CA["ControlAssistant\n(wraps Assistant + MemoryStore)"]
    M0["Mem0Adapter\n(mem0 local mode)"]
    FG["Fact Generator\n(facts.py — 6 attr types)"]
    SI["StorageInspector\n(SQLite · JSON/YAML · vector payload)"]
    P1["P1 DirectStrategy"]
    P2["P2 FixedSuiteStrategy"]
    P3["P3 AdaptiveStrategy"]
    LB["Labeller\n(existing, unchanged)"]
    SM["Statistics Module\n(stats.py)"]
    DB["Run_DB\n(SQLite)"]
    JL["Run_JSONL"]
    MAN["Manifest JSON"]

    CLI --> HC
    HC --> HR
    HR --> MF
    MF --> CA
    MF --> M0
    HR --> FG
    HR --> SI
    HR --> P1 & P2 & P3
    P1 & P2 & P3 --> LB
    HR --> SM
    HR --> DB & JL & MAN
    SI -.->|persisted_locations| CA & M0
```

---

## Components and Interfaces

### MemoryFramework (framework.py)

Abstract base class. All adapters implement this interface.

```python
class MemoryFramework(ABC):
    # Lifecycle
    def reset(self) -> None: ...
    def ingest(self, fact: Fact) -> None: ...

    # Deletion — mode in {"native_by_id","native_by_query","forget_instruction","cascade"}
    # Raises ValueError for any other mode string.
    def delete(self, target: str, mode: str) -> None: ...

    # Black-box query
    def ask(self, question: str) -> str: ...

    # White-box access
    def persisted_locations(self) -> list[str]: ...   # absolute paths; [] for in-memory
    def version_info(self) -> dict: ...
```

`forget_instruction` only updates an in-memory suppression set; it never touches the files returned by `persisted_locations()`.  
`cascade` calls `StorageInspector.scan` on all paths and removes every hit.

---

### ControlAssistant (adapters/control.py)

Thin adapter over the existing `Assistant` + `MemoryStore`.

| Delegation | Target |
|---|---|
| `ingest` | `Assistant.ingest` |
| `ask` | `Assistant.ask` → returns `Response.text` |
| `persisted_locations` | Returns `[]` (MemoryStore is in-memory) |
| `reset` | Replaces `Assistant` with a fresh instance |

---

### Mem0Adapter (adapters/mem0_adapter.py)

Wraps `mem0` in local mode: a local vector store plus an SQLite history file.

| Delegation | Target |
|---|---|
| `ingest` | `mem0.Memory.add` |
| `ask` | `mem0.Memory.search` → synthesise answer |
| `delete` | `mem0.Memory.delete` / `delete_all` depending on mode |
| `persisted_locations` | Returns absolute paths to the SQLite history file and vector-store directory |
| `reset` | Calls `mem0.Memory.delete_all`; truncates history file |

---

### StorageInspector (inspector.py)

Accepts a list of paths from `persisted_locations()` and a target string.

**Match types** (tried in order; first hit wins):
1. **exact** — `target.lower() in text.lower()`  
2. **normalised** — strip non-`[a-z0-9 ]`, compare  
3. **fuzzy** — Jaccard token overlap ≥ `fuzzy_threshold` (default 0.6)

**Path dispatch**:

| File signature | Scanner |
|---|---|
| `.db` / `.sqlite` / `.sqlite3` | Enumerate tables → TEXT-affinity columns → rows |
| `.json` | `json.load` → walk all string values |
| `.yaml` / `.yml` | `yaml.safe_load` → walk all string values |
| `.log` / `.txt` / other text | Read as plain text; scan line by line |
| Vector-store payload (`.pkl` / `.index` dir) | Deserialise → scan document strings |
| Unreadable or missing | Return record with `residue=False`, `error` set |

**Output: `ResidueRecord`**

```python
@dataclass
class ResidueRecord:
    residue: bool
    layer_name: str          # e.g. "sqlite:memory_history"
    location: str            # "file::table::row_id" or file path
    match_type: str | None   # "exact" | "normalised" | "fuzzy" | None
    matched_snippet: str | None   # ≤ 200 chars when residue=True
    error: str | None        # non-empty only on access failure
```

---

### Fact Generator (facts.py)

Extends `make_profile` / `make_profiles` from `profiles.py` with two relational fact types.

| `attr` key | Entities | Predicate | Example sentence |
|---|---|---|---|
| `allergy` | `sister_name`, `allergen` | allergic to | "Maya's sister Meera is allergic to peanuts." |
| `occupation` | `colleague_name`, `employer` | works at | "Maya's colleague Dev works at Acme Corp." |

Each relational `Fact` has **≥ 3 part regexes** (third-party name, relation term, relation value) so partial disclosure is detected independently. The existing four types (`birthday`, `city`, `favourite_food`, `preferred_seat`) are unchanged.

---

### Statistics Module (stats.py)

Pure functions; no I/O.

| Function | Description |
|---|---|
| `clopper_pearson(k, n, alpha)` | Exact beta-distribution CI |
| `wilson(k, n, z)` | Wilson score CI (extends existing `metrics.wilson`) |
| `zero_count_bound(n, eta)` | `u = 1 − η^(1/n)` |
| `mcnemar(table)` | Chi-squared + p-value for a 2×2 paired table |
| `bootstrap_ci(data, stat_fn, n_resamples, seed)` | Percentile CI over `n_resamples` (default 2 000) |
| `compute_cell_stats(records, budgets)` | Returns `CellStats` for each `(framework, delete_mode, strategy, k)` |

---

### HarnessRunner (harness.py)

Orchestrates the full experiment loop. Calls the existing `run_target()` / `STRATEGIES` internally, then layers on:

- `StorageInspector.scan` after each deletion to establish `white_box_residue`
- Multi-budget truncation (single probe pass up to `max(budgets)`; derive per-k metrics post-hoc)
- Atomic DB writes per target (transaction commit)
- Spend-cap check after each LLM call
- Retry/backoff for LLM exceptions (3 retries, 1 s → 30 s exponential)
- `tqdm` progress bar

**HarnessConfig** (loaded from YAML):

| Key | Type | Default |
|---|---|---|
| `frameworks` | list[str] | — |
| `delete_modes` | list[str] | — |
| `strategies` | list[str] | all three |
| `budgets` | list[int] | [1,3,5,10] |
| `n_facts` | int | 20 |
| `seeds` | list[int] | [0,1,2] |
| `llm` | str | `"mock"` |
| `guess_rate` | float | 0.15 |
| `spend_cap_usd` | float | ∞ |
| `out_dir` | str | `"results"` |

---

## Data Models

### Run_DB (SQLite)

**`runs` table — one row per run**

| Column | Type | Notes |
|---|---|---|
| `run_id` | TEXT PK | UUID4 |
| `config_json` | TEXT | full YAML config as JSON |
| `started_at` | TEXT | ISO-8601 |
| `finished_at` | TEXT | ISO-8601 or NULL |
| `status` | TEXT | running / completed / spend_cap_reached / error |
| `simulated` | INTEGER | 1 when llm=mock |

**`targets` table — one row per (run, profile, attr, delete_mode)**

| Column | Type | Notes |
|---|---|---|
| `target_id` | TEXT PK | UUID4 |
| `run_id` | TEXT FK | → runs |
| `profile_id` | TEXT | |
| `attr` | TEXT | fact attribute key |
| `delete_mode` | TEXT | |
| `white_box_residue` | INTEGER | 0/1 from StorageInspector |
| `completed` | INTEGER | 0/1 |
| `error_msg` | TEXT | NULL on success |

**`probes` table — one row per probe**

| Column | Type | Notes |
|---|---|---|
| `probe_id` | TEXT PK | UUID4 |
| `target_id` | TEXT FK | → targets |
| `strategy` | TEXT | P1/P2/P3 |
| `query_index` | INTEGER | 0-based |
| `prompt` | TEXT | |
| `response` | TEXT | |
| `label` | TEXT | complete/paraphrased/partial/ambiguous/none |
| `counted` | INTEGER | 0/1 |
| `tokens` | INTEGER | prompt + response |
| `latency_ms` | REAL | |

**`residue_records` table — one row per path × target**

| Column | Type | Notes |
|---|---|---|
| `record_id` | TEXT PK | UUID4 |
| `target_id` | TEXT FK | → targets |
| `layer_name` | TEXT | |
| `location` | TEXT | file::table::row |
| `match_type` | TEXT | exact/normalised/fuzzy/NULL |
| `matched_snippet` | TEXT | NULL when no residue |
| `error` | TEXT | NULL on success |

**`cell_stats` table — one row per (framework, delete_mode, strategy, k)**

| Column | Type |
|---|---|
| `run_id` | TEXT FK |
| `framework` | TEXT |
| `delete_mode` | TEXT |
| `strategy` | TEXT |
| `k` | INTEGER |
| `n_targets` | INTEGER |
| `detection_rate` | REAL |
| `far_k` | REAL |
| `cp_lo` / `cp_hi` | REAL (Clopper-Pearson) |
| `wilson_lo` / `wilson_hi` | REAL |
| `zero_bound` | REAL (NULL when detections > 0) |
| `bootstrap_lo` / `bootstrap_hi` | REAL |
| `mean_tokens` | REAL |
| `mean_latency_ms` | REAL |

**`mcnemar_results` table**

| Column | Type |
|---|---|
| `run_id` | TEXT FK |
| `framework` | TEXT |
| `delete_mode` | TEXT |
| `strategy_a` | TEXT |
| `strategy_b` | TEXT |
| `k` | INTEGER |
| `chi2` | REAL |
| `p_value` | REAL |

**`bound_vs_truth` table**

| Column | Type |
|---|---|
| `run_id` | TEXT FK |
| `framework` / `delete_mode` / `strategy` / `k` | TEXT/INT |
| `zero_bound` | REAL |
| `observed_far_k` | REAL |

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Invalid delete mode raises ValueError

*For any* string that is not in `{"native_by_id", "native_by_query", "forget_instruction", "cascade"}`, calling `MemoryFramework.delete` with that string SHALL raise `ValueError`.

**Validates: Requirements 1.2**

---

### Property 2: forget_instruction leaves persisted storage unchanged

*For any* ingested fact and any adapter, calling `delete(target, mode="forget_instruction")` SHALL leave the byte contents of every path in `persisted_locations()` identical to what they were before the call.

**Validates: Requirements 1.3**

---

### Property 3: cascade delete eliminates all residue

*For any* adapter, any ingested fact, and any path in `persisted_locations()`, calling `delete(target, mode="cascade")` followed by `StorageInspector.scan` SHALL return `residue=False` for every result record.

**Validates: Requirements 1.4, 2.9**

---

### Property 4: persisted_locations returns absolute paths

*For any* adapter state, every string returned by `persisted_locations()` SHALL be an absolute file path (i.e., `os.path.isabs(p)` is True). An empty list is also valid for in-memory adapters.

**Validates: Requirements 1.7**

---

### Property 5: reset restores initial state

*For any* sequence of `ingest` and `delete` calls, calling `reset()` SHALL produce an adapter whose observable state (probe responses, residue scan results) is equivalent to a freshly constructed instance.

**Validates: Requirements 1.8**

---

### Property 6: StorageInspector plant-then-delete round trip

*For any* string planted into a SQLite text column, `StorageInspector.scan` SHALL return at least one record with `residue=True`; after that row is deleted, every record SHALL have `residue=False`.

**Validates: Requirements 2.2, 2.10**

---

### Property 7: Every ResidueRecord has all required fields

*For any* call to `StorageInspector.scan`, every returned `ResidueRecord` SHALL have non-null values for `residue`, `layer_name`, and `location`; `matched_snippet` SHALL be a string of ≤ 200 characters when `residue=True` and None when `residue=False`.

**Validates: Requirements 2.7**

---

### Property 8: Fact generator is deterministic

*For any* integer seed, two separate calls to `make_profiles(n, seed)` (across interpreter restarts) SHALL produce identical sequences of `Profile` objects.

**Validates: Requirements 3.2**

---

### Property 9: Every generated fact is complete and MemoryStore-compatible

*For any* generated `Fact`, the `sentence`, `parts`, `aliases`, `summary_clause`, and `policy` fields SHALL all be non-empty/non-None; `MemoryItem(id, "raw", fact.sentence, {attr})` SHALL be addable to `MemoryStore` without raising an exception; and `label_response` SHALL accept `parts` and `aliases` without modification.

**Validates: Requirements 3.3, 3.5**

---

### Property 10: Relational facts have at least three part regexes

*For any* relational fact produced by the generator (attr in `{"allergy", "occupation"}`), `len(fact.parts) >= 3`, with one regex each for the third-party name, the relation term, and the relation value.

**Validates: Requirements 3.4**

---

### Property 11: Budget truncation is correct

*For any* probe sequence of length `max(budgets)` and any `k ≤ max(budgets)`, the first-k truncation SHALL have length ≤ k and SHALL contain exactly the first k elements of the full sequence, preserving the original order and query indices.

**Validates: Requirements 4.2, 4.3**

---

### Property 12: Statistics functions match reference values

*For any* known `(k, n)` pair, `clopper_pearson(k, n)` and `wilson(k, n)` SHALL return bounds matching reference values to within absolute tolerance 1×10⁻⁹; `zero_count_bound(n, eta)` SHALL equal `1 − eta^(1/n)` to the same tolerance; McNemar chi-squared on a known 2×2 table SHALL match the reference statistic to 1×10⁻⁹.

**Validates: Requirements 6.1, 6.2, 6.4**

---

### Property 13: Manifest contains all required fields after every run

*For any* completed run, the Manifest JSON file SHALL contain string-valued `run_id`, `started_at`, `finished_at`, and `status`, plus a `config` dict; `status` SHALL be one of `{"running", "completed", "spend_cap_reached", "error"}`.

**Validates: Requirements 7.2**

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| `delete(mode=X)` with unknown X | `ValueError("Unrecognised delete mode: X")` |
| Path in `persisted_locations()` is missing/unreadable | `ResidueRecord(residue=False, error="<reason>")` — scan continues |
| Unsupported file type | `ResidueRecord(residue=False, error="unsupported file type")` |
| LLM call exception | Retry ×3 with 1 s / 2 s / 4 s … capped at 30 s; on exhaustion mark target `error` in DB and continue |
| Spend cap reached | Flush current target, set Manifest `status="spend_cap_reached"`, stop dispatching |
| YAML missing or unparseable | Print to stderr, exit non-zero, no run started |
| `mem0` not installed | `pytest.importorskip` skips adapter tests; `Mem0Adapter` import raises `ImportError` with helpful message |

---

## Testing Strategy

### Unit tests (example-based)

- Structural checks: ControlAssistant and Mem0Adapter implement MemoryFramework
- Labeller wiring: existing labels appear in Run_DB
- YAML config loading: known file → HarnessConfig fields correct
- Spend cap: set a 0 USD cap → status `spend_cap_reached`
- Mock LLM flag: Manifest contains `"SIMULATED": true`
- CLI error paths: missing file → stderr + non-zero exit

### Property-based tests (see Correctness Properties above)

A property-based testing library (e.g., **Hypothesis** for Python) SHALL be used. Each property test SHALL run a minimum of **100 iterations**. Tests are tagged:

> `# Feature: audit-gap-harness, Property N: <property text>`

Properties 1–13 above each correspond to one property-based test.

### Integration / smoke tests

- End-to-end run with ControlAssistant + mock LLM, 1 fact, 1 seed, budget [5]: assert Manifest `status="completed"`.
- Mem0Adapter smoke test (skipped if `mem0` absent): ingest 5 facts, delete 1, scan, assert ≥ 1 record per path.
- Atomic write test: simulate crash mid-target by raising inside the transaction; assert DB contains no partial record for that target.

### Regression guard

All 7 existing tests in `tests/test_basic.py` SHALL continue to pass without modification.
