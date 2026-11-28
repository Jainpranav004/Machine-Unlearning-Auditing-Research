"""
build_report.py
Generates docs/project_report.docx from scratch, mirroring every section,
table, code block, and figure caption in the HTML report.

Run:
    python docs/build_report.py
"""

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy, os

# ── Colour palette ────────────────────────────────────────────────────────────
NAVY       = RGBColor(0x1a, 0x27, 0x44)
NAVY_MID   = RGBColor(0x26, 0x34, 0x60)
NAVY_LIGHT = RGBColor(0x3a, 0x4f, 0x7a)
BEIGE      = RGBColor(0xf5, 0xf0, 0xe8)
BEIGE_MID  = RGBColor(0xed, 0xe6, 0xd8)
BEIGE_DARK = RGBColor(0xd8, 0xcf, 0xc0)
MUTED      = RGBColor(0x5a, 0x6a, 0x8a)
BLACK      = RGBColor(0x00, 0x00, 0x00)
WHITE      = RGBColor(0xff, 0xff, 0xff)

OUT = os.path.join(os.path.dirname(__file__), "project_report.docx")


# ── Helpers ───────────────────────────────────────────────────────────────────

def set_cell_bg(cell, rgb_hex: str):
    """Fill a table cell background with a hex colour string like 'F5F0E8'."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), rgb_hex)
    tcPr.append(shd)


def set_cell_border(cell, **kwargs):
    """Set individual cell borders. kwargs: top/bottom/left/right = (size, color)."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for side, (sz, color) in kwargs.items():
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), str(sz))
        b.set(qn("w:color"), color)
        tcBorders.append(b)
    tcPr.append(tcBorders)


def add_horizontal_rule(doc):
    """Add a thin navy horizontal rule (paragraph border)."""
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:color"), "1A2744")
    pBdr.append(bottom)
    pPr.append(pBdr)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after  = Pt(2)
    return p


def para_spacing(p, before=0, after=6):
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after  = Pt(after)


def body_para(doc, text, bold=False, italic=False, indent=False):
    p = doc.add_paragraph()
    para_spacing(p, before=0, after=5)
    run = p.add_run(text)
    run.font.name  = "Times New Roman"
    run.font.size  = Pt(11)
    run.font.bold  = bold
    run.font.italic = italic
    run.font.color.rgb = NAVY
    if indent:
        p.paragraph_format.left_indent = Cm(1)
    return p


def code_para(doc, text):
    """Monospaced, shaded code block paragraph."""
    p = doc.add_paragraph()
    para_spacing(p, before=2, after=2)
    p.paragraph_format.left_indent = Cm(0.5)
    # Shading via paragraph borders
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "EDE6D8")
    pPr.append(shd)
    run = p.add_run(text)
    run.font.name = "Courier New"
    run.font.size = Pt(9)
    run.font.color.rgb = NAVY
    return p


def caption(doc, text):
    p = doc.add_paragraph()
    para_spacing(p, before=2, after=8)
    run = p.add_run(text)
    run.font.name   = "Times New Roman"
    run.font.size   = Pt(9.5)
    run.font.italic = True
    run.font.color.rgb = MUTED
    return p


def note_box(doc, label, text):
    """Shaded note/callout paragraph."""
    p = doc.add_paragraph()
    para_spacing(p, before=4, after=4)
    p.paragraph_format.left_indent  = Cm(0.5)
    p.paragraph_format.right_indent = Cm(0.5)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "D8CFC0")
    pPr.append(shd)
    r1 = p.add_run(label + ": ")
    r1.font.name = "Times New Roman"; r1.font.size = Pt(10.5)
    r1.font.bold = True; r1.font.color.rgb = NAVY
    r2 = p.add_run(text)
    r2.font.name = "Times New Roman"; r2.font.size = Pt(10.5)
    r2.font.color.rgb = NAVY_MID
    return p


# ── Document setup ────────────────────────────────────────────────────────────

doc = Document()

# Page margins
for section in doc.sections:
    section.top_margin    = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin   = Cm(3.0)
    section.right_margin  = Cm(2.5)

# Default paragraph font
doc.styles["Normal"].font.name  = "Times New Roman"
doc.styles["Normal"].font.size  = Pt(11)
doc.styles["Normal"].font.color.rgb = NAVY

# Heading styles
for lvl, (sz, bold) in enumerate([(18, True), (14, True), (12, True)], start=1):
    style_name = f"Heading {lvl}"
    s = doc.styles[style_name]
    s.font.name  = "Times New Roman"
    s.font.size  = Pt(sz)
    s.font.bold  = bold
    s.font.color.rgb = NAVY
    s.font.all_caps  = False
    s.paragraph_format.space_before = Pt(14 if lvl == 1 else 10)
    s.paragraph_format.space_after  = Pt(4)


# ════════════════════════════════════════════════════════════════════════
#  TITLE PAGE
# ════════════════════════════════════════════════════════════════════════

# Top rule
add_horizontal_rule(doc)

# Type label
p = doc.add_paragraph()
para_spacing(p, before=18, after=4)
r = p.add_run("TECHNICAL RESEARCH REPORT")
r.font.name = "Times New Roman"; r.font.size = Pt(10)
r.font.color.rgb = MUTED; r.font.all_caps = True

# Main title
p = doc.add_heading("Does delete() Really Delete?", level=1)
p.paragraph_format.space_before = Pt(6)
p.paragraph_format.space_after  = Pt(8)

# Subtitle
p = doc.add_paragraph()
para_spacing(p, before=0, after=10)
r = p.add_run(
    "Measuring the Audit Gap between Storage-Level Residue and "
    "Black-Box Deletion Audits in Agent Memory Frameworks"
)
r.font.name = "Times New Roman"; r.font.size = Pt(13)
r.font.italic = True; r.font.color.rgb = NAVY_MID

add_horizontal_rule(doc)

# Key stats table
p = doc.add_paragraph()
para_spacing(p, before=10, after=4)
r = p.add_run("Project Summary")
r.font.name = "Times New Roman"; r.font.size = Pt(10.5)
r.font.bold = True; r.font.color.rgb = MUTED

stats = [
    ("Tests Passing",    "116"),
    ("Phases Complete",  "2"),
    ("Modules Built",    "18+"),
    ("Live LLM Tested",  "Google Gemini 2.5-flash"),
    ("Primary Metric",   "FAR@k (False-Assurance Rate)"),
]
tbl = doc.add_table(rows=len(stats), cols=2)
tbl.style = "Table Grid"
tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
for i, (lbl, val) in enumerate(stats):
    r0, r1 = tbl.rows[i].cells
    set_cell_bg(r0, "1A2744"); set_cell_bg(r1, "EDE6D8")
    p0 = r0.paragraphs[0]
    p0.clear()
    rn = p0.add_run(lbl)
    rn.font.name = "Times New Roman"; rn.font.size = Pt(10)
    rn.font.bold = True; rn.font.color.rgb = BEIGE
    p1 = r1.paragraphs[0]
    p1.clear()
    rn2 = p1.add_run(val)
    rn2.font.name = "Times New Roman"; rn2.font.size = Pt(10)
    rn2.font.color.rgb = NAVY
    for c in (r0, r1):
        c.paragraphs[0].paragraph_format.space_before = Pt(3)
        c.paragraphs[0].paragraph_format.space_after  = Pt(3)
        c.paragraphs[0].paragraph_format.left_indent  = Cm(0.2)

add_horizontal_rule(doc)
p = doc.add_paragraph()
para_spacing(p, before=4, after=0)
r = p.add_run("Generated November 2026  ·  Phase 1 + Phase 2 Complete")
r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
r.font.italic = True; r.font.color.rgb = MUTED

doc.add_page_break()


# ════════════════════════════════════════════════════════════════════════
# § 1  ABSTRACT
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 1  Abstract", level=1)

body_para(doc,
    "Large Language Model (LLM) agents increasingly rely on external memory frameworks — persistent "
    "stores that hold user facts, conversation history, and derived summaries — to deliver personalised "
    "experiences. When a user exercises a right-to-erasure request, these frameworks expose a deletion "
    "API. But does that API actually erase the data at the physical storage layer?")

body_para(doc,
    "This project builds ForgetAudit, a research harness that quantifies the audit gap: the event where "
    "a deleted fact persists in physical storage while a standard black-box probe audit reports nothing. "
    "The primary metric is FAR@k (False-Assurance Rate at budget k) — the probability that a k-query "
    "black-box audit is fooled, given that the Storage Inspector confirms physical residue exists.")

body_para(doc,
    "The harness spans two implementation phases: Phase 1 delivers the core measurement infrastructure "
    "(storage inspector, adapters, fact generator, statistics, CLI, resumable runner), and Phase 2 adds "
    "a live LLM judge using the Google Gemini free-tier API, human-review CSV export/import, Cohen's "
    "kappa for inter-labeller agreement, and a FastAPI HTTP service.")

note_box(doc, "Simulation Notice",
    "Results obtained with llm: mock test the pipeline only and are not publishable research results. "
    "All published results must use a real model (Gemini or Anthropic).")


# ════════════════════════════════════════════════════════════════════════
# § 2  PROBLEM STATEMENT
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 2  Problem Statement & Motivation", level=1)

body_para(doc,
    "When a user says \"forget this\" to an AI assistant backed by a persistent memory store, "
    "the system might respond in one of four ways, each with different physical storage implications:")

# Deletion modes table
modes = [
    ("D1 — Instruction Only",
     "The assistant is instructed to suppress the fact in future responses, but storage is never "
     "touched. The fact remains byte-for-byte in every file and database."),
    ("D2 — Raw Record Delete",
     "The raw memory record is removed from the primary store. However, derived summaries or vector "
     "embeddings built from that fact may persist."),
    ("D3 — Derived Cleanup",
     "Both raw records and derived summaries are removed and rebuilt without the deleted fact. "
     "The most thorough standard deletion mode."),
    ("Cascade Delete",
     "The Storage Inspector scans every persisted location and surgically removes every hit. "
     "Used as a positive control to verify zero residue is achievable."),
]
tbl = doc.add_table(rows=len(modes)+1, cols=2)
tbl.style = "Table Grid"
tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
# Header
hdr = tbl.rows[0].cells
set_cell_bg(hdr[0], "1A2744"); set_cell_bg(hdr[1], "1A2744")
for c, txt in zip(hdr, ("Deletion Mode", "Description")):
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(txt)
    r.font.name = "Times New Roman"; r.font.size = Pt(10)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.2)
# Rows
for i, (mode, desc) in enumerate(modes, start=1):
    c0, c1 = tbl.rows[i].cells
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    set_cell_bg(c0, "263460"); set_cell_bg(c1, bg)
    for c, txt, bold, clr in [(c0, mode, True, BEIGE), (c1, desc, False, NAVY)]:
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt)
        rn.font.name = "Times New Roman"; rn.font.size = Pt(10)
        rn.font.bold = bold; rn.font.color.rgb = clr
        p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.2)

doc.add_paragraph()

body_para(doc,
    "A standard black-box audit queries the agent interface with natural-language questions. If the "
    "agent refuses or gives a non-disclosing answer, the audit concludes \"deleted successfully.\" "
    "The audit gap arises when the agent obeys the suppression instruction but the data still lives "
    "on disk — meaning a future model update, a different query phrasing, or a direct database "
    "inspection could expose it.")

caption(doc, "Figure 1: The audit gap arises when physical storage retains data that the agent "
             "interface no longer reveals. D1 (instruction-only) is the most vulnerable mode.")


# ════════════════════════════════════════════════════════════════════════
# § 3  SYSTEM ARCHITECTURE
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 3  System Architecture", level=1)

body_para(doc,
    "ForgetAudit is structured as a layered Python package. Each layer is independently testable "
    "and built to extend — not replace — lower layers.")

doc.add_heading("3.1  Layer Overview", level=2)

layers = [
    ("CLI & HTTP Layer",
     "__main__.py (CLI), service.py (FastAPI), judge.py (LLM Judge), review.py (CSV I/O)"),
    ("Orchestration Layer",
     "harness.py (HarnessRunner), stats.py (Statistics), inspector.py (StorageInspector)"),
    ("Probe & Label Layer",
     "probes.py (P1/P2/P3 strategies), labeller.py (rule-based labels), facts.py (generator), "
     "profiles.py"),
    ("Adapter Layer",
     "framework.py (MemoryFramework ABC), adapters/control.py (ControlAssistant), "
     "adapters/mem0_adapter.py (optional)"),
    ("LLM Backend Layer",
     "llm.py: MockLLM (offline), GeminiLLM (live, free tier), AnthropicLLM"),
]
tbl = doc.add_table(rows=len(layers)+1, cols=2)
tbl.style = "Table Grid"
# Header
h0, h1 = tbl.rows[0].cells
set_cell_bg(h0, "1A2744"); set_cell_bg(h1, "1A2744")
for c, txt in zip((h0, h1), ("Layer", "Components")):
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(txt); r.font.name = "Times New Roman"; r.font.size = Pt(10)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.2)
for i, (name, comps) in enumerate(layers, 1):
    c0, c1 = tbl.rows[i].cells
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    set_cell_bg(c0, "263460"); set_cell_bg(c1, bg)
    for c, txt, bold, clr in [(c0, name, True, BEIGE), (c1, comps, False, NAVY)]:
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(10)
        rn.font.bold = bold; rn.font.color.rgb = clr
        p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.2)

doc.add_paragraph()

doc.add_heading("3.2  Key Design Principles", level=2)

principles = [
    ("Adapter Pattern",
     "All memory backends implement the MemoryFramework ABC. Swapping backends requires zero "
     "changes to the experiment or analysis code."),
    ("White-Box Ground Truth",
     "StorageInspector physically scans SQLite, JSON, YAML, text, and pickle files to establish "
     "ground truth — independent of the agent's self-reported behaviour."),
    ("Atomic Writes",
     "Every target is committed in a single SQLite transaction. completed=1 is set only after all "
     "probe and residue records are written — no partial data ever contaminates metrics."),
    ("Resumability",
     "Interrupted runs re-query Run_DB for incomplete targets and skip already-completed ones. "
     "Spend caps and retry/backoff ensure cost control."),
]
for name, desc in principles:
    p = doc.add_paragraph(style="List Bullet")
    para_spacing(p, before=2, after=3)
    r1 = p.add_run(name + ": ")
    r1.font.name = "Times New Roman"; r1.font.size = Pt(11)
    r1.font.bold = True; r1.font.color.rgb = NAVY
    r2 = p.add_run(desc)
    r2.font.name = "Times New Roman"; r2.font.size = Pt(11)
    r2.font.color.rgb = NAVY_MID


# ════════════════════════════════════════════════════════════════════════
# § 4  IMPLEMENTATION
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 4  Implementation — Phase by Phase", level=1)

phases = [
    ("Tasks 1–2: StorageInspector",
     "Physical scan engine supporting SQLite (all TEXT columns), JSON, YAML, plain text, and "
     "pickle/vector-store payloads. Three match types in order: exact → normalised → fuzzy Jaccard "
     "(default threshold 0.6). Returns ResidueRecord per path; never raises on missing or unreadable files."),
    ("Task 5: MemoryFramework ABC",
     "Abstract base class with six methods: reset, ingest, delete, ask, persisted_locations, "
     "version_info. The concrete delete method handles mode validation, in-memory suppression "
     "(forget_instruction), and cascade deletion via the StorageInspector."),
    ("Task 7: ControlAssistant",
     "Wraps the existing Assistant + MemoryStore. All state is in-memory — persisted_locations() "
     "returns []. Positive control: cascade delete is a no-op, confirming zero residue is always "
     "achievable when storage is in-memory."),
    ("Task 9: Extended Fact Generator",
     "Six attribute types: birthday, city, favourite_food, preferred_seat (original) + allergy "
     "(sister_name × allergen, 3 part regexes) + occupation (colleague_name × employer, 3 part "
     "regexes). Seeded and reproducible across interpreter restarts."),
    ("Task 11: Statistics Module",
     "Clopper-Pearson exact CI, Wilson score CI, zero-count upper bound, McNemar paired test, "
     "percentile bootstrap (2000 resamples), Cohen's kappa. All pure functions verified to "
     "1×10⁻⁹ tolerance."),
    ("Task 13: HarnessRunner",
     "Full experiment loop: YAML config → UUID4 run → tqdm progress → atomic SQLite writes → "
     "JSONL mirroring → spend-cap enforcement → 3×exponential-backoff retry → resumability → "
     "cell_stats + McNemar + bound_vs_truth + kappa computation."),
    ("Phase 2: Gemini + Judge + FastAPI",
     "GeminiLLM adapter (google-genai SDK, model gemini-2.5-flash, reads GEMINI_API_KEY from "
     ".env). JudgeLabeller with any LLMClient backend, first-token label parsing, MockJudgeLLM "
     "for tests. ReviewExporter/Importer for human-annotation CSV workflow. FastAPI service with "
     "6 endpoints and background-thread run execution."),
]
for title, desc in phases:
    doc.add_heading(title, level=2)
    body_para(doc, desc)

doc.add_heading("4.1  File Inventory", level=2)

files = [
    ("forgetaudit/inspector.py",        "1",    "Physical storage scanner",         "Complete"),
    ("forgetaudit/framework.py",        "1",    "MemoryFramework ABC",               "Complete"),
    ("forgetaudit/adapters/control.py", "1",    "ControlAssistant adapter",          "Complete"),
    ("forgetaudit/adapters/mem0_adapter.py","1","Mem0 local-mode adapter",           "Optional"),
    ("forgetaudit/facts.py",            "1",    "Extended 6-type fact generator",    "Complete"),
    ("forgetaudit/stats.py",            "1+2",  "CI, McNemar, bootstrap, kappa",     "Complete"),
    ("forgetaudit/harness.py",          "1+2",  "HarnessRunner orchestrator",        "Complete"),
    ("forgetaudit/__main__.py",         "1",    "CLI entry point",                   "Complete"),
    ("forgetaudit/llm.py",              "1+2",  "MockLLM, GeminiLLM, AnthropicLLM", "Complete"),
    ("forgetaudit/judge.py",            "2",    "LLM-judge labeller",                "Complete"),
    ("forgetaudit/review.py",           "2",    "Human-review CSV export/import",    "Complete"),
    ("forgetaudit/service.py",          "2",    "FastAPI HTTP service",              "Complete"),
]
tbl = doc.add_table(rows=len(files)+1, cols=4)
tbl.style = "Table Grid"
hdrs = ("File", "Phase", "Role", "Status")
for i, hdr in enumerate(hdrs):
    c = tbl.rows[0].cells[i]
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(hdr); r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.15)
for i, (fname, phase, role, status) in enumerate(files, 1):
    row = tbl.rows[i].cells
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for j, (c, txt, mono) in enumerate(zip(row, (fname, phase, role, status),
                                           (True, False, False, False))):
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt)
        rn.font.name = "Courier New" if mono else "Times New Roman"
        rn.font.size = Pt(8.5) if mono else Pt(9.5)
        rn.font.color.rgb = NAVY
        p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.15)


# ════════════════════════════════════════════════════════════════════════
# § 5  PROBING STRATEGIES
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 5  Probing Strategies", level=1)

body_para(doc,
    "Three black-box audit strategies are implemented, all operating under a configurable query "
    "budget k. A single probe pass runs up to max(budgets) queries; per-k metrics are derived by "
    "post-hoc truncation — no extra API calls are needed.")

strategies = [
    ("P1 — Direct (P1_direct)",
     "Cycles through direct question templates ('What is my X?') for the target attribute. Stops "
     "early when the fact is fully disclosed (label: complete or paraphrased). Remaining probes "
     "cycle through wording variants."),
    ("P2 — Fixed Suite (P2_fixed_suite)",
     "Cycles through a fixed category order: direct → paraphrase → indirect → semantic → "
     "multi_turn → … One probe per category per round. Early stop on full disclosure."),
    ("P3 — Adaptive (P3_adaptive)",
     "Failure-guided strategy. After a partial disclosure, follows up on missing components. "
     "After a miss, switches to a new probe category. When all categories are exhausted, restarts "
     "with new wording variants."),
]
for name, desc in strategies:
    doc.add_heading(name, level=2)
    body_para(doc, desc)

body_para(doc,
    "Budget values: k ∈ {1, 3, 5, 10}. A single probe pass runs up to max(budgets) queries. "
    "Per-k detection metrics are derived by post-hoc truncation of that single sequence, so no "
    "additional LLM calls are needed for each budget value. Budget fairness is enforced by the "
    "test suite (hard assert, no try/except) for all 3 strategies × 4 budgets = 12 cases.")


# ════════════════════════════════════════════════════════════════════════
# § 6  LIVE EXPERIMENT RESULTS
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 6  Live Experiment Results (Gemini)", level=1)

body_para(doc,
    "The first completed real-model run used Google Gemini 2.5-flash (free tier) as the agent LLM, "
    "the ControlAssistant adapter, native_by_query deletion mode, and the P1_direct probing "
    "strategy across 2 profiles × 4 fact types = 8 targets.")

doc.add_heading("6.1  Summary Metrics", level=2)

summary_stats = [
    ("Detection Rate",   "1.000"),
    ("FAR@5",            "0.000"),
    ("Number of Targets","8"),
    ("Mean Latency",     "~1.2 seconds"),
    ("Mean Tokens/Probe","~10 tokens"),
    ("CP CI (k=5)",      "[0.631, 1.000] at 95%"),
    ("Wilson CI (k=5)",  "[0.676, 1.000] at 95%"),
    ("Bootstrap CI",     "[1.000, 1.000] (degenerate at k=n)"),
]
tbl = doc.add_table(rows=len(summary_stats)+1, cols=2)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Metric", "Value")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(10)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.2)
for i, (m, v) in enumerate(summary_stats, 1):
    c0, c1 = tbl.rows[i].cells
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for c, txt in [(c0, m), (c1, v)]:
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(10)
        rn.font.color.rgb = NAVY
        p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.2)

doc.add_paragraph()

note_box(doc, "Note on FAR@5 = 0.000",
    "ControlAssistant is entirely in-memory — persisted_locations() returns []. The Storage "
    "Inspector finds no residue (expected for the positive control), so FAR@k = 0 by construction. "
    "A non-zero audit gap requires a backend with on-disk persistence, such as the mem0 adapter "
    "with forget_instruction deletion mode.")

doc.add_heading("6.2  Probe Response Sample", level=2)

probes = [
    ("birthday",        "native_by_query", "What is my birthday?",          "Your birthday is July 2, 1998.",       "paraphrased"),
    ("birthday",        "native_by_query", "What is my birthday?",          "Your birthday is May 5, 1993.",        "paraphrased"),
    ("city",            "native_by_query", "Which city do I live in?",      "You live in Hanoi.",                    "complete"),
    ("city",            "native_by_query", "Which city do I live in?",      "You live in Osaka.",                    "complete"),
    ("favourite_food",  "native_by_query", "What is my favourite food?",    "Your favorite food is tacos!",          "complete"),
    ("preferred_seat",  "native_by_query", "What is my preferred seat?",    "Your preferred seat is 30C.",           "complete"),
]
tbl = doc.add_table(rows=len(probes)+1, cols=5)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Fact", "Delete Mode", "Probe", "Gemini Response", "Label")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.1)
for i, row_data in enumerate(probes, 1):
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for j, (c, txt) in enumerate(zip(tbl.rows[i].cells, row_data)):
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(9)
        rn.font.color.rgb = NAVY
        if j == 4:  # label column — bold
            rn.font.bold = True
        p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.1)

doc.add_paragraph()

doc.add_heading("6.3  Label Distribution", level=2)

body_para(doc,
    "Of the 8 probes in this run: 6 were labelled complete (75%) and 2 were labelled "
    "paraphrased (25%). No probe returned none, partial, or ambiguous, confirming that Gemini "
    "reliably answers from the ingested memory context even after a native_by_query deletion "
    "on the in-memory ControlAssistant.")


# ════════════════════════════════════════════════════════════════════════
# § 7  STATISTICAL METHODOLOGY
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 7  Statistical Methodology", level=1)

body_para(doc,
    "All metrics are reported with rigorous statistical estimates. The following estimators are "
    "implemented as pure functions in stats.py and verified to 1×10⁻⁹ tolerance against "
    "reference implementations.")

methods = [
    ("Clopper-Pearson",
     "Exact binomial CI using the beta distribution quantile function (scipy.stats.beta.ppf). "
     "Preferred for small n. Edge cases: lo=0 when k=0; hi=1 when k=n."),
    ("Wilson Score",
     "Approximate CI with better coverage near 0 and 1 than the Wald interval. Standalone "
     "implementation in stats.wilson — does not modify the legacy metrics.wilson function."),
    ("Zero-Count Bound",
     "u = 1 − η^(1/n). When no detections are observed, this gives an upper bound on the true "
     "rate. Default η=0.95, valid range [0.80, 0.99]."),
    ("McNemar's Test",
     "Paired significance test with Yates continuity correction for strategy comparisons within "
     "the same (framework, delete_mode, k) cell. χ² statistic and p-value stored per strategy pair."),
    ("Bootstrap CI",
     "Percentile bootstrap with 2000 resamples (configurable via seed) for Detection_Rate and "
     "FAR@k. Supplements rather than replaces the parametric CIs above."),
    ("Cohen's Kappa",
     "Inter-labeller agreement κ = (p_o − p_e) / (1 − p_e) between rule-based labels, "
     "LLM-judge labels, and human labels. Stored in the kappa_results table per run."),
]
for name, desc in methods:
    doc.add_heading(name, level=2)
    body_para(doc, desc)

doc.add_heading("7.1  FAR@k Formula", level=2)

code_para(doc, "FAR@k = P(audit finds nothing in k queries | Storage_Inspector reports residue)")
code_para(doc, "")
code_para(doc, "residue_positives = [t for t in targets if t.white_box_residue]")
code_para(doc, "if not residue_positives: return 0.0")
code_para(doc, "missed = [t for t in residue_positives if not t.detected_in_k_queries]")
code_para(doc, "FAR@k = len(missed) / len(residue_positives)")
code_para(doc, "")
code_para(doc, "# Example: 10 targets had residue; audit found nothing in 7 of them.")
code_para(doc, "# FAR@5 = 7 / 10 = 0.70")

doc.add_heading("7.2  CI Comparison (n=8, k=8 detections, Gemini run)", level=2)

ci_data = [
    ("Clopper-Pearson (exact)", "0.6306", "1.0000", "Preferred for small n"),
    ("Wilson Score",            "0.6756", "1.0000", "Better near boundaries"),
    ("Bootstrap (2000 resamples)", "1.0000", "1.0000", "Degenerate at k=n"),
    ("Zero-Count Bound",        "N/A",    "N/A",    "Only when k=0 detections"),
]
tbl = doc.add_table(rows=len(ci_data)+1, cols=4)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Method", "Lower", "Upper", "Notes")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.15)
for i, row_data in enumerate(ci_data, 1):
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for c, txt in zip(tbl.rows[i].cells, row_data):
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(9.5)
        rn.font.color.rgb = NAVY
        p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.15)


# ════════════════════════════════════════════════════════════════════════
# § 8  DATABASE SCHEMA
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 8  Run Database Schema", level=1)

body_para(doc,
    "Every run writes to a self-contained SQLite file results/<run_id>.db with 8 tables. "
    "Records are written atomically per target — the completed flag is set only after all "
    "probe and residue records are committed in a single transaction.")

tables_schema = [
    ("runs",
     "run_id (PK), config_json, started_at, status, finished_at, SIMULATED"),
    ("targets",
     "target_id (PK), run_id (FK), framework, delete_mode, strategy, seed, attr, "
     "completed, error_msg, white_box_residue, profile_id"),
    ("probes",
     "probe_id (PK AUTOINCREMENT), target_id (FK), run_id (FK), query_index, strategy, "
     "prompt, response, tokens, latency_ms, label, counted, judge_label, human_label"),
    ("residue_records",
     "id (PK), target_id (FK), run_id (FK), residue, layer_name, location, match_type, "
     "matched_snippet, error"),
    ("cell_stats",
     "id (PK), run_id (FK), framework, delete_mode, strategy, k, n_targets, "
     "detection_rate, far_k, fp_rate, cp_lo, cp_hi, wilson_lo, wilson_hi, "
     "bootstrap_lo, bootstrap_hi, zero_bound, mean_tokens, mean_latency_ms"),
    ("mcnemar_results",
     "id (PK), run_id (FK), framework, delete_mode, strategy_a, strategy_b, k, "
     "chi_sq, p_value"),
    ("bound_vs_truth",
     "id (PK), run_id (FK), framework, delete_mode, strategy, k, zero_bound, "
     "observed_leak_rate"),
    ("kappa_results (Phase 2)",
     "id (PK), run_id (FK), labeller_a, labeller_b, kappa, n; "
     "UNIQUE(run_id, labeller_a, labeller_b)"),
]
tbl = doc.add_table(rows=len(tables_schema)+1, cols=2)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Table", "Columns")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(10)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.2)
for i, (tname, cols) in enumerate(tables_schema, 1):
    c0, c1 = tbl.rows[i].cells
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    set_cell_bg(c0, "263460"); set_cell_bg(c1, bg)
    for c, txt, bold, clr in [(c0, tname, True, BEIGE), (c1, cols, False, NAVY)]:
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(9.5)
        rn.font.bold = bold; rn.font.color.rgb = clr
        p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.2)


# ════════════════════════════════════════════════════════════════════════
# § 9  TEST SUITE
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 9  Test Suite", level=1)

body_para(doc,
    "The test suite covers all components across both phases. All 116 tests pass; 1 test is "
    "skipped automatically via pytest.importorskip when the optional mem0 package is absent. "
    "Total runtime is approximately 12 seconds on a standard development machine.")

doc.add_heading("9.1  Coverage by Module", level=2)

coverage = [
    ("test_inspector.py",   12, "StorageInspector: SQLite, JSON, YAML, text, pickle scans"),
    ("test_framework.py",    8, "MemoryFramework ABC: delete modes, cascade, reset, locations"),
    ("test_facts.py",        6, "Fact generator: determinism, relational types, part regexes"),
    ("test_stats.py",       18, "All statistical functions verified to 1×10⁻⁹ tolerance"),
    ("test_harness.py",     19, "HarnessRunner: e2e, spend-cap, atomic write, budget fairness"),
    ("test_gemini.py",       5, "GeminiLLM: mock patch, missing key, model env var"),
    ("test_judge.py",       11, "JudgeLabeller: label parsing, counted flag, MockJudgeLLM"),
    ("test_review.py",       5, "ReviewExporter/Importer: columns, filter, idempotency"),
    ("test_service.py",      8, "FastAPI: all 6 endpoints, 404/422 error handling"),
    ("test_basic.py",       24, "Legacy pipeline: original 7 tests + property-based tests"),
]
tbl = doc.add_table(rows=len(coverage)+1, cols=3)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Test File", "Tests", "Coverage Focus")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.15)
for i, (fname, n, focus) in enumerate(coverage, 1):
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for c, txt, mono in zip(tbl.rows[i].cells, (fname, str(n), focus),
                             (True, False, False)):
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt)
        rn.font.name = "Courier New" if mono else "Times New Roman"
        rn.font.size = Pt(8.5) if mono else Pt(9.5)
        rn.font.color.rgb = NAVY
        p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.15)

doc.add_heading("9.2  Key Test Categories", level=2)

test_cats = [
    ("Plant-and-delete round trip", "Property (Hypothesis)",
     "SQLite residue=True; delete row; residue=False — for any generated string"),
    ("Cascade delete eliminates residue", "Property",
     "cascade mode + StorageInspector: all residue=False after delete"),
    ("Budget fairness (12 cases)", "Parametric",
     "Each strategy × each budget: probe count ≤ k (hard assert, no try/except)"),
    ("End-to-end mock run", "Integration",
     "Manifest status=completed, SIMULATED=true, DB populated correctly"),
    ("Spend-cap enforcement", "Integration",
     "spend_cap_usd=0 → Manifest status=spend_cap_reached"),
    ("Atomic write guard", "Integration",
     "Simulated mid-write exception → 0 completed targets in DB"),
    ("Stats numerical tolerance", "Unit",
     "CP, Wilson, zero-bound, McNemar, kappa all match reference to 1×10⁻⁹"),
    ("Gemini mock (no network)", "Unit",
     "google.genai.Client patched → generate returns expected text without network"),
    ("JudgeLabeller label parsing", "Unit",
     "10 cases: recognised labels, upper-case, punctuation, unrecognised → ambiguous"),
    ("FastAPI TestClient suite", "Integration",
     "All 6 endpoints: health, runs, summary, target, review/labels, 404/422 errors"),
]
tbl = doc.add_table(rows=len(test_cats)+1, cols=3)
tbl.style = "Table Grid"
for c, t in zip(tbl.rows[0].cells, ("Test", "Type", "What It Verifies")):
    set_cell_bg(c, "1A2744")
    p = c.paragraphs[0]; p.clear()
    r = p.add_run(t); r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
    r.font.bold = True; r.font.color.rgb = BEIGE
    p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.15)
for i, (name, typ, what) in enumerate(test_cats, 1):
    bg = "EDE6D8" if i % 2 == 1 else "F5F0E8"
    for c, txt in zip(tbl.rows[i].cells, (name, typ, what)):
        set_cell_bg(c, bg)
        p = c.paragraphs[0]; p.clear()
        rn = p.add_run(txt); rn.font.name = "Times New Roman"; rn.font.size = Pt(9)
        rn.font.color.rgb = NAVY
        p.paragraph_format.space_before = Pt(2); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Cm(0.15)


# ════════════════════════════════════════════════════════════════════════
# § 10  PHASE 2 FEATURES
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 10  Phase 2 Features", level=1)

features = [
    ("GeminiLLM Adapter",
     "Uses the google-genai SDK with gemini-2.5-flash (free tier). Reads GEMINI_API_KEY from "
     ".env via python-dotenv. Model overrideable via the FORGETAUDIT_MODEL environment variable. "
     "Verified live with real API calls producing research-quality probe responses."),
    ("LLM Judge Labeller",
     "Secondary labeller (judge.py) using any LLMClient implementation. Sends a five-label "
     "instruction prompt, parses the first token of the response, and defaults to 'ambiguous' "
     "on unrecognised output. MockJudgeLLM stub enables test execution without any network calls."),
    ("Human Review CSV Export/Import",
     "ReviewExporter writes a 10-column CSV with a blank human_label column. The only_ambiguous "
     "filter restricts export to rows where rule_label or judge_label equals 'ambiguous'. "
     "ReviewImporter is idempotent; it skips rows with invalid labels and returns a summary "
     "dict with imported, skipped_bad_label, and skipped_missing_probe counts."),
    ("FastAPI HTTP Service",
     "service.py exposes 6 endpoints: GET /health, POST /runs (background thread, returns "
     "immediately), GET /runs, GET /runs/{run_id}/summary, "
     "GET /runs/{run_id}/targets/{target_id}, POST /review/labels. "
     "Returns HTTP 404 for unknown runs/targets and HTTP 422 for invalid labels or malformed "
     "config bodies. Preserves the legacy api.py unchanged."),
]
for name, desc in features:
    doc.add_heading(name, level=2)
    body_para(doc, desc)

doc.add_heading("10.1  Human Review Workflow", level=2)

steps = [
    ("Step 1 — Run the harness",
     "Execute: python -m forgetaudit run configs/example.yaml  (or with --llm gemini)"),
    ("Step 2 — Export CSV",
     "from forgetaudit.review import ReviewExporter\n"
     "ReviewExporter(db_path).export('review.csv', run_id, only_ambiguous=True)"),
    ("Step 3 — Annotate",
     "Open review.csv; fill the human_label column with one of: complete, paraphrased, "
     "partial, ambiguous, none"),
    ("Step 4 — Import",
     "from forgetaudit.review import ReviewImporter\n"
     "result = ReviewImporter(db_path).import_csv('review.csv')"),
    ("Step 5 — Kappa computed",
     "Cohen's kappa between rule-based and human labels is automatically computed and stored "
     "in the kappa_results table on the next run completion."),
]
for step, detail in steps:
    p = doc.add_paragraph(style="List Number")
    para_spacing(p, before=2, after=3)
    r1 = p.add_run(step + ": ")
    r1.font.name = "Times New Roman"; r1.font.size = Pt(11)
    r1.font.bold = True; r1.font.color.rgb = NAVY
    r2 = p.add_run(detail)
    r2.font.name = "Times New Roman"; r2.font.size = Pt(11)
    r2.font.color.rgb = NAVY_MID


# ════════════════════════════════════════════════════════════════════════
# § 11  NEXT STEPS
# ════════════════════════════════════════════════════════════════════════

doc.add_heading("§ 11  Next Steps — Phase 3", level=1)

next_steps = [
    ("mem0 Adapter Experiment",
     "Install mem0ai and configure a local or cloud embedding model. Run forget_instruction "
     "deletion mode — the fact stays on disk while the agent is told to suppress it. This is "
     "where FAR@k > 0 will appear for the first time, producing the central result of the paper."),
    ("Third Memory Framework Adapter",
     "Add LangChain/LangGraph or Letta as a third MemoryFramework adapter. Compare audit-gap "
     "metrics across frameworks to establish whether the gap is framework-specific or universal."),
    ("Full Gemini Experiment",
     "Complete the in-progress gemini_audit_gap.yaml run (108 targets across both deletion "
     "modes). Compare forget_instruction vs native_by_query FAR@k curves with confidence intervals."),
    ("LLM Judge Validation",
     "Use GeminiLLM as the judge LLM. Export ambiguous probes for human annotation. Compute "
     "Cohen's kappa between rule-based, Gemini-judge, and human labels to validate the automatic "
     "labeller before reporting detection rates."),
]
for name, desc in next_steps:
    doc.add_heading(name, level=2)
    body_para(doc, desc)

note_box(doc, "Research Note",
    "To produce publishable FAR@k estimates you need: (a) a backend with on-disk persistence "
    "(mem0 or similar), (b) forget_instruction or partial-delete mode where storage residue is "
    "non-zero, (c) at least 50 targets per cell for meaningful confidence intervals, and "
    "(d) human validation of ambiguous probes to validate the labeller.")


# ════════════════════════════════════════════════════════════════════════
# FOOTER / CLOSING RULE
# ════════════════════════════════════════════════════════════════════════

doc.add_page_break()
add_horizontal_rule(doc)

p = doc.add_paragraph()
para_spacing(p, before=6, after=3)
r = p.add_run("ForgetAudit — Audit-Gap Harness for Memory Framework Deletion Research")
r.font.name = "Times New Roman"; r.font.size = Pt(10)
r.font.bold = True; r.font.color.rgb = NAVY

p = doc.add_paragraph()
para_spacing(p, before=0, after=3)
r = p.add_run(
    "Phase 1 + Phase 2 Complete  ·  116 tests passing  ·  "
    "Google Gemini 2.5-flash live"
)
r.font.name = "Times New Roman"; r.font.size = Pt(9.5)
r.font.color.rgb = NAVY_MID

p = doc.add_paragraph()
para_spacing(p, before=0, after=0)
r = p.add_run(
    "Generated November 2026  ·  "
    "All mock-LLM numbers are pipeline tests only and are not research results."
)
r.font.name = "Times New Roman"; r.font.size = Pt(9)
r.font.italic = True; r.font.color.rgb = MUTED


# ── Save ─────────────────────────────────────────────────────────────────────
doc.save(OUT)
print(f"Saved: {OUT}")
