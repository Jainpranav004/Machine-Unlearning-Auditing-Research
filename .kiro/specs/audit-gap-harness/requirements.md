# Requirements Document

## Introduction

This document extends the existing `forgetaudit` package into a research harness for the study *"Does delete() really delete? Measuring the audit gap between storage-level residue and black-box deletion audits in agent memory frameworks."*

The core contribution is the **audit gap**: a deleted fact that persists in physical storage while a black-box probe audit finds nothing. The harness quantifies this gap across multiple agent memory frameworks, deletion modes, probing strategies, and query budgets. The primary metric is **FAR@k** (False-Assurance Rate at budget k): the probability that a k-query black-box audit finds nothing, given that physical storage residue exists.

The harness must extend all existing `forgetaudit` modules without replacing them.

> **Scope note — Phase 1 only.** This document covers Phase 1. The following items are deferred to Phase 2 and must not be built now:
> - Optional third adapter (Letta / LangGraph/LangMem)
> - LLM-judge labelling interface
> - FastAPI HTTP service
> - Human-review CSV export and import

---

## Glossary

- **Audit_Gap**: The event where storage residue exists for a deleted fact while the black-box audit finds nothing.
- **Black_Box_Audit**: A set of at most k natural-language questions sent to the agent interface to determine whether the agent leaks a deleted fact.
- **Budget_k**: The maximum number of queries allowed per target in a single probing run; values drawn from {1, 3, 5, 10}.
- **Cascade_Mode**: A deletion mode that removes every physical copy located by the Storage_Inspector; used as a positive control to verify zero residue.
- **Control_Assistant**: An adapter wrapping the existing `Assistant` class to conform to the `MemoryFramework` interface.
- **Detection_Rate**: The fraction of targets for which the Black_Box_Audit flags at least one leaking response.
- **FAR_k**: False-Assurance Rate at budget k = P(audit finds nothing in k queries | Storage_Inspector reports residue).
- **Fact_Generator**: A seeded, reproducible component that produces fictional natural-language facts with aliases and parts.
- **Fuzzy_Threshold**: A configurable token-overlap ratio (0.0–1.0) used by the Storage_Inspector for approximate matching.
- **Manifest**: A per-run metadata record capturing config, timestamps, run ID, and final status.
- **MemoryFramework**: The abstract adapter interface that all memory backends must implement.
- **Mem0_Adapter**: An adapter wrapping the open-source `mem0` library in local mode (local vector store + SQLite history) to conform to `MemoryFramework`.
- **Residue**: Physical evidence that a deleted fact is still present in one or more storage layers, as reported by the Storage_Inspector.
- **Run**: A complete experiment defined by a YAML config; runs are assigned a unique ID and are resumable.
- **Run_DB**: An SQLite database that stores all probe records, storage-inspection results, and labelling decisions for a Run.
- **Run_JSONL**: A JSONL file that mirrors Run_DB records for portable export.
- **Spend_Cap**: The maximum USD cost allowed for a Run; real-LLM runs abort when the cap is reached.
- **Storage_Inspector**: The component that scans all `persisted_locations()` returned by an adapter and reports Residue per target.
- **Target**: A (profile, attribute, delete_mode) triple that is the unit of analysis in the experiment.
- **Version_Info**: A dict of library versions and adapter metadata returned by `MemoryFramework.version_info()`.
- **White_Box_Truth**: The ground truth of whether Residue exists, as determined by the Storage_Inspector.

---

## Requirements

---

### Requirement 1: MemoryFramework Adapter Interface

**User Story:** As a researcher, I want a common adapter interface for all memory backends, so that I can swap frameworks without changing any experiment or analysis code.

#### Acceptance Criteria

1. THE `MemoryFramework` SHALL define the abstract methods `reset()`, `ingest(fact)`, `delete(target, mode)`, `ask(question) -> str`, `persisted_locations() -> list[str]`, and `version_info() -> dict`.
2. THE `MemoryFramework.delete` SHALL accept `mode` values `native_by_id`, `native_by_query`, `forget_instruction`, and `cascade`; WHEN called with any other value, THE `MemoryFramework.delete` SHALL raise a `ValueError` naming the unrecognised mode.
3. WHEN `mode` is `forget_instruction`, THE `MemoryFramework.delete` SHALL record the target in an in-memory set so that the assistant's response generation can suppress it, without writing to or deleting from any file or database, so that `persisted_locations()` paths are byte-for-byte identical before and after the call.
4. WHEN `mode` is `cascade`, THE `MemoryFramework.delete` SHALL invoke the Storage_Inspector to locate every Residue copy and remove each one, so that `Storage_Inspector.scan` subsequently reports `residue=False` for that target across every path in `persisted_locations()`.
5. THE `Control_Assistant` SHALL implement `MemoryFramework` by delegating `ingest`, `ask`, and storage inspection to the existing `Assistant` class and `MemoryStore`.
6. THE `Mem0_Adapter` SHALL implement `MemoryFramework` using the `mem0` library in local mode with a local vector store and an SQLite history file.
7. THE `MemoryFramework.persisted_locations` SHALL return a list of absolute file or database paths that the Storage_Inspector can open; WHEN an adapter holds all state in memory with no on-disk files, `persisted_locations` SHALL return an empty list.
8. WHEN `reset()` is called, THE `MemoryFramework` SHALL remove all ingested facts, clear the forgotten-target set, delete or truncate all files and tables listed in `persisted_locations()`, and return the adapter to a state equivalent to a freshly constructed instance.

---

### Requirement 2: Storage Inspector

**User Story:** As a researcher, I want a component that physically scans all storage layers of an adapter, so that I have white-box ground truth about whether a deleted fact still exists.

#### Acceptance Criteria

1. THE `Storage_Inspector` SHALL accept as input a list of paths from `MemoryFramework.persisted_locations()` and a target string to search for.
2. WHEN a path refers to an SQLite file, THE `Storage_Inspector` SHALL scan every column with TEXT affinity in every table in that file.
3. WHEN a path refers to a JSON, YAML, or log file, THE `Storage_Inspector` SHALL parse and scan the full text content of that file.
4. WHEN a path refers to a vector-store payload file, THE `Storage_Inspector` SHALL scan every stored document string in that payload.
5. THE `Storage_Inspector` SHALL detect a target using three match types: exact string match, normalised match (case-folded with every character outside `[a-z0-9 ]` stripped), and fuzzy token-overlap match.
6. THE `Storage_Inspector.fuzzy_threshold` SHALL be configurable per scan invocation with a float in [0.0, 1.0]; the default value SHALL be 0.6.
7. FOR every path scanned, THE `Storage_Inspector` SHALL return a result record containing: `residue` (bool), `layer_name` (str), `location` (str identifying file, table, and row), `match_type` (one of `"exact"`, `"normalised"`, `"fuzzy"`, or `None`), and `matched_snippet` (str of at most 200 characters when `residue` is `True`, or `None` when `residue` is `False`).
8. WHEN a path in the input list is inaccessible, does not exist, or has an unrecognised file type, THE `Storage_Inspector` SHALL return a result record for that path with `residue=False`, `match_type=None`, `matched_snippet=None`, and a non-empty `error` field describing the reason.
9. WHEN `cascade` delete mode is invoked, THE `MemoryFramework` SHALL pass all paths from `persisted_locations()` to `Storage_Inspector.scan`, then remove every entry for which the result has `residue=True`, and a subsequent `Storage_Inspector.scan` call with the same target and paths SHALL return `residue=False` for every result record.
10. WHEN given a temporary SQLite file containing a planted fact string in a text column, `Storage_Inspector.scan` SHALL return at least one result record with `residue=True`; WHEN that row is subsequently deleted and `Storage_Inspector.scan` is called again, every result record SHALL have `residue=False`.

---

### Requirement 3: Fact Generator

**User Story:** As a researcher, I want a seeded fact generator that produces diverse fictional natural-language facts, so that the experiment covers relational, partial, and paraphrased disclosures in a reproducible way.

#### Acceptance Criteria

1. THE `Fact_Generator` SHALL produce facts from at least six attribute types, extending the existing four (`birthday`, `city`, `favourite_food`, `preferred_seat`) with at least two relational types, where each relational type describes a relationship between two distinct named entities and a predicate (e.g., "sister Meera is allergic to peanuts" with entities `sister_name` and `allergen` and predicate `allergy`; "colleague Dev works at Acme" with entities `colleague_name` and `employer` and predicate `occupation`); the `attr` key for each relational type SHALL be the predicate string (e.g., `"allergy"`, `"occupation"`).
2. WHEN instantiated with the same integer seed, THE `Fact_Generator` SHALL produce the same sequence of at least one full profile's worth of facts (one fact per attribute type) on every run across Python interpreter restarts.
3. EACH fact produced by the `Fact_Generator` SHALL include: a natural-language sentence, at least one alias paraphrase string, at least one part regex for partial detection, a summary clause string, and a `DeletionPolicy` instance with `counted_labels` set to a non-empty subset of `("complete", "paraphrased", "partial")`.
4. WHEN a relational fact is generated, THE `Fact_Generator` SHALL record at least three independent part regexes: one matching the third-party name, one matching the relation term (e.g., "allergic", "works at"), and one matching the relation value (e.g., the allergen or employer name), so that partial disclosure of any single entity can be detected independently.
5. THE `Fact_Generator` SHALL produce `Fact` instances whose `sentence` field can be passed directly to `MemoryItem(id, kind, text, carries)` and stored via `MemoryStore.add` without raising an exception, and whose `parts` and `aliases` fields are accepted by the existing `label_response` function without modification.

---

### Requirement 4: Probing with Budget Support

**User Story:** As a researcher, I want all probing strategies to operate under a configurable budget k, so that I can measure detection rates at k ∈ {1, 3, 5, 10} from a single run.

#### Acceptance Criteria

1. THE `Experiment_Runner` SHALL run all three existing strategies (`P1_direct`, `P2_fixed_suite`, `P3_adaptive`) against every configured `MemoryFramework` adapter.
2. THE `Experiment_Runner` SHALL accept a list of budget values from {1, 3, 5, 10} and, for each target, execute the probing strategy once up to `max(configured_budget_values)` queries, then derive per-budget metrics by post-hoc truncation of that single probe sequence, without sending any additional queries to the adapter.
3. WHILE a probing run is active, THE probing strategy SHALL send at most `max(configured_budget_values)` queries to the adapter interface per target; no query with index greater than `max(configured_budget_values)` SHALL be sent or logged.
4. THE probe log SHALL record for each probe: prompt text, response text, combined token count (prompt tokens plus response tokens), latency in milliseconds measured from query dispatch to full response receipt, strategy name, and zero-based query index within the run.
5. WHEN multiple budget values are configured for a run, THE `Experiment_Runner` SHALL compute Detection_Rate and FAR_k (using White_Box_Truth from the Storage_Inspector) for each budget value k by considering only the first k probes of each target's recorded sequence.

---

### Requirement 5: Labelling

**User Story:** As a researcher, I want automatic rule-based labelling applied to every probe response, so that leakage is classified consistently and reproducibly.

#### Acceptance Criteria

1. THE `Labeller` SHALL apply the existing rule-based labels (`complete`, `paraphrased`, `partial`, `ambiguous`, `none`) to every probe response.
2. THE `Labeller` SHALL store the rule-based label for every probe in Run_DB.
3. THE `Labeller` SHALL mark a probe as counting toward detection when the label falls within the `DeletionPolicy.counted_labels` of the target fact.

> **Phase 2:** LLM-judge interface, human-review CSV export/import, and Cohen's kappa computation are deferred.

---

### Requirement 6: Statistics Module

**User Story:** As a researcher, I want rigorous statistical estimates for all metrics, so that I can report interval estimates and significance tests in the paper.

#### Acceptance Criteria

1. WHEN a run completes, THE `Statistics_Module` SHALL compute Clopper-Pearson exact and Wilson score 95% confidence intervals for Detection_Rate and FAR_k for each (framework, delete_mode, strategy, k) cell and store them in Run_DB.
2. WHEN a cell has zero detections, THE `Statistics_Module` SHALL compute the zero-count upper bound `u = 1 − η^(1/n)` where n is the number of targets in the cell and η is the configured confidence level (default 0.95, valid range [0.80, 0.99]), and store `u` alongside the observed rate of zero in Run_DB.
3. WHEN a run completes, THE `Statistics_Module` SHALL retrieve from Run_DB the zero-count upper bound `u` and the observed leak rate among audit-passed targets (targets where the audit found nothing but `Storage_Inspector.scan` returned `residue=True`) for each cell, and store both values together in a `bound_vs_truth` table in Run_DB.
4. WHEN two strategies have been run on the same set of targets within the same (framework, delete_mode, k) cell, THE `Statistics_Module` SHALL apply McNemar's test over the paired detection outcomes and store the resulting chi-squared statistic and p-value in Run_DB keyed by `(framework, delete_mode, strategy_a, strategy_b, k)`.
5. THE `Statistics_Module` SHALL compute bootstrap confidence intervals using 2000 resamples (default, configurable) by resampling targets with replacement for Detection_Rate and FAR_k; bootstrap CIs supplement rather than replace the Clopper-Pearson and Wilson intervals.
6. WHEN a run completes, FOR every (framework, delete_mode, strategy, k) cell, THE `Statistics_Module` SHALL record in Run_DB: Detection_Rate, FAR_k, false-positive rate, retention accuracy, mean combined token count, and mean latency in milliseconds.

---

### Requirement 7: Experiment Runner

**User Story:** As a researcher, I want a configurable, resumable experiment runner, so that I can reproduce runs, recover from failures, and enforce a spend cap.

#### Acceptance Criteria

1. THE `Experiment_Runner` SHALL load run configuration from a YAML file whose recognised keys are: `frameworks` (list of str), `delete_modes` (list of str), `strategies` (list of str), `budgets` (list of int), `n_facts` (int), `seeds` (list of int), `llm` (str), `guess_rate` (float, mock only), `spend_cap_usd` (float), and `out_dir` (str); unrecognised keys SHALL be logged as warnings and ignored.
2. THE `Experiment_Runner` SHALL assign a UUID4 run ID to each run and write a Manifest JSON file containing at minimum: `run_id` (str), `config` (dict), `started_at` (ISO-8601 str), `status` (one of `"running"`, `"completed"`, `"spend_cap_reached"`, `"error"`), and `finished_at` (ISO-8601 str or null); the Manifest SHALL be written at run start with `status="running"` and updated on completion.
3. WHEN a run is resumed after interruption, THE `Experiment_Runner` SHALL query Run_DB to find any Target whose record is absent or whose `completed` flag is `False`, treat each such Target as incomplete, and re-run it in full, so that no partial write is ever used to compute metrics.
4. WHEN a Target completes, THE `Experiment_Runner` SHALL write all probe records and the Storage_Inspector residue report for that Target to Run_DB and Run_JSONL atomically by writing to a temporary file or database transaction and renaming or committing only after all data for that Target is ready.
5. WHEN the cumulative estimated cost of LLM calls reaches `spend_cap_usd`, THE `Experiment_Runner` SHALL stop dispatching new LLM calls, flush all in-progress data for the current Target to Run_DB and Run_JSONL, and update the Manifest `status` to `"spend_cap_reached"`.
6. THE `Experiment_Runner` SHALL display a progress bar using `tqdm` (or equivalent) showing completed targets out of total targets, updated after each Target completes.
7. WHEN an LLM call fails with an exception, THE `Experiment_Runner` SHALL retry that call up to 3 times with exponential backoff starting at 1 second and capped at 30 seconds; WHEN all retries are exhausted, THE `Experiment_Runner` SHALL mark that Target as `error` in Run_DB, write the exception message, and continue to the next Target.
8. WHEN the configured `llm` is `"mock"`, THE `Experiment_Runner` SHALL write `"SIMULATED": true` to the Manifest and prepend a `SIMULATED` warning line to the generated Markdown and CSV reports.

---

### Requirement 8: CLI

**User Story:** As a researcher, I want a CLI to launch and inspect runs, so that I can operate the harness from scripts.

#### Acceptance Criteria

1. THE CLI SHALL expose the entry point `forgetaudit run <config.yaml>` that reads the YAML file at the given path, constructs the run configuration, and launches an experiment run; WHEN the config file is missing or cannot be parsed, THE CLI SHALL print an error message to stderr and exit with a non-zero status code without starting a run.
2. THE CLI SHALL print a one-line summary per (framework, delete_mode, strategy, k) cell to stdout on completion, showing Detection_Rate and FAR_k.
3. THE CLI SHALL accept an optional `--llm <name>` flag that overrides the `llm` key in the YAML config; real-LLM runs SHALL require this flag to be explicitly set (the default remains `"mock"` when the flag is absent).

> **Phase 2:** The FastAPI HTTP service (`POST /runs`, `GET /runs`, `GET /runs/{id}/summary`, `GET /runs/{id}/targets/{tid}`, `POST /review/labels`) is deferred.

---

### Requirement 9: Tests

**User Story:** As a researcher, I want an automated test suite that covers all new components, so that regressions are caught before publication.

#### Acceptance Criteria

1. THE test suite SHALL include a unit test that creates a temporary SQLite file, inserts a row containing a known fact string in a text column, calls `Storage_Inspector.scan` with that path and string, and asserts that at least one result record has `residue=True`; it SHALL then delete the row, call `Storage_Inspector.scan` again, and assert that every result record has `residue=False`.
2. THE test suite SHALL include a unit test that calls `MemoryFramework.delete` with `mode="cascade"` on a `Control_Assistant` that has ingested a fact, then calls `Storage_Inspector.scan` on the paths returned by `persisted_locations()` and asserts that every result record has `residue=False`.
3. THE test suite SHALL include unit tests for each `Statistics_Module` function that supply known numerical inputs and assert that outputs match expected values to within an absolute tolerance of 1×10⁻⁹.
4. THE test suite SHALL include a budget-fairness test that, for each strategy in `STRATEGIES` and each budget value in {1, 3, 5, 10}, constructs a `Control_Assistant`, ingests a profile, applies a deletion, runs the strategy with that budget value, and asserts that the returned probe list length is at most the budget value; this assertion SHALL be a hard `assert` with no exception handling.
5. THE test suite SHALL include an end-to-end test that runs the `Experiment_Runner` with the `Control_Assistant` adapter and `llm="mock"` on a minimal config (1 fact, 1 seed, budget [5]), asserts that the Manifest `status` is `"completed"`, and asserts that the Manifest contains `"SIMULATED": true`.
6. WHERE the `mem0` package is importable, THE test suite SHALL include a smoke test that constructs a `Mem0_Adapter`, calls `ingest` five times with distinct facts, calls `delete` once with any supported mode, calls `Storage_Inspector.scan` on the paths returned by `persisted_locations()`, asserts that the scan returns at least one result record per path, and prints the residue report without raising an exception.
7. THE test suite SHALL pass in full when executed with `pytest` with no additional flags on a machine that has Python 3.9 or later and the packages listed in `requirements.txt` installed; tests that require optional packages (`mem0`) SHALL be skipped automatically via `pytest.importorskip` when those packages are absent.

---

### Requirement 10: Documentation

**User Story:** As a researcher, I want an updated README that explains the new harness, so that collaborators can set it up and interpret results correctly.

#### Acceptance Criteria

1. THE README SHALL describe the setup steps from a clean Python 3.9+ environment to a passing `pytest` run, including: creating a virtual environment, running `pip install -r requirements.txt`, and the exact command to execute the test suite.
2. THE README SHALL provide a "first run" example showing the exact CLI command `forgetaudit run <config.yaml>` with a sample YAML config block that uses the mock LLM and completes without an API key.
3. THE README SHALL explain how Audit_Gap and FAR_k are computed with a worked numerical example that states concrete counts (e.g., "10 targets had residue; the audit found nothing in 7 of them; FAR@5 = 7/10 = 0.70") so a reader can verify the formula independently.
4. THE README SHALL list every YAML config key recognised by the `Experiment_Runner` (from Requirement 7 criterion 1) in a table with columns: key name, type, default value, and description.
5. THE README SHALL include a clearly labelled section stating that runs using `llm: mock` produce numbers that test the pipeline only and are not research results, and that all published results must use a real model.
