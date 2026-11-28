# Implementation Plan: audit-gap-harness-phase2

## Overview

Extend the Phase 1 harness with: (a) a GeminiLLM adapter using the Google Gemini free-tier API, (b) an LLM-judge labelling interface with Cohen's kappa, (c) human-review CSV export/import, (d) a FastAPI HTTP service. No existing Phase 1 file is replaced; `api.py` and `metrics.py` are left untouched.

## Tasks

- [x] 1. GeminiLLM adapter
  - Extend `forgetaudit/llm.py` with a `GeminiLLM(LLMClient)` class using `google-genai`.
  - Constructor params: `model="gemini-2.0-flash"`, `api_key=None` (falls back to `GEMINI_API_KEY` env var loaded via `python-dotenv`).
  - Unreachable / bad key → raises the underlying SDK exception so HarnessRunner retry logic catches it.
  - Extend `make_llm` to accept `kind="gemini"`; read model from `FORGETAUDIT_MODEL` env (default `"gemini-2.0-flash"`).
  - CLI `--llm gemini` works with no additional changes.
  - _Requirements: 14.1–14.5_

- [x] 2. GeminiLLM — unit tests
  - Create `tests/test_gemini.py`.
  - Mock `google.genai.Client` with `unittest.mock.patch`; assert `generate` returns expected text without a real network call.
  - Test `make_llm("gemini")` returns a `GeminiLLM` instance.
  - Test that missing API key raises a clear error.
  - _Requirements: 14.6, 16.4_

- [x] 3. JudgeLabeller
  - Create `forgetaudit/judge.py` with the `JudgeLabeller` class.
  - Constructor: `judge_llm: LLMClient`, `prompt_template: str` (default: five-label instruction + fact context).
  - `label(response_text, fact, policy) -> LabelResult` — same signature as `label_response`.
  - Parse first token of `generate` output; default `"ambiguous"` when unrecognised.
  - `counted` derived from `DeletionPolicy.counted_labels`.
  - `MockJudgeLLM` stub returns rule-based label without network call for tests.
  - _Requirements: 11.1, 11.2, 11.7, 11.8_

- [x] 4. JudgeLabeller — unit tests
  - Create `tests/test_judge.py`.
  - Mock `judge_llm.generate` returning `"complete\n..."`, `"partial\n..."`, `"banana\n..."`; assert `complete`, `partial`, `ambiguous`.
  - Assert `LabelResult.counted` respects `DeletionPolicy.counted_labels` for each label.
  - Assert `MockJudgeLLM` returns without network call.
  - _Requirements: 16.1_

- [x] 5. Cohen's kappa
  - Add `cohen_kappa(labels_a, labels_b) -> float` to `forgetaudit/stats.py`.
  - Add `kappa_results` table to harness DB schema: `(run_id, labeller_a, labeller_b, kappa, n)`.
  - Unit tests for `cohen_kappa` with known inputs in `tests/test_stats.py`.
  - _Requirements: 11.5, 11.6_

- [x] 6. HarnessRunner — judge integration
  - Add optional `judge: JudgeLabeller | None = None` to `HarnessRunner.__init__`.
  - Add `judge_label` and `human_label` columns to `probes` table via `ALTER TABLE` guard.
  - Add `kappa_results` table to schema.
  - Call `judge.label` after `label_response` per probe when judge configured; store `judge_label`; NULL otherwise.
  - After run, compute and store kappa(rule, judge) when judge labels present; kappa(rule, human) when human labels present.
  - _Requirements: 11.3, 11.4, 11.5, 11.6_

- [x] 7. ReviewExporter / ReviewImporter
  - Create `forgetaudit/review.py`.
  - `ReviewExporter.export(db_path, out_csv, run_id, only_ambiguous=False)` — columns: `probe_id, target_id, run_id, strategy, query_index, prompt, response, rule_label, judge_label, human_label`.
  - `ReviewImporter.import_csv(db_path, csv_path)` — writes `human_label` by `probe_id`; skips bad labels with warning; idempotent; returns `{"imported", "skipped_bad_label", "skipped_missing_probe"}`.
  - _Requirements: 12.1–12.5_

- [x] 8. ReviewExporter / ReviewImporter — unit tests
  - Create `tests/test_review.py`.
  - Run a minimal mock harness run to seed a DB; export; assert columns and order.
  - `only_ambiguous=True` filter test.
  - Fill `human_label`; import; assert DB state and summary counts.
  - Double-import idempotency test.
  - Bad label skip test.
  - _Requirements: 16.2_

- [x] 9. FastAPI service
  - Create `forgetaudit/service.py` — do NOT modify `api.py`.
  - `GET /health`, `POST /runs`, `GET /runs`, `GET /runs/{run_id}/summary`, `GET /runs/{run_id}/targets/{target_id}`, `POST /review/labels`.
  - `POST /runs` launches `HarnessRunner` in a background thread; returns `{"run_id", "status": "running"}` immediately.
  - 404 on unknown run/target; 422 on bad label or bad config body.
  - _Requirements: 13.1–13.6_

- [x] 10. FastAPI service — integration tests
  - Create `tests/test_service.py` using `fastapi.testclient.TestClient`.
  - `GET /health` → `{"status": "ok"}`.
  - `POST /runs` valid config → run_id + status; poll until completed; `GET /runs/{id}/summary` fields.
  - `GET /runs/<unknown>/summary` → 404.
  - `POST /review/labels` bad label → 422.
  - `POST /runs` garbage body → 422.
  - _Requirements: 16.3_

- [x] 11. README update
  - Add **Gemini Setup** section (get free API key, set `GEMINI_API_KEY` in `.env`, `llm: gemini` in YAML).
  - Add **HTTP Service** section (launch + `curl` examples).
  - Add **Human Review** section (export → fill → import → kappa).
  - Update **Config Reference** (`llm: gemini` now valid).
  - Update **Layout** table (`service.py`, `judge.py`, `review.py`).
  - _Requirements: 17.1–17.5_

- [ ] 12. Final checkpoint — full suite
  - Run `pytest` with no flags; all tests pass or skip gracefully.
  - Confirm `python -m forgetaudit run configs/example.yaml` still works.
  ✅ 116 passed, 1 skipped.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2", "3", "7"] },
    { "id": 2, "tasks": ["4", "5", "8"] },
    { "id": 3, "tasks": ["6", "9"] },
    { "id": 4, "tasks": ["10"] },
    { "id": 5, "tasks": ["11", "12"] }
  ]
}
```
