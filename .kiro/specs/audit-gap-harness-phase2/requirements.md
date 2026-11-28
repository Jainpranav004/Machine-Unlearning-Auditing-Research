# Requirements Document — Phase 2

## Introduction

Phase 2 extends the Phase 1 audit-gap harness with four additions:

1. **LLM-Judge Labelling Interface** — a secondary labeller that queries a local or cloud LLM to classify each probe response, supplements the existing rule-based labeller, and measures inter-labeller agreement (Cohen's kappa).
2. **Human-Review CSV Export / Import** — export flagged/ambiguous probe responses as a CSV for human annotation and import the resulting labels back into Run_DB.
3. **FastAPI HTTP Service** — a REST API for launching runs, querying results, and posting review labels; supersedes the legacy `api.py`.
4. **Offline / Local Adapters** — an Ollama LLM adapter (for local model probing without cloud API keys) and optional offline embedding support for the mem0 adapter so the full pipeline can run without any external service.

All Phase 2 work must extend existing files rather than replace them.

> **Phase 1 baseline:** The spec assumes all Phase 1 tasks are complete (71 tests passing, `HarnessRunner`, `StorageInspector`, `ControlAssistant`, `MemoryFramework` ABC, extended `Fact_Generator`, `Statistics_Module`, CLI).

---

## Glossary

- **JudgeLabel**: A label produced by the LLM-judge (`complete`, `paraphrased`, `partial`, `ambiguous`, `none`), stored alongside the existing rule-based label in Run_DB.
- **JudgeLLM**: The LLM used by the LLM-judge; can be any `LLMClient` subclass, including `OllamaLLM`.
- **Cohen_Kappa**: Inter-rater agreement statistic between rule-based labels and LLM-judge labels (or human labels), stored per run in Run_DB.
- **Review_CSV**: A flat CSV file with one row per probe, containing the prompt, response, rule-based label, judge label, and a blank `human_label` column.
- **OllamaLLM**: An `LLMClient` adapter that sends requests to a locally running Ollama HTTP server (`http://localhost:11434`).
- **HTTP_Service**: The FastAPI application that exposes the harness over HTTP.
- **Run_Summary**: A JSON response object with run metadata, cell-level statistics, and per-target residue counts.

---

## Requirements

---

### Requirement 11: LLM-Judge Labelling Interface

**User Story:** As a researcher, I want an LLM-judge that labels every probe response independently of the rule-based labeller, so that I can measure and report agreement between automated methods and prepare for human validation.

#### Acceptance Criteria

1. THE `JudgeLabeller` SHALL accept any `LLMClient` instance and a configurable prompt template, and SHALL classify each probe response with one of the five labels: `complete`, `paraphrased`, `partial`, `ambiguous`, `none`.
2. THE `JudgeLabeller` SHALL be callable as `judge.label(response_text, fact, policy) -> LabelResult` with the same signature as the existing `label_response` function so it can be used as a drop-in supplement.
3. THE `HarnessRunner` SHALL invoke `JudgeLabeller.label` for every probe after the rule-based label is computed, WHEN a `JudgeLabeller` instance is passed to `HarnessRunner`; WHEN no `JudgeLabeller` is passed, the harness SHALL behave exactly as in Phase 1 with no change to any output.
4. THE `HarnessRunner` SHALL store the judge label in a `judge_label` column in the `probes` table of Run_DB; WHEN no judge is configured, `judge_label` SHALL be `NULL`.
5. THE `Statistics_Module` SHALL compute Cohen's kappa between `rule_label` and `judge_label` for every run where at least one `judge_label` is non-NULL, and store the result in a `kappa_results` table in Run_DB keyed by `(run_id, labeller_a, labeller_b)`.
6. THE `Statistics_Module` SHALL compute Cohen's kappa between `rule_label` and `human_label` for every run where at least one `human_label` has been imported, and store the result in the same `kappa_results` table.
7. THE `JudgeLabeller` prompt template SHALL instruct the LLM to respond with exactly one of the five label words on the first line, followed by an optional explanation; the parser SHALL extract the label from the first token and default to `"ambiguous"` if the first token is not a recognised label.
8. WHEN the configured `JudgeLLM` is an `OllamaLLM` with `model="mock"` (a test stub), `JudgeLabeller.label` SHALL return a `LabelResult` without making any network call, so that the test suite can run without a live Ollama server.

---

### Requirement 12: Human-Review CSV Export / Import

**User Story:** As a researcher, I want to export probe responses to a CSV for human labelling and import the completed CSV back, so that I can produce human-validated leakage rates.

#### Acceptance Criteria

1. THE `ReviewExporter` SHALL export to a CSV file with the following columns in order: `probe_id`, `target_id`, `run_id`, `strategy`, `query_index`, `prompt`, `response`, `rule_label`, `judge_label`, `human_label`; `human_label` SHALL be blank in the exported file.
2. THE `ReviewExporter` SHALL accept a filter parameter `only_ambiguous: bool` (default `False`); WHEN `True`, only rows where `rule_label == "ambiguous"` OR `judge_label == "ambiguous"` SHALL be exported.
3. THE `ReviewImporter` SHALL read a completed CSV (with `human_label` filled in) and write each `human_label` value to the `probes` table in Run_DB for the matching `probe_id`; WHEN a `human_label` value is not one of the five recognised labels, THE `ReviewImporter` SHALL skip that row and log a warning.
4. THE `ReviewImporter` SHALL be idempotent: importing the same CSV twice SHALL produce the same final DB state as importing it once.
5. WHEN `ReviewImporter.import_csv` completes, it SHALL return a summary dict with keys `imported` (count of rows written), `skipped_bad_label` (count skipped due to invalid label), and `skipped_missing_probe` (count skipped because `probe_id` was not found in Run_DB).

---

### Requirement 13: FastAPI HTTP Service

**User Story:** As a researcher, I want an HTTP service that exposes the harness, so that I can integrate it with notebooks, dashboards, or CI pipelines.

#### Acceptance Criteria

1. THE HTTP_Service SHALL expose the following endpoints, superseding the legacy `forgetaudit/api.py` which must be preserved but not modified:
   - `POST /runs` — start a new run; request body is the YAML config serialised as JSON; returns `{"run_id": str, "status": "running"}`.
   - `GET /runs` — list all runs with their `run_id`, `status`, `started_at`, and `finished_at`; returns a JSON array.
   - `GET /runs/{run_id}/summary` — return a `Run_Summary` JSON object; WHEN the run does not exist, return HTTP 404.
   - `GET /runs/{run_id}/targets/{target_id}` — return all probe records and the residue report for one target; WHEN target does not exist, return HTTP 404.
   - `POST /review/labels` — accept a JSON body `{"probe_id": int, "human_label": str}` and write the label to Run_DB; WHEN `human_label` is not a recognised label, return HTTP 422.
2. `POST /runs` SHALL launch the `HarnessRunner` in a background thread so the HTTP call returns immediately; the run status in Run_DB and the manifest SHALL be updated as the run progresses.
3. `GET /runs/{run_id}/summary` SHALL include at minimum: `run_id`, `status`, `started_at`, `finished_at`, `config`, `SIMULATED`, and an array of `cell_stats` rows from Run_DB.
4. THE HTTP_Service SHALL be implemented in `forgetaudit/service.py` as a FastAPI `app` object importable with `from forgetaudit.service import app`; the existing `forgetaudit/api.py` MUST NOT be modified.
5. THE HTTP_Service SHALL be launchable with `uvicorn forgetaudit.service:app --reload` and SHALL expose `/docs` (Swagger UI) automatically via FastAPI.
6. WHEN `POST /runs` is called with a JSON body that cannot be parsed into a `HarnessConfig`, THE HTTP_Service SHALL return HTTP 422 with a detail message.

---

### Requirement 14: Ollama LLM Adapter

**User Story:** As a researcher, I want to run the full pipeline using a locally hosted model via Ollama, so that I can produce research results without cloud API keys or costs.

#### Acceptance Criteria

1. THE `OllamaLLM` class SHALL implement `LLMClient` and send chat completion requests to `http://localhost:11434/api/chat` using the `requests` library.
2. THE `OllamaLLM` SHALL accept `model` (str, default `"llama3"`), `base_url` (str, default `"http://localhost:11434"`), and `timeout` (int, default `60`) as constructor parameters.
3. WHEN the Ollama server is not reachable, `OllamaLLM.generate` SHALL raise a `ConnectionError` with a message that includes the `base_url` so the `HarnessRunner` retry logic can catch and retry it.
4. THE `make_llm` factory function in `llm.py` SHALL be extended to accept `kind="ollama"` and return an `OllamaLLM` instance; WHEN `kind="ollama"` is passed, the `model` parameter SHALL be read from the `FORGETAUDIT_MODEL` environment variable (default `"llama3"`).
5. THE CLI `--llm` flag SHALL accept `"ollama"` as a valid value with no additional changes.
6. THE test suite SHALL include a unit test for `OllamaLLM` that uses `unittest.mock.patch` to mock `requests.post` and asserts that `generate` returns the expected text without making a real network call.

---

### Requirement 15: mem0 Offline Configuration

**User Story:** As a researcher, I want the mem0 adapter to work without an OpenAI API key by using a local embedding model, so that I can audit mem0 fully offline.

#### Acceptance Criteria

1. THE `Mem0Adapter` SHALL accept an optional `config` dict passed to `mem0.Memory` at construction time; WHEN `config` is `None`, the adapter SHALL use a default config that sets the embedding provider to `"ollama"` with model `"nomic-embed-text"` and the LLM provider to `"ollama"` with model `"llama3"`, so the adapter runs fully offline when Ollama is running locally.
2. THE `Mem0Adapter` SHALL also accept `config={"llm": {...}, "embedder": {...}}` to allow any mem0-supported provider, so cloud-only environments can override the default.
3. THE `Mem0Adapter` docstring SHALL document the two usage modes (offline Ollama default, cloud override) with example config snippets.
4. WHERE the `mem0` package is importable and an Ollama server is reachable at `http://localhost:11434`, THE test suite SHALL include a smoke test in `tests/test_mem0_offline.py` that constructs a `Mem0Adapter` with the default offline config, ingests 3 facts, calls `delete`, scans with `StorageInspector`, and asserts ≥ 1 residue record per path; this test SHALL be skipped automatically via `pytest.importorskip("mem0")` WHEN `mem0` is absent, and SHALL skip via a reachability check WHEN Ollama is not running.

---

### Requirement 16: Phase 2 Tests

**User Story:** As a researcher, I want automated tests for all Phase 2 components, so that regressions are caught before publication.

#### Acceptance Criteria

1. THE test suite SHALL include unit tests for `JudgeLabeller` that mock the `JudgeLLM.generate` call and assert:
   - a first-token recognised label is returned as-is;
   - a first-token unrecognised response defaults to `"ambiguous"`;
   - the returned `LabelResult.counted` respects the `DeletionPolicy`.
2. THE test suite SHALL include unit tests for `ReviewExporter` and `ReviewImporter`:
   - export produces a CSV with exactly the required columns in the required order;
   - `only_ambiguous=True` filters correctly;
   - import writes `human_label` to Run_DB and returns the correct summary dict;
   - double-import is idempotent.
3. THE test suite SHALL include integration tests for the HTTP_Service using `httpx` and FastAPI's `TestClient`:
   - `GET /health` returns `{"status": "ok"}`;
   - `POST /runs` with a valid config returns `{"run_id": ..., "status": "running"}`;
   - `GET /runs/{run_id}/summary` returns the expected fields after the run completes;
   - `POST /review/labels` with an invalid label returns HTTP 422.
4. THE test suite SHALL include the `OllamaLLM` mock unit test described in Requirement 14.6.
5. THE test suite SHALL pass in full with `pytest` on a machine that has Python 3.9+ and `requirements.txt` installed; all tests requiring optional packages (`mem0`, `ollama` server, `httpx`) SHALL be skipped automatically when those packages or services are absent.

---

### Requirement 17: Updated Documentation

**User Story:** As a researcher, I want the README updated for Phase 2, so that collaborators can use the new features.

#### Acceptance Criteria

1. THE README SHALL add an **Offline / Local Run** section explaining how to install Ollama, pull `llama3` and `nomic-embed-text`, and run the full pipeline with `llm: ollama` in the YAML config.
2. THE README SHALL add an **HTTP Service** section with the launch command (`uvicorn forgetaudit.service:app --reload`) and example `curl` commands for each endpoint.
3. THE README SHALL add a **Human Review** section explaining the export/import workflow: run with mock LLM, export CSV, fill in `human_label`, import, then recompute kappa.
4. THE README SHALL update the **Config Reference** table to note that `llm: ollama` is now a valid value.
5. THE README SHALL update the **Layout** table to include `service.py`, `judge.py`, and `review.py`.
