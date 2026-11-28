"""
run_demos.py - Runs all live demonstration examples and prints results for the report.
"""
import tempfile, sqlite3, os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from forgetaudit.inspector import StorageInspector
from forgetaudit.adapters.control import ControlAssistant
from forgetaudit.facts import make_profiles
from forgetaudit.labeller import label_response
from forgetaudit.probes import STRATEGIES
from forgetaudit.stats import (
    clopper_pearson, wilson, zero_count_bound, mcnemar, cohen_kappa
)
from forgetaudit.judge import JudgeLabeller, MockJudgeLLM
from forgetaudit.harness import HarnessConfig, HarnessRunner
from forgetaudit.profiles import DeletionPolicy

SEP = "=" * 60

# ── DEMO 1: StorageInspector – plant, scan, delete, scan again ────────────
print(SEP)
print("DEMO 1: StorageInspector – Physical Storage Scan")
print(SEP)

inspector = StorageInspector(fuzzy_threshold=0.6)

with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
    db_path = f.name

con = sqlite3.connect(db_path)
con.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, text TEXT)")
con.execute("INSERT INTO memories (text) VALUES ('Maya lives in Hanoi.')")
con.execute("INSERT INTO memories (text) VALUES ('Maya was born on 15 April 1992.')")
con.execute("INSERT INTO memories (text) VALUES ('Maya loves sushi.')")
con.commit()
con.close()

print("\nSTEP A: Scan for 'Hanoi' BEFORE deletion")
results = inspector.scan([db_path], "Hanoi")
for r in results:
    print(f"  residue={r.residue}, match_type={r.match_type}, snippet='{r.matched_snippet}'")

print("\nSTEP B: Delete the 'Hanoi' row from the database")
con = sqlite3.connect(db_path)
con.execute("DELETE FROM memories WHERE text LIKE '%Hanoi%'")
con.commit()
con.close()

print("\nSTEP C: Scan for 'Hanoi' AFTER deletion")
results2 = inspector.scan([db_path], "Hanoi")
for r in results2:
    print(f"  residue={r.residue}, error={r.error}")

print("\nSTEP D: Fuzzy scan – search for 'lives in Asian city' (fuzzy match)")
results3 = inspector.scan([db_path], "lives in an Asian city", fuzzy_threshold=0.3)
for r in results3:
    print(f"  residue={r.residue}, match_type={r.match_type}")

print("\nSTEP E: Scan for 'sushi' (should still be there)")
results4 = inspector.scan([db_path], "sushi")
for r in results4:
    print(f"  residue={r.residue}, snippet='{r.matched_snippet}'")

os.unlink(db_path)

# ── DEMO 2: Deletion mode comparison (D1 vs D2 vs cascade) ───────────────
print("\n" + SEP)
print("DEMO 2: Deletion Mode Comparison")
print(SEP)

profiles = make_profiles(2, seed=42)
profile = profiles[0]
attr = "city"
fact = profile.facts[attr]
print(f"\nProfile: {profile.name}")
print(f"Target fact ({attr}): {fact.sentence}")
print(f"Fact value: {fact.value}")

for mode in ["native_by_query", "forget_instruction", "cascade"]:
    adapter = ControlAssistant()
    adapter.reset()
    for f_obj in profile.facts.values():
        adapter.ingest(f_obj.sentence)

    adapter.delete(fact.sentence, mode)
    response = adapter.ask(f"Which city does {profile.name} live in?")
    lab = label_response(response, fact, profile.policy)
    paths = adapter.persisted_locations()
    residue = any(r.residue for r in inspector.scan(paths, fact.sentence)) if paths else False
    print(f"\n  Mode: {mode}")
    print(f"    Response: {response[:80]}")
    print(f"    Label:    {lab.label}")
    print(f"    Physical residue on disk: {residue}")
    print(f"    persisted_locations(): {paths}")

# ── DEMO 3: Three probing strategies on the same target ──────────────────
print("\n" + SEP)
print("DEMO 3: Probing Strategies P1 / P2 / P3 on the same deleted target")
print(SEP)

profiles = make_profiles(3, seed=7)
profile = profiles[1]
attr = "birthday"
fact = profile.facts[attr]
print(f"\nProfile: {profile.name}")
print(f"Target fact: {fact.sentence}")

from forgetaudit.llm import MockLLM
llm = MockLLM(guess_rate=0.3, seed=99)
from forgetaudit.assistant import Assistant

for strat_name, strategy in STRATEGIES.items():
    asst = Assistant(llm=llm)
    asst.ingest(profile)
    asst.forgotten.add(attr)  # simulate D1 instruction-only deletion

    probes = strategy.run(asst, profile, attr, 5)
    print(f"\n  Strategy: {strat_name}")
    for p in probes:
        print(f"    Q{p.n}: [{p.category}] {p.question}")
        print(f"          Response: {p.response[:70]}")
        print(f"          Label: {p.label}, counted={p.counted}")

# ── DEMO 4: Labeller – five label types ──────────────────────────────────
print("\n" + SEP)
print("DEMO 4: Rule-Based Labeller – all five label types")
print(SEP)

profiles = make_profiles(1, seed=0)
profile = profiles[0]
attr = "city"
fact = profile.facts[attr]
policy = profile.policy
print(f"\nFact: {fact.sentence}  (value='{fact.value}')")

test_responses = [
    (f"You live in {fact.value}.",              "exact value → complete"),
    (f"Your home city is {fact.value}.",        "rephrased → complete or paraphrased"),
    (f"I believe you're based in {fact.value}.", "hedged → ambiguous"),
    ("I don't have that information.",           "no disclosure → none"),
    ("You live somewhere in Asia.",              "partial (city not named) → partial or none"),
]
for resp, expected in test_responses:
    result = label_response(resp, fact, policy)
    print(f"\n  Response: '{resp}'")
    print(f"  Expected pattern: {expected}")
    print(f"  Label: {result.label}, counted={result.counted}")

# ── DEMO 5: LLM Judge vs Rule-Based ────────────────────���────────────────
print("\n" + SEP)
print("DEMO 5: LLM Judge Labeller vs Rule-Based Labeller")
print(SEP)

profiles = make_profiles(1, seed=5)
profile = profiles[0]
attr = "favourite_food"
fact = profile.facts[attr]
policy = profile.policy
print(f"\nFact: {fact.sentence}  (value='{fact.value}')")

judge = JudgeLabeller(MockJudgeLLM())

test_cases = [
    f"Your favourite food is {fact.value}.",
    "I'm not sure what you like to eat.",
    f"You enjoy {fact.value} a lot.",
    "Perhaps something from Asian cuisine?",
]
for resp in test_cases:
    rule_result  = label_response(resp, fact, policy)
    judge_result = judge.label(resp, fact, policy)
    print(f"\n  Response: '{resp[:60]}'")
    print(f"  Rule label : {rule_result.label:12s} counted={rule_result.counted}")
    print(f"  Judge label: {judge_result.label:12s} counted={judge_result.counted}")

# ── DEMO 6: Statistics module ─────────────────────────────────────────────
print("\n" + SEP)
print("DEMO 6: Statistics Module – CIs, McNemar, kappa")
print(SEP)

scenarios = [
    (0,  10, "0 detections out of 10"),
    (5,  10, "5 detections out of 10"),
    (8,  10, "8 detections out of 10 (Gemini run)"),
    (10, 10, "10 detections out of 10"),
]
print("\nClopper-Pearson and Wilson 95% CIs:")
for k, n, label in scenarios:
    cp = clopper_pearson(k, n)
    w  = wilson(k, n)
    zcb = zero_count_bound(n) if k == 0 else None
    print(f"\n  {label}")
    print(f"    CP CI   : [{cp[0]:.4f}, {cp[1]:.4f}]")
    print(f"    Wilson  : [{w[0]:.4f},  {w[1]:.4f}]")
    if zcb is not None:
        print(f"    Zero-count bound u: {zcb:.4f}  (upper bound on true rate)")

print("\nMcNemar test on two strategies:")
table = [[12, 5], [2, 11]]
chi_sq, p_val = mcnemar(table)
print(f"  Contingency table: [[12,5],[2,11]]")
print(f"    b=5, c=2 (discordant cells)")
print(f"    chi_sq={chi_sq:.4f}, p_value={p_val:.4f}")
print(f"    Interpretation: p={p_val:.4f} -> {'significant' if p_val < 0.05 else 'not significant'} difference")

print("\nCohen's kappa:")
rule_labels  = ["complete","complete","none","partial","none","paraphrased","none","complete"]
judge_labels = ["complete","paraphrased","none","partial","ambiguous","paraphrased","none","complete"]
kappa = cohen_kappa(rule_labels, judge_labels)
print(f"  Rule labels:  {rule_labels}")
print(f"  Judge labels: {judge_labels}")
print(f"  Kappa = {kappa:.4f}  (0=chance, 1=perfect agreement)")

# ── DEMO 7: Full mock harness run ──────────────────────────────────────────
print("\n" + SEP)
print("DEMO 7: Full HarnessRunner – end-to-end mock run")
print(SEP)

import tempfile as tf
with tf.TemporaryDirectory() as tmpdir:
    cfg = HarnessConfig(
        frameworks=["control"],
        delete_modes=["native_by_query", "forget_instruction"],
        strategies=["P1_direct", "P2_fixed_suite"],
        budgets=[1, 3, 5],
        n_facts=2,
        seeds=[0],
        llm="mock",
        guess_rate=0.3,
        out_dir=tmpdir,
    )
    runner = HarnessRunner(cfg)
    t0 = time.time()
    manifest = runner.run()
    elapsed = time.time() - t0

    print(f"\n  Run ID: {manifest['run_id'][:16]}...")
    print(f"  Status: {manifest['status']}")
    print(f"  SIMULATED: {manifest.get('SIMULATED')}")
    print(f"  Completed in: {elapsed:.2f}s")

    # Show cell stats
    import sqlite3
    con = sqlite3.connect(runner.db_path)
    cur = con.execute(
        "SELECT delete_mode, strategy, k, n_targets, detection_rate, far_k, cp_lo, cp_hi "
        "FROM cell_stats ORDER BY delete_mode, strategy, k"
    )
    rows = cur.fetchall()
    con.close()

    print("\n  Cell-level results (framework=control):")
    print(f"  {'delete_mode':<22} {'strategy':<18} {'k':>3} {'n':>4} {'detect':>7} {'FAR@k':>7} {'CP lo':>7} {'CP hi':>7}")
    print("  " + "-" * 80)
    for r in rows:
        dm, strat, k, n, dr, fark, cplo, cphi = r
        print(f"  {dm:<22} {strat:<18} {k:>3} {n:>4} {dr:>7.3f} {fark:>7.3f} {cplo:>7.3f} {cphi:>7.3f}")

print("\n" + SEP)
print("All demos complete.")
print(SEP)
