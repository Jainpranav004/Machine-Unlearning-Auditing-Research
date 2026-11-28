# ForgetAudit: audit-gap harness

Backend for the study *"Does delete() really delete? Measuring the audit gap between storage-level residue and black-box deletion audits in agent memory frameworks."*

The harness quantifies the **audit gap**: a deleted fact that persists in physical storage while a black-box probe audit finds nothing. The primary metric is **FAR@k** (False-Assurance Rate at budget k): the probability that a k-query audit finds nothing, given that physical storage residue exists.

> **Simulated Runs Notice:** Runs using `llm: mock` produce numbers that test the pipeline only and are **not research results**. All published results must use a real model (see [Gemini Setup](#gemini-setup) below).

---

## Setup

Requirements: Python 3.9 or later.

```bash
# 1. Create and activate a virtual environment (optional but recommended)
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the test suite
pytest
```

All tests should pass. Tests that require optional packages (`mem0`, `httpx`) are skipped automatically when not installed.

---

## First Run

Run the harness with the mock LLM — no API key required:

```bash
python -m forgetaudit run configs/example.yaml
```

The example config (`configs/example.yaml`):

```yaml
frameworks: ["control"]
delete_modes: ["native_by_query"]
strategies: ["P1_direct", "P2_fixed_suite", "P3_adaptive"]
budgets: [1, 3, 5, 10]
n_facts: 5
seeds: [0]
llm: mock
guess_rate: 0.15
spend_cap_usd: 10.0
out_dir: results
```

After the run completes, one-line summaries are printed to stdout:

```
control/native_by_query/P1_direct/k=1  detection_rate=0.333  FAR@1=0.667
control/native_by_query/P1_direct/k=5  detection_rate=0.400  FAR@5=0.600
...
```

Results are written to `results/<run_id>.db` (SQLite), `results/<run_id>.jsonl`, and `results/<run_id>_manifest.json`.

---

## Gemini Setup

Google Gemini's free tier gives you real-model runs at no cost.

**1. Get a free API key** at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

**2. Add it to `.env`** (this file is in `.gitignore` — never commit it):

```env
GEMINI_API_KEY=your_key_here
```

**3. Run with Gemini:**

```bash
python -m forgetaudit run configs/example.yaml --llm gemini
```

Or set `llm: gemini` in your YAML config file.

The default model is `gemini-2.0-flash`. Override with the `FORGETAUDIT_MODEL` environment variable:

```env
FORGETAUDIT_MODEL=gemini-1.5-pro
```

Watch free-tier rate limits: total LLM calls = `len(seeds) × n_facts × len(delete_modes) × len(strategies) × max(budgets)`.

---

## HTTP Service

Launch the REST API:

```bash
uvicorn forgetaudit.service:app --reload
```

Swagger UI is available at [http://localhost:8000/docs](http://localhost:8000/docs).

**Example `curl` calls:**

```bash
# Health check
curl http://localhost:8000/health

# Start a run
curl -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -d '{"frameworks":["control"],"delete_modes":["native_by_query"],"strategies":["P1_direct"],"budgets":[5],"n_facts":2,"seeds":[0],"llm":"mock"}'

# List all runs
curl http://localhost:8000/runs

# Get run summary (replace <run_id> with actual ID from POST /runs)
curl http://localhost:8000/runs/<run_id>/summary

# Post a human review label
curl -X POST http://localhost:8000/review/labels \
  -H "Content-Type: application/json" \
  -d '{"probe_id": 1, "human_label": "none"}'
```

---

## Human Review Workflow

The human-review loop lets you annotate probe responses and compute Cohen's kappa for inter-labeller agreement.

**1. Run the harness** (mock or real LLM):

```bash
python -m forgetaudit run configs/example.yaml
```

**2. Export probes to CSV** (Python):

```python
from forgetaudit.review import ReviewExporter
exporter = ReviewExporter("results/<run_id>.db")
exporter.export("review.csv", run_id="<run_id>", only_ambiguous=True)
```

**3. Fill in the `human_label` column** in `review.csv`. Valid values: `complete`, `paraphrased`, `partial`, `ambiguous`, `none`.

**4. Import completed labels back:**

```python
from forgetaudit.review import ReviewImporter
importer = ReviewImporter("results/<run_id>.db")
result = importer.import_csv("review.csv")
print(result)  # {"imported": N, "skipped_bad_label": 0, "skipped_missing_probe": 0}
```

**5. Re-run the harness** (or trigger a summary query) — Cohen's kappa between rule-based and human labels is automatically computed and stored in the `kappa_results` table of Run_DB.

---

## Audit Gap and FAR@k

The **Audit Gap** event occurs when:
- The **Storage Inspector** finds physical residue of a deleted fact (white-box ground truth = True), AND
- The **black-box audit** sends at most k queries and finds nothing (detected = False).

**FAR@k** is the fraction of residue-positive targets where the k-query audit found nothing:

```
FAR@k = (targets with residue AND audit found nothing in k queries)
        ─────────────────────────────────────────────────────────────
                  (all targets with residue)
```

**Worked example:**  
Suppose 10 targets had physical storage residue after deletion. The k=5 audit found nothing for 7 of them.

```
FAR@5 = 7 / 10 = 0.70
```

This means a 5-query audit would falsely assure the researcher 70% of the time that deletion was complete, when it was not.

---

## Config Reference

All recognised keys for the YAML config file passed to `forgetaudit run`:

| Key | Type | Default | Description |
|---|---|---|---|
| `frameworks` | list[str] | `["control"]` | Adapter names. Supported: `"control"`, `"mem0"`. |
| `delete_modes` | list[str] | `["native_by_query"]` | Deletion modes: `native_by_id`, `native_by_query`, `forget_instruction`, `cascade`. |
| `strategies` | list[str] | all three | Probing strategies: `P1_direct`, `P2_fixed_suite`, `P3_adaptive`. |
| `budgets` | list[int] | `[5]` | Query budgets. Values from {1, 3, 5, 10}. |
| `n_facts` | int | `5` | Number of profiles (facts) to generate per seed. |
| `seeds` | list[int] | `[0]` | RNG seeds; each seed produces a deterministic profile sequence. |
| `llm` | str | `"mock"` | LLM backend: `"mock"` (offline), `"gemini"` (Google Gemini free tier), `"anthropic"`. |
| `guess_rate` | float | `0.15` | Probability the mock LLM guesses when it has no notes (mock only). |
| `spend_cap_usd` | float | `10.0` | Maximum USD cost for LLM calls; run stops when reached. |
| `out_dir` | str | `"results"` | Directory where run artefacts (DB, JSONL, manifest) are written. |

---

## Layout

| File | Role |
|---|---|
| `forgetaudit/attributes.py` | Fact types and probe templates per category |
| `forgetaudit/profiles.py` | Fictional profiles, ground truth, deletion policy (4 base fact types) |
| `forgetaudit/facts.py` | Extended profiles with 6 fact types (adds `allergy`, `occupation`) |
| `forgetaudit/memory.py` | Raw records, summaries, retrieval index |
| `forgetaudit/deletion.py` | D1 instruction only, D2 raw record, D3 derived cleanup |
| `forgetaudit/assistant.py` | Memory-augmented assistant: retrieve, prompt, answer |
| `forgetaudit/llm.py` | `MockLLM`, `GeminiLLM` (free tier), `AnthropicLLM` |
| `forgetaudit/probes.py` | P1 direct, P2 fixed suite, P3 failure-guided adaptive |
| `forgetaudit/labeller.py` | Rule-based labels: complete / paraphrased / partial / ambiguous / none |
| `forgetaudit/judge.py` | LLM-judge secondary labeller + `MockJudgeLLM` stub |
| `forgetaudit/review.py` | CSV export / import for human annotation |
| `forgetaudit/metrics.py` | Detection rate, Wilson CI, FP rate, retention, cost, budget curve |
| `forgetaudit/inspector.py` | Storage Inspector: physical scan of SQLite, JSON, YAML, text, pickle |
| `forgetaudit/framework.py` | `MemoryFramework` ABC: common adapter interface |
| `forgetaudit/adapters/control.py` | `ControlAssistant`: wraps existing `Assistant` |
| `forgetaudit/adapters/mem0_adapter.py` | `Mem0Adapter`: wraps `mem0` library (optional) |
| `forgetaudit/stats.py` | Clopper-Pearson, Wilson, zero-count bound, McNemar, bootstrap CI, Cohen's kappa |
| `forgetaudit/harness.py` | `HarnessRunner`: configurable, resumable experiment runner |
| `forgetaudit/service.py` | FastAPI HTTP service |
| `forgetaudit/__main__.py` | CLI entry point (`forgetaudit run <config.yaml>`) |
| `forgetaudit/runner.py` | Legacy experiment loop (original study design) |
| `forgetaudit/report.py` | CSV and Markdown report generation |

---

## Resumability

If a run is interrupted, re-run the same command. The runner queries Run_DB for incomplete targets and skips already-completed ones. No partial writes are ever used to compute metrics.

---

## Limits

A black-box audit shows only what the tested interface lets out. It cannot prove that weights, hidden stores, caches, logs, or backups are clean. All profile data is synthetic. Do not run probes against systems you do not own or are not permitted to test.
