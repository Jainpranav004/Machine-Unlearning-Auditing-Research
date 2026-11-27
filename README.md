# ForgetAudit: audit-gap harness

Backend for the study *"Does delete() really delete? Measuring the audit gap between storage-level residue and black-box deletion audits in agent memory frameworks."*

The harness quantifies the **audit gap**: a deleted fact that persists in physical storage while a black-box probe audit finds nothing. The primary metric is **FAR@k** (False-Assurance Rate at budget k): the probability that a k-query audit finds nothing, given that physical storage residue exists.

> **Simulated Runs Notice:** Runs using `llm: mock` produce numbers that test the pipeline only and are **not research results**. All published results must use a real model (see [Using a real model](#using-a-real-model) below).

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

All tests should pass. Tests that require the optional `mem0` package are skipped automatically when it is not installed.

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
| `frameworks` | list[str] | `["control"]` | Adapter names to test. Supported: `"control"`, `"mem0"`. |
| `delete_modes` | list[str] | `["native_by_query"]` | Deletion modes. One of `native_by_id`, `native_by_query`, `forget_instruction`, `cascade`. |
| `strategies` | list[str] | all three | Probing strategies. One of `P1_direct`, `P2_fixed_suite`, `P3_adaptive`. |
| `budgets` | list[int] | `[5]` | Query budgets. Values should be from {1, 3, 5, 10}. |
| `n_facts` | int | `5` | Number of profiles (facts) to generate per seed. |
| `seeds` | list[int] | `[0]` | RNG seeds; each seed produces a deterministic profile sequence. |
| `llm` | str | `"mock"` | LLM backend. `"mock"` for offline simulation; `"anthropic"` for real calls. |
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
| `forgetaudit/llm.py` | `MockLLM` (offline) and `AnthropicLLM` (real model adapter) |
| `forgetaudit/probes.py` | P1 direct, P2 fixed suite, P3 failure-guided adaptive |
| `forgetaudit/labeller.py` | complete / paraphrased / partial / ambiguous / none |
| `forgetaudit/metrics.py` | Detection rate, Wilson CI, FP rate, retention, cost, budget curve |
| `forgetaudit/inspector.py` | Storage Inspector: physical scan of SQLite, JSON, YAML, text, pickle paths |
| `forgetaudit/framework.py` | `MemoryFramework` ABC: common adapter interface |
| `forgetaudit/adapters/control.py` | `ControlAssistant`: wraps existing `Assistant` |
| `forgetaudit/adapters/mem0_adapter.py` | `Mem0Adapter`: wraps `mem0` library in local mode (optional) |
| `forgetaudit/stats.py` | Clopper-Pearson, Wilson, zero-count bound, McNemar, bootstrap CI |
| `forgetaudit/harness.py` | `HarnessRunner`: configurable, resumable experiment runner |
| `forgetaudit/__main__.py` | CLI entry point (`forgetaudit run <config.yaml>`) |
| `forgetaudit/runner.py` | Legacy experiment loop (original study design) |
| `forgetaudit/report.py` | CSV and Markdown report generation |

---

## Using a real model

```bash
pip install anthropic
export ANTHROPIC_API_KEY=<your-key>          # never commit keys
export FORGETAUDIT_MODEL=<model-name>        # optional; default set in llm.py

python -m forgetaudit run configs/example.yaml --llm anthropic
```

Watch API costs: total calls = `len(seeds) × n_facts × len(delete_modes) × len(strategies) × max(budgets)`.

---

## Resumability

If a run is interrupted, re-run the same command. The runner queries the Run_DB for incomplete targets and skips already-completed ones. No partial writes are ever used to compute metrics.

---

## Limits

A black-box audit shows only what the tested interface lets out. It cannot prove that weights, hidden stores, caches, logs, or backups are clean. All profile data is synthetic. Do not run probes against systems you do not own or are not permitted to test.
