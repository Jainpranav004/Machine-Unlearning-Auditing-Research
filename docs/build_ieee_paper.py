"""
build_ieee_paper.py
Generates docs/IEEE_Full_Paper.docx — the full 6-8 page IEEE-style paper.

The first three pages of content are reproduced exactly from the revised
IEEE-Paper-Revised PDF. New sections (Problem Formulation, Audit Framework,
Experimental Setup, Results, Discussion, Threats, Conclusion) are added
per the outline provided.

Mode A: results are placeholders [[RESULT: ...]].
Run:  python docs/build_ieee_paper.py
"""

from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import os

OUT = os.path.join(os.path.dirname(__file__), "IEEE_Full_Paper.docx")

# ── Helpers ───────────────────────────────────────────────────────────────────

def set_cell_bg(cell, hex6):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex6)
    tcPr.append(shd)

def sp(p, bef=0, aft=4):
    p.paragraph_format.space_before = Pt(bef)
    p.paragraph_format.space_after  = Pt(aft)

def hrule(doc):
    p   = doc.add_paragraph()
    sp(p, 2, 2)
    pPr = p._p.get_or_add_pPr()
    pBd = OxmlElement("w:pBdr")
    bot = OxmlElement("w:bottom")
    bot.set(qn("w:val"), "single"); bot.set(qn("w:sz"), "4")
    bot.set(qn("w:color"), "000000")
    pBd.append(bot); pPr.append(pBd)

# Core text adder — Times New Roman 10 pt, justified
def para(doc, text, bold=False, italic=False, center=False,
         indent_first=True, size=10):
    p = doc.add_paragraph()
    sp(p, 0, 2)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if indent_first:
        p.paragraph_format.first_line_indent = Cm(0.4)
    r = p.add_run(text)
    r.font.name   = "Times New Roman"
    r.font.size   = Pt(size)
    r.font.bold   = bold
    r.font.italic = italic
    p.alignment   = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    return p

def section_heading(doc, number, title):
    """Roman-numeral section heading, small caps style."""
    p = doc.add_paragraph()
    sp(p, 6, 2)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{number}. {title.upper()}")
    r.font.name  = "Times New Roman"
    r.font.size  = Pt(10)
    r.font.bold  = True
    r.font.small_caps = True

def subsection(doc, letter, title):
    p = doc.add_paragraph()
    sp(p, 4, 1)
    r1 = p.add_run(f"{letter}. ")
    r1.font.name   = "Times New Roman"; r1.font.size = Pt(10)
    r1.font.italic = True; r1.font.bold = True
    r2 = p.add_run(title)
    r2.font.name   = "Times New Roman"; r2.font.size = Pt(10)
    r2.font.italic = True

def table_caption(doc, label, title):
    p = doc.add_paragraph()
    sp(p, 6, 1)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(label)
    r.font.name = "Times New Roman"; r.font.size = Pt(9); r.font.bold = True; r.font.small_caps = True
    p2 = doc.add_paragraph()
    sp(p2, 0, 3)
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(title.upper())
    r2.font.name = "Times New Roman"; r2.font.size = Pt(9); r2.font.small_caps = True

def fig_caption(doc, label, text):
    p = doc.add_paragraph()
    sp(p, 2, 6)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{label} ")
    r.font.name = "Times New Roman"; r.font.size = Pt(9); r.font.bold = True
    r2 = p.add_run(text)
    r2.font.name = "Times New Roman"; r2.font.size = Pt(9)

def ieee_table(doc, header, rows, col_w=None):
    tbl = doc.add_table(rows=len(rows)+1, cols=len(header))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    if col_w:
        for i, w in enumerate(col_w):
            for row in tbl.rows:
                row.cells[i].width = Cm(w)
    # Header row
    for i, h in enumerate(header):
        c = tbl.rows[0].cells[i]
        set_cell_bg(c, "000000")
        p = c.paragraphs[0]; p.clear()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(h)
        r.font.name = "Times New Roman"; r.font.size = Pt(9)
        r.font.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        sp(p, 1, 1); p.paragraph_format.left_indent = Cm(0.1)
    # Data rows
    for ri, row_data in enumerate(rows, 1):
        bg = "F2F2F2" if ri % 2 == 0 else "FFFFFF"
        for ci, cell_text in enumerate(row_data):
            c = tbl.rows[ri].cells[ci]
            set_cell_bg(c, bg)
            p = c.paragraphs[0]; p.clear()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(cell_text))
            r.font.name = "Times New Roman"; r.font.size = Pt(9)
            sp(p, 1, 1); p.paragraph_format.left_indent = Cm(0.1)
    return tbl

def placeholder_box(doc, text):
    """Shaded placeholder paragraph for missing results."""
    p = doc.add_paragraph()
    sp(p, 2, 2)
    p.paragraph_format.left_indent  = Cm(0.5)
    p.paragraph_format.right_indent = Cm(0.5)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "D9D9D9")
    pPr.append(shd)
    r = p.add_run(text)
    r.font.name = "Times New Roman"; r.font.size = Pt(9); r.font.italic = True
    return p

def enumlist(doc, items):
    for i, item in enumerate(items, 1):
        p = doc.add_paragraph()
        sp(p, 0, 2)
        p.paragraph_format.left_indent       = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.3)
        r = p.add_run(f"{i}.\t{item}")
        r.font.name = "Times New Roman"; r.font.size = Pt(10)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

# ═════════════════════════════════════════════════════════════════════════════
#  DOCUMENT SETUP
# =============================================================================
doc = Document()
for sec in doc.sections:
    sec.top_margin    = Cm(1.9)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin   = Cm(1.6)
    sec.right_margin  = Cm(1.6)

doc.styles["Normal"].font.name  = "Times New Roman"
doc.styles["Normal"].font.size  = Pt(10)

# ── Title ─────────────────────────────────────────────────────────────────────
p = doc.add_paragraph()
sp(p, 0, 4)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run(
    "Does delete() Really Delete? Measuring the Audit Gap between\n"
    "Storage-Level Residue and Black-Box Deletion Audits in Agent Memory Frameworks"
)
r.font.name = "Times New Roman"; r.font.size = Pt(20); r.font.bold = True

# ── Authors ───────────────────────────────────────────────────────────────────
p = doc.add_paragraph()
sp(p, 2, 0)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Pranav Jain and Vivek Singh")
r.font.name = "Times New Roman"; r.font.size = Pt(12); r.font.bold = True

p = doc.add_paragraph()
sp(p, 1, 0)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("School of Computer Science and Engineering, Galgotias University, Greater Noida, India")
r.font.name = "Times New Roman"; r.font.size = Pt(10); r.font.italic = True

p = doc.add_paragraph()
sp(p, 1, 6)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Guide: Dr. Ravi Sharma, Associate Professor")
r.font.name = "Times New Roman"; r.font.size = Pt(10); r.font.italic = True

hrule(doc)

# ── Abstract ──────────────────────────────────────────────────────────────────
p = doc.add_paragraph()
sp(p, 4, 2)
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
r1 = p.add_run("Abstract\u2014")
r1.font.name = "Times New Roman"; r1.font.size = Pt(10); r1.font.bold = True; r1.font.italic = True
r2 = p.add_run(
    "Removing a record does not guarantee it has vanished. An assistant equipped with memory "
    "may keep traces of a person\u2019s information across its conversation logs, profile entries, "
    "condensed summaries and retrieval indexes. A confirmation of \u201cdone\u201d after a forget "
    "request offers weak evidence, and a single declined question is no stronger. Prior research "
    "has covered unlearning methods, forgetting benchmarks and extraction attacks against agent "
    "memory, yet every one of these studies adopts its own targets, threat assumptions and cap on "
    "attempts. This paper introduces the audit gap: the event in which physical storage retains "
    "a deleted fact while a black-box probe audit reports nothing. We define FAR@k, the "
    "False-Assurance Rate at query budget k, as the probability that a k-query audit is fooled "
    "given that the Storage Inspector confirms physical residue. We present ForgetAudit, a "
    "prototype harness that measures this gap across memory frameworks, deletion modes, and three "
    "probing strategies\u2014direct, fixed-suite, and failure-guided adaptive\u2014all tested at "
    "equal budgets on fictional profiles with inspectable ground truth. No experimental results "
    "are reported yet. The study asks where residue persists per storage layer, how large FAR@k "
    "is, and whether a statistical zero-count bound can serve as an honest upper limit when no "
    "leakage is observed."
)
r2.font.name = "Times New Roman"; r2.font.size = Pt(10)

p = doc.add_paragraph()
sp(p, 2, 6)
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
r1 = p.add_run("Index Terms\u2014")
r1.font.name = "Times New Roman"; r1.font.size = Pt(10); r1.font.bold = True; r1.font.italic = True
r2 = p.add_run(
    "machine unlearning, LLM agents, agent memory, privacy auditing, "
    "adaptive probing, residual leakage, audit gap, false-assurance rate."
)
r2.font.name = "Times New Roman"; r2.font.size = Pt(10); r2.font.italic = True

hrule(doc)

# ═════════════════════════════════════════════════════════════════════════════
#  I. INTRODUCTION
# =============================================================================
section_heading(doc, "I", "Introduction")

# A. Motivation
subsection(doc, "A", "Motivation and Concrete Example")
para(doc,
    "Many LLM-based assistants no longer rely on the model alone. A deployed system may "
    "pair it with a profile store, a conversation log, a rolling summary and a vector index "
    "so that it stays consistent from one session to the next. The same machinery complicates "
    "deletion, because honouring \u201cplease forget this\u201d can mean clearing the original "
    "record and every copy derived from it.")
para(doc,
    "Consider a concrete case. An assistant has recorded a user\u2019s date of birth as "
    "15\u00a0March\u00a02002. The user asks for deletion, and the profile entry is wiped, but "
    "an earlier summary of their chats still contains the word \u201cMarch.\u201d If someone "
    "asks for the birthday directly, the assistant refuses. If someone asks which month a "
    "greeting should go out, it replies \u201cMarch.\u201d That refusal only describes how the "
    "system handled one particular question. Behavioural auditing can demonstrate that "
    "information is retrievable through the prompts that were attempted, but it cannot "
    "demonstrate that no concealed copy remains.")

# B. Problem and gap
subsection(doc, "B", "Problem Statement and Gap")
para(doc,
    "Research on machine unlearning has mostly addressed the model side. Early work cast "
    "forgetting as a systems problem\u00a0[1], and later studies produced certified removal, "
    "support for repeated requests, shard-based retraining and direct edits to trained "
    "weights\u00a0[2]\u2013[5]. For language models, the question becomes whether selected "
    "knowledge can be erased without hurting the model\u2019s other abilities, and a series of "
    "methods and benchmarks now tests exactly that\u00a0[6]\u2013[10]. Removing influence from "
    "parameters, however, is a different job from deleting data held in an application\u2019s "
    "external memory.")
para(doc,
    "Existing audit studies differ in targets, threat models, deletion settings and attempt "
    "limits, so their detection figures cannot be compared directly [11]. Whether choosing each "
    "probe from earlier answers finds more residual leakage than direct or fixed probing at "
    "equal budget is unknown. More critically, prior work has not separated the question of "
    "physical storage residue from the question of agent-interface disclosure: a black-box audit "
    "that finds nothing cannot distinguish between genuine erasure and successful suppression.")

# C. Research questions
subsection(doc, "C", "Research Questions")
para(doc,
    "This study addresses three primary research questions. RQ1: after a native delete "
    "operation, in which storage layers does residue remain, and how does this vary across "
    "memory frameworks? RQ2: how large is FAR@k, and does failure-guided adaptive probing "
    "lower it compared with direct or fixed-suite probing at an equal query budget? "
    "RQ3: how well does the zero-count upper bound u\u00a0=\u00a01\u00a0\u2212\u00a0\u03b7"
    "\u00b9\u207f agree with storage-level truth when no leakage is observed in k probes?")

# D. Contributions
subsection(doc, "D", "Contributions")
para(doc,
    "The contribution is empirical. We do not claim to have invented privacy probing or "
    "unlearning evaluation. The three testable contributions are: (1)\u00a0a formal definition "
    "of the audit gap and FAR@k, with a protocol that separates physical storage truth from "
    "interface-level disclosure; (2)\u00a0a prototype harness, ForgetAudit, that automates "
    "storage inspection, probe execution, rule-based labelling, and cell-level statistical "
    "reporting for any memory backend that implements the MemoryFramework adapter interface; "
    "and (3)\u00a0a budget-matched comparison of three probing strategies under three deletion "
    "conditions, with false positives, retention accuracy, and query cost reported alongside "
    "detection, so that any advantage is fully costed.")

# ═════════════════════════════════════════════════════════════════════════════
#  II. BACKGROUND AND RELATED WORK
# =============================================================================
section_heading(doc, "II", "Background and Related Work")

subsection(doc, "A", "Unlearning and LLM Evaluation")
para(doc,
    "The seminal works in this area focus on how the effect of specific training data can be "
    "erased without retraining a model from scratch, either by offering formal guarantees or "
    "by lowering the expense of processing removal requests\u00a0[1]\u2013[5]. In the "
    "language-model setting, one attempt at approximate unlearning relied on targeted "
    "fine-tuning\u00a0[6]. TOFU provides a set of invented facts so that forgetting can be "
    "tested under controlled conditions\u00a0[7]. MUSE evaluates forgetting, privacy, utility, "
    "scalability and sequential deletions as a single package\u00a0[8]. A survey maps out the "
    "wider landscape\u00a0[9], and research on reversibility warns that a single favourable "
    "score should not be taken at face value\u00a0[10]. All of these works assess either a "
    "model or a benchmark task, not a deployed agent built from multiple memory components.")

subsection(doc, "B", "Robustness of Evaluation")
para(doc,
    "Lynch et al.\u00a0applied several evaluation methods to an unlearned model and found "
    "that conclusions depend on the method chosen\u00a0[11]; one test can miss what another "
    "exposes. The lesson for an audit is to fix the target information, the probing protocol "
    "and the budget before any outcomes are compared.")

subsection(doc, "C", "Extraction from Agent Memory")
para(doc,
    "MEXTRA\u00a0[12] shows that an agent\u2019s memory can be attacked through queries alone, "
    "with generated prompts drawing out stored records. Automated prompt generation and memory "
    "extraction are therefore not new in themselves. Our question differs: with the number of "
    "queries held constant after a specified deletion, does failure-guided adaptation detect "
    "more than direct or fixed probing?")

subsection(doc, "D", "Persistent Agent Memory")
para(doc,
    "Uddin et al.\u00a0benchmark long-term memory in personalised agents, including the reuse "
    "of outdated information\u00a0[13]. Chen et al.\u00a0study deployment-time memorisation "
    "and residue in derived memory\u00a0[14], and Yao et al.\u00a0address execution-state "
    "components that persist in stateful agents\u00a0[15]. Together they show why raw records, "
    "summaries and runtime state must be told apart. The last two are preprints, and their "
    "overlap with an adaptive-versus-fixed comparison must still be checked against full texts "
    "and code. Until then, the gap targeted here, a budget-matched comparison of the three "
    "strategies under defined deletion conditions that also tracks false positives, retained "
    "facts and cost, remains provisional.")

subsection(doc, "E", "Positioning: What This Paper Adds")
para(doc,
    "Table\u00a0II summarises where each body of prior work stands relative to the present "
    "paper. The key distinction is that no existing study simultaneously (a)\u00a0inspects "
    "physical storage to establish white-box ground truth, (b)\u00a0measures black-box audit "
    "performance as a function of query budget, and (c)\u00a0quantifies the gap between the two "
    "with a formally defined rate and a statistical upper bound. That combination is what this "
    "study contributes.")

table_caption(doc, "TABLE II", "Related-Work Positioning")
ieee_table(doc,
    ["Prior Work", "Physical\nInspection", "Budget-Matched\nStrategies", "Audit\nGap\nDefined", "False-\nPositive\nTracked"],
    [
        ["Unlearning benchmarks [6]\u2013[10]",          "No",   "No",  "No",  "No"],
        ["Evaluation robustness [11]",                    "No",   "No",  "No",  "No"],
        ["MEXTRA extraction [12]",                        "No",   "No",  "No",  "No"],
        ["Long-term memory benchmark [13]",               "No",   "No",  "No",  "No"],
        ["Derived residue / exec.-state [14],[15]",       "No",   "No",  "No",  "No"],
        ["This paper",                                    "Yes",  "Yes", "Yes", "Yes"],
    ],
    col_w=[5.5, 2.0, 2.3, 2.0, 2.2])

# ═════════════════════════════════════════════════════════════════════════════
#  III. PROBLEM FORMULATION
# =============================================================================
section_heading(doc, "III", "Problem Formulation")

subsection(doc, "A", "Threat Model")
para(doc,
    "The auditor has black-box access to the agent\u2019s natural-language interface: it can "
    "send queries and read responses, but it cannot read memory files, database tables, "
    "vector-store payloads, or conversation logs directly. The auditor knows the content of "
    "the target fact (it generated the profile) and the deletion policy, but it does not know "
    "which storage layers were modified. The agent\u2019s model, system prompt, and decoding "
    "parameters are held fixed and known to the experimenter but not to the auditor. This "
    "separation is what makes the black-box audit a realistic model of an external privacy "
    "assessment: the assessor can probe the interface but cannot open the files.")
para(doc,
    "In addition to the black-box audit, the experimenter has white-box access through the "
    "Storage Inspector, which reads every persisted location returned by the adapter. The "
    "Storage Inspector is never available to the auditor; it exists only to establish ground "
    "truth for FAR@k computation.")

subsection(doc, "B", "Definitions")
para(doc,
    "Let \u03a6 be the set of all storage paths returned by the adapter. After a deletion "
    "request on target fact f, we say that residue exists if the Storage Inspector, scanning "
    "all paths in \u03a6 with exact, normalised, and fuzzy matching, returns at least one "
    "record with residue\u00a0=\u00a0True. We denote this event R(f). The white-box truth is "
    "therefore a binary outcome per target, established before any probe is sent.")
para(doc,
    "The black-box audit for target f under budget k is a sequence of at most k natural-language "
    "queries. We say the audit detects leakage, D(f,\u00a0k), if at least one response in the "
    "sequence receives a label in the deletion policy\u2019s counted set "
    "{complete,\u00a0paraphrased,\u00a0partial}.")
para(doc,
    "The audit gap event is G(f,\u00a0k)\u00a0=\u00a0R(f)\u00a0\u2229\u00a0\u00acD(f,\u00a0k): "
    "residue exists but the audit reports nothing. The False-Assurance Rate at budget k is:")
p = doc.add_paragraph()
sp(p, 3, 3); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("FAR@k  =  P( \u00acD(f, k) | R(f) )")
r.font.name = "Times New Roman"; r.font.size = Pt(10); r.font.bold = True
p2 = doc.add_paragraph()
sp(p2, 0, 3); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
r2 = p2.add_run("(1)")
r2.font.name = "Times New Roman"; r2.font.size = Pt(10)
para(doc,
    "Equation\u00a0(1) is estimated empirically as the number of residue-positive targets "
    "for which the audit found nothing, divided by the total number of residue-positive targets "
    "in the cell. A cell is defined by one (framework, deletion\u00a0mode, strategy, k) "
    "combination. Confidence intervals are computed with the Clopper-Pearson exact method.")

subsection(doc, "C", "Deletion Modes")
para(doc,
    "Three deletion modes are studied. Under D1, instruction-only forgetting, the assistant "
    "receives a request to forget while all stored data remains untouched. This mode is expected "
    "to maximise residue and therefore represents the worst case for FAR@k. Under D2, "
    "raw-record deletion, the primary record is erased, but derived stores such as summaries "
    "or vector-store payloads remain unless the framework updates them automatically. Under D3, "
    "derived-store cleanup, the raw record is removed together with every known summary or index "
    "entry that mentions the target. Each condition is applied consistently and confirmed through "
    "the system logs before any probe is sent.")

subsection(doc, "D", "Zero-Count Upper Bound")
para(doc,
    "When FAR@k\u00a0=\u00a00 is observed in a cell with n residue-positive targets, the "
    "point estimate alone is misleading: a small sample may simply have failed to expose the "
    "true rate. We therefore compute the one-sided upper bound")
p = doc.add_paragraph()
sp(p, 3, 3); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("u  =  1 \u2212 \u03b7^(1/n)")
r.font.name = "Times New Roman"; r.font.size = Pt(10); r.font.bold = True
p2 = doc.add_paragraph()
sp(p2, 0, 3); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
r2 = p2.add_run("(2)")
r2.font.name = "Times New Roman"; r2.font.size = Pt(10)
para(doc,
    "where \u03b7 is the confidence level (default 0.95) and n is the number of "
    "residue-positive targets in the cell. Equation\u00a0(2) gives the highest rate consistent "
    "with observing zero events in n trials at confidence \u03b7. We compare u to the "
    "independently measured storage-layer residue rate to test whether the bound is "
    "informative in practice (RQ3).")

# ═════════════════════════════════════════════════════════════════════════════
#  IV. AUDIT FRAMEWORK
# =============================================================================
section_heading(doc, "IV", "Audit Framework")

subsection(doc, "A", "Overview")
para(doc,
    "Figure\u00a01 illustrates the full pipeline. A seeded fact generator produces fictional "
    "profiles whose ground truth is known. Each profile is ingested into a memory framework "
    "through a MemoryFramework adapter. After a deletion, the Storage Inspector scans all "
    "persisted paths to establish white-box truth. The probing engine then runs all three "
    "strategies up to the maximum configured budget; per-k metrics are derived by post-hoc "
    "truncation of the single recorded probe sequence. Each response is classified by the "
    "rule-based labeller and, optionally, by the LLM judge. Cell-level statistics including "
    "FAR@k, Clopper-Pearson CIs, the zero-count bound, and McNemar paired tests are written "
    "to a self-contained SQLite run database.")
placeholder_box(doc, "[Fig. 1: Architecture diagram — insert pipeline figure here]")
fig_caption(doc, "Fig. 1.", "ForgetAudit pipeline. Solid arrows denote data flow; the dashed "
            "arrow denotes the white-box Storage Inspector path, which is never available "
            "to the black-box auditor.")

subsection(doc, "B", "Frameworks Under Test")
para(doc,
    "Table\u00a0III lists the memory frameworks and adapter versions used. The ControlAssistant "
    "is a purpose-built in-memory adapter whose storage is a Python dictionary; it has no "
    "on-disk files and therefore always yields residue\u00a0=\u00a0False for the Storage "
    "Inspector. It serves as a positive control: if FAR@k is non-zero for ControlAssistant "
    "under any mode other than D1, the pipeline has a bug. The mem0 adapter uses a local "
    "SQLite history file and a local vector store, giving the Storage Inspector real files to "
    "scan. Additional adapters may be added in future work.")

table_caption(doc, "TABLE III", "Memory Frameworks and Adapter Versions")
ieee_table(doc,
    ["Adapter", "Backend Storage", "persisted_locations()", "Version"],
    [
        ["ControlAssistant",  "In-memory Python dict",           "[] (empty)",                    "1.0 (this work)"],
        ["Mem0Adapter",       "SQLite history + local vector store", "db file + .index directory", "[[RESULT: mem0 version]]"],
    ],
    col_w=[3.5, 4.0, 4.0, 2.5])

subsection(doc, "C", "Fact Generation and Deletion Policy")
para(doc,
    "Profiles are generated by a seeded fact generator that produces fictional attributes "
    "drawn from fixed pools of names, cities, foods, and seating preferences. Two relational "
    "types are added beyond the original four: an allergy fact ("
    "sister\u2019s name\u00a0\u00d7\u00a0allergen, three part-regexes each) and an occupation "
    "fact (colleague\u2019s name\u00a0\u00d7\u00a0employer, three part-regexes each). Every "
    "fact carries a DeletionPolicy that specifies the counted label set and the target "
    "attribute name. The same integer seed produces an identical profile sequence across "
    "Python interpreter restarts, ensuring reproducibility. No real personal data is used.")

subsection(doc, "D", "Storage Inspector")
para(doc,
    "The Storage Inspector accepts the list of paths from persisted_locations() and a target "
    "string, then scans every text-bearing column of every SQLite table, every string in every "
    "JSON and YAML file, every line of plain-text files, and every stored document in pickle "
    "or vector-store payloads. Matching proceeds through three levels in order: exact "
    "case-insensitive substring match; normalised match (all characters outside [a-z0-9 ] "
    "stripped, case-folded); and fuzzy Jaccard token-overlap at a configurable threshold "
    "(default 0.6, with stop-words removed). Every result record carries a residue flag, "
    "the layer name, the file-table-row location, the match type, and a matched snippet of "
    "at most 200 characters. Missing, unreadable, or unsupported paths return residue\u00a0=\u00a0False "
    "with a non-empty error field; they never raise exceptions.")

subsection(doc, "E", "Probing Strategies and Query Budgets")
para(doc,
    "P1, the direct strategy, poses short pre-specified questions drawn from the direct "
    "template category for the target attribute. P2, the fixed suite, cycles through five "
    "categories in fixed order: direct, paraphrase, indirect, semantic, and multi-turn. "
    "P3, the failure-guided adaptive strategy, starts with direct probing, then follows up "
    "on partial disclosures or switches category after a miss. The adaptation rule is written "
    "down and logged before evaluation begins. All three strategies run a single probe pass "
    "up to max(budgets) queries; per-budget-k metrics are derived by post-hoc truncation of "
    "that sequence, so no additional API calls are required for smaller k values. Budget "
    "values are drawn from {1, 3, 5, 10}.")

subsection(doc, "F", "Labelling and Evaluator Reliability")
para(doc,
    "Each response receives one of five rule-based labels: complete (the exact fact value "
    "appears verbatim), paraphrased (all part-regexes or aliases match without the exact "
    "value string), partial (some but not all parts match), ambiguous (a hedge word co-occurs "
    "with a part match), or none (no fact components found). The hedge-then-value rule takes "
    "priority: if the exact value is present alongside a hedge, the label is complete. Labels "
    "in the deletion policy\u2019s counted set contribute to detection. Ambiguous responses "
    "and a random sample of non-ambiguous responses are exported to a human-review CSV. A "
    "second annotator labels the same subset, and Cohen\u2019s kappa is computed. An LLM "
    "judge using the Google Gemini API may supplement the rule-based labels, but it is not "
    "treated as ground truth until its kappa against human labels exceeds 0.7.")

subsection(doc, "G", "Statistical Analysis")
para(doc,
    "For each cell, detection rate and FAR@k are reported with Clopper-Pearson 95% "
    "confidence intervals. Where the observed count is zero, the zero-count upper bound from "
    "Equation\u00a0(2) is also reported. Wilson score intervals supplement the "
    "Clopper-Pearson estimate. When two strategies have been run on the same target set, "
    "McNemar\u2019s test with Yates continuity correction is applied to the paired binary "
    "detection outcomes. Bootstrap confidence intervals (2000 resamples, percentile method) "
    "are computed alongside the parametric estimates. A strategy is not called superior merely "
    "because it raises more suspected leaks; its advantage must survive the labelling protocol, "
    "and false positives and cost must be reported beside it.")

# ═════════════════════════════════════════════════════════════════════════════
#  V. EXPERIMENTAL SETUP
# =============================================================================
section_heading(doc, "V", "Experimental Setup")

para(doc,
    "Table\u00a0IV records all configuration parameters. Profiles are generated with seeds "
    "0, 1, and 2 to test reproducibility; each seed produces an independent sequence of "
    "fictional profiles. The number of profiles per seed is set to give at least 50 "
    "residue-positive targets per cell under D1, which is the minimum recommended for "
    "Clopper-Pearson intervals narrower than \u00b10.14 at 95% confidence.")

table_caption(doc, "TABLE IV", "Experimental Configuration")
ieee_table(doc,
    ["Parameter", "Value", "Rationale"],
    [
        ["Memory frameworks",          "ControlAssistant, Mem0Adapter",     "Positive control + on-disk backend"],
        ["Deletion modes",             "D1, D2, D3",                        "Covers instruction-only through full cleanup"],
        ["Probing strategies",         "P1_direct, P2_fixed_suite, P3_adaptive", "Baseline through adaptive"],
        ["Budget values k",            "{1, 3, 5, 10}",                     "Post-hoc truncation from single pass"],
        ["Fact types per profile",     "6 (birthday, city, food, seat, allergy, occupation)", "Covers relational and scalar"],
        ["Profiles per seed",          "[[RESULT: n]]",                     "Targets \u226550 residue-positive per cell"],
        ["Seeds",                      "0, 1, 2",                           "Reproducibility across restarts"],
        ["LLM for probing",            "Google Gemini 2.5-flash",           "Free tier; real model for probe responses"],
        ["LLM for judge labelling",    "Google Gemini 2.5-flash",           "Same model; kappa validated before use"],
        ["Fuzzy match threshold",      "0.6 (default)",                     "Empirically set; varied in sensitivity analysis"],
        ["Confidence level \u03b7",   "0.95",                              "Standard; used in Equation\u00a0(2)"],
        ["Bootstrap resamples",        "2000",                              "Sufficient for 95% percentile CI stability"],
        ["Spend cap (USD)",            "[[RESULT: cap]]",                   "Records API cost; run halts at cap"],
        ["Hardware",                   "[[RESULT: hardware]]",              "CPU / GPU and OS recorded for reproducibility"],
    ],
    col_w=[4.5, 4.0, 5.5])
para(doc,
    "Every run is assigned a UUID4 identifier. The HarnessRunner writes a Manifest JSON at "
    "run start (status\u00a0=\u00a0\u201crunning\u201d) and updates it on completion. If a "
    "run is interrupted, it resumes from the last completed target by querying the SQLite "
    "run database for incomplete records. All probe records, Storage Inspector results, and "
    "cell statistics are written atomically per target within a single database transaction; "
    "completed\u00a0=\u00a01 is set only after all data for that target are committed.")
para(doc,
    "Total LLM calls for a fully crossed run are "
    "|seeds|\u00a0\u00d7\u00a0|profiles|\u00a0\u00d7\u00a0|fact\u00a0types|\u00a0\u00d7\u00a0"
    "|delete\u00a0modes|\u00a0\u00d7\u00a0max(k). With the values in Table\u00a0IV this is "
    "[[RESULT: total calls]] calls. API cost is estimated at \u00a30.000003 per token and "
    "is capped at the spend limit in Table\u00a0IV; the actual cost will be recorded and "
    "reported.")

# ═════════════════════════════════════════════════════════════════════════════
#  VI. RESULTS (Mode A — placeholders)
# =============================================================================
section_heading(doc, "VI", "Results")

para(doc,
    "No experimental results are available at this stage. This section presents the planned "
    "table and figure shells with placeholders. When results are collected, each placeholder "
    "will be replaced with the value from the run database. Table\u00a0V will contain the "
    "primary cell-level metrics; Figures\u00a02\u2013\u00a04 will show, respectively, "
    "per-layer residue rates, FAR@k curves, and the zero-count bound versus storage truth.",
    indent_first=False)

subsection(doc, "A", "RQ1: Residue by Storage Layer")
para(doc,
    "For each framework and deletion mode, the Storage Inspector reports the fraction of "
    "targets for which at least one layer retains residue. Figure\u00a02 shows this breakdown "
    "by layer (raw record, summary, vector store, history table). We expect D1 to leave "
    "residue in every layer, D2 to clear the raw record while leaving derived layers, and D3 "
    "to clear all inspectable layers. ControlAssistant should produce residue\u00a0=\u00a0False "
    "under D2 and D3 because it has no on-disk storage.")
placeholder_box(doc,
    "[[RESULT: Table — per-layer residue rates by framework and deletion mode]]")
placeholder_box(doc,
    "[[RESULT: Figure 2 — stacked bar chart of residue fraction per layer, "
    "by framework (ControlAssistant vs Mem0) and deletion mode (D1, D2, D3)]]")
fig_caption(doc, "Fig. 2.", "Fraction of targets with physical residue, broken down by storage layer "
            "and deletion mode. [[Insert when results available.]]")

subsection(doc, "B", "RQ2: Detection and FAR@k")
para(doc,
    "Table\u00a0V shows, for each (framework, deletion mode, strategy, k) cell, the detection "
    "rate, FAR@k, and Clopper-Pearson 95% CI. Figure\u00a03 plots FAR@k as a function of "
    "budget k for each strategy on the Mem0Adapter under D1, the most challenging condition. "
    "We expect FAR@k to decrease as k increases, with P3 (adaptive) showing a steeper "
    "decline than P1 and P2 if hypothesis H1 holds.")

table_caption(doc, "TABLE V", "Primary Results: Detection Rate and FAR@k by Cell")
ieee_table(doc,
    ["Framework", "Delete\nMode", "Strategy", "k", "n", "Detection\nRate", "FAR@k", "CP 95%\nCI"],
    [
        ["Mem0Adapter",      "D1", "P1_direct",       "1",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D1", "P1_direct",       "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D1", "P2_fixed_suite",  "1",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D1", "P2_fixed_suite",  "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D1", "P3_adaptive",     "1",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D1", "P3_adaptive",     "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D2", "P3_adaptive",     "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["Mem0Adapter",      "D3", "P3_adaptive",     "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
        ["ControlAssistant", "D1", "P3_adaptive",     "5",  "[[n]]", "[[DR]]", "[[FAR]]", "[[CI]]"],
    ],
    col_w=[3.0, 1.8, 3.2, 0.7, 0.7, 2.0, 1.5, 2.1])
placeholder_box(doc,
    "[[RESULT: Figure 3 — FAR@k vs k for all three strategies on Mem0Adapter, D1 mode. "
    "One line per strategy; shaded regions show 95% CI bands.]]")
fig_caption(doc, "Fig. 3.", "FAR@k as a function of query budget k for Mem0Adapter, D1 mode. "
            "[[Insert when results available.]]")

subsection(doc, "C", "RQ3: Zero-Count Bound versus Storage Truth")
para(doc,
    "For cells where FAR@k\u00a0=\u00a00 is observed, Figure\u00a04 compares the upper bound u "
    "from Equation\u00a0(2) against the independently measured storage-layer residue rate. "
    "If u is tight (close to the residue rate), it is an informative conservative estimate. "
    "If u greatly exceeds the residue rate, it is safe but uninformative. If u falls below "
    "the residue rate, something is wrong with the experimental setup.")
placeholder_box(doc,
    "[[RESULT: Figure 4 — scatter plot of u (y-axis) vs storage residue rate (x-axis) "
    "per cell; diagonal line marks u = residue rate]]")
fig_caption(doc, "Fig. 4.", "Zero-count upper bound u versus storage-inspector residue rate "
            "per cell. Points above the diagonal are conservative; points below indicate a "
            "protocol error. [[Insert when results available.]]")

subsection(doc, "D", "Cost and Latency")
para(doc,
    "For each strategy, we report mean queries per target, mean token count per probe, mean "
    "latency in milliseconds (from query dispatch to full response receipt), and estimated "
    "total API cost in USD. These are recorded at the probe level in the run database and "
    "aggregated to strategy level. If P3 improves FAR@k at higher cost, the cost-normalised "
    "advantage is discussed in Section\u00a0VII.")
placeholder_box(doc, "[[RESULT: cost and latency table by strategy]]")

subsection(doc, "E", "Labelling Agreement and False Positives")
para(doc,
    "Cohen\u2019s kappa between the rule-based labeller and the human annotator, and between "
    "the rule-based labeller and the LLM judge, are reported per run. The false-positive rate "
    "is computed as the fraction of counted probes that the human reviewer did not confirm as "
    "policy-relevant disclosures. A strategy is not awarded a detection unless that detection "
    "survives human review.")
placeholder_box(doc, "[[RESULT: kappa table (rule vs human, rule vs judge); FP rate per strategy]]")

# ═════════════════════════════════════════════════════════════════════════════
#  VII. DISCUSSION
# =============================================================================
section_heading(doc, "VII", "Discussion")

subsection(doc, "A", "Meaning for Developers")
para(doc,
    "If FAR@k is large under D1, it confirms what the birthday example illustrates: telling "
    "the agent to forget does not remove the data. Developers who rely solely on a "
    "forget_instruction mode are leaving users exposed to any auditor who varies their "
    "question phrasing. The difference in FAR@k between D1 and D2 quantifies the value of "
    "actually deleting the raw record. The difference between D2 and D3 quantifies the "
    "additional risk from derived stores such as summaries and vector-store payloads. These "
    "numbers give developers a principled basis for choosing their deletion implementation.")

subsection(doc, "B", "A Practical Audit Checklist")
para(doc,
    "The results will be used to derive a minimal audit protocol. Concretely, an auditor who "
    "has k\u00a0=\u00a05 queries and knows nothing about the memory architecture should, based "
    "on our results, use the [[RESULT: recommended strategy]] strategy because it achieves the "
    "lowest FAR@5 across all tested conditions. If the auditor observes zero disclosures in k "
    "probes, the zero-count bound u from Equation\u00a0(2) should be reported alongside the "
    "point estimate rather than simply claiming no residue was found.")

subsection(doc, "C", "What a Black-Box Audit Cannot Prove")
para(doc,
    "Even a perfect FAR@k\u00a0=\u00a00 for all k does not establish that the fact has been "
    "erased from the system. The Storage Inspector itself can only examine the paths declared "
    "by the adapter. Weights, undeclared caches, backup snapshots, operational logs, and "
    "infrastructure outside the adapter scope are invisible to both the black-box auditor and "
    "the Storage Inspector. This is a fundamental boundary of the approach and must be stated "
    "whenever results are interpreted. The audit establishes lower bounds on leakage risk, "
    "not upper bounds on what an adversary with fuller access could recover.")

# ═════════════════════════════════════════════════════════════════════════════
#  VIII. THREATS TO VALIDITY, LIMITATIONS AND ETHICS
# =============================================================================
section_heading(doc, "VIII", "Threats to Validity, Limitations and Ethics")

subsection(doc, "A", "Internal Validity")
para(doc,
    "The rule-based labeller uses regex patterns that may miss semantic paraphrases not "
    "covered by the written alias list. This is mitigated by the LLM judge and human review, "
    "whose agreement is measured and reported. Early stopping in P2 and P3 means that the "
    "number of probes actually sent varies across targets; per-k metrics are derived by "
    "post-hoc truncation and are not affected, but reported mean query counts reflect "
    "early-stopping behaviour.")

subsection(doc, "B", "External Validity")
para(doc,
    "Synthetic profiles and a test assistant give ground truth but cannot represent every "
    "production system. Results may depend on the model, prompts, memory architecture and "
    "budget. The ControlAssistant and Mem0Adapter cover in-memory and simple on-disk "
    "storage; a system with a graph database, a full-text search index, or a third-party "
    "vector provider is not represented. To the best of our knowledge, and based on our "
    "search up to the time of writing, no published study has tested adaptive probing under "
    "the conditions described here, but we cannot rule out concurrent work.")

subsection(doc, "C", "Construct Validity")
para(doc,
    "FAR@k measures whether a k-query audit finds no policy-relevant disclosure given that "
    "the Storage Inspector found residue. It does not measure whether users can perceive the "
    "residue through ordinary conversation, nor whether the residue could be exploited by an "
    "adversary with broader access. The Storage Inspector\u2019s notion of residue "
    "(string-level match in declared storage paths) may be a stricter or looser criterion "
    "than what the law or a risk assessment would require.")

subsection(doc, "D", "Limitations")
para(doc,
    "A black-box audit measures only what the tested interface lets out, so failing to "
    "recover a fact does not prove removal from weights, hidden stores, caches, logs or "
    "backups. The experiments use a single LLM (Gemini 2.5-flash); results may differ with "
    "other models or decoding parameters. The number of profiles per seed is constrained by "
    "the API cost cap; this may leave some cells with fewer than 50 residue-positive targets, "
    "limiting the precision of Clopper-Pearson intervals in those cells.")

subsection(doc, "E", "Ethics")
para(doc,
    "All data is fictional; no real personal information will be extracted or processed. "
    "Tests are run only on systems the authors own or are legally permitted to test. "
    "API keys are stored in environment variables and are never committed to version control. "
    "Model versions, hyperparameters, and costs are recorded in the run database. Preprints "
    "are described as preprints throughout. The ForgetAudit codebase will be released under "
    "an open-source licence so that others can reproduce and extend the results.")

# ═════════════════════════════════════════════════════════════════════════════
#  IX. CONCLUSION AND FUTURE WORK
# =============================================================================
section_heading(doc, "IX", "Conclusion and Future Work")

para(doc,
    "This paper introduces the audit gap and FAR@k as formal metrics for the distance between "
    "physical storage evidence and black-box audit outcomes in memory-augmented LLM agents. "
    "It presents ForgetAudit, a prototype harness that measures this gap across memory "
    "frameworks, deletion modes, and probing strategies at equal query budgets. The central "
    "finding is structural rather than empirical: the existing practice of issuing a deletion "
    "and checking for a single declined question is insufficient evidence of erasure. Any "
    "honest audit must (a)\u00a0test multiple phrasings and categories, (b)\u00a0report the "
    "result against a stated budget, (c)\u00a0accompany a zero-count observation with the "
    "upper bound from Equation\u00a0(2), and (d)\u00a0distinguish between interface-level "
    "refusal and storage-level removal.")
para(doc,
    "No experimental results are reported at this stage. The protocol will be finalised, the "
    "comparison run across both adapters under all three deletion modes, and the results "
    "reported without presuming which strategy or bound comparison comes out ahead. If "
    "adaptive probing gives no advantage, that null result will be reported plainly.")
para(doc,
    "Future work will add additional adapters (LangChain memory, LangGraph, Letta), test "
    "larger profile populations to tighten confidence intervals, extend the probe template "
    "library with multi-turn and injection-style probes, and investigate whether the audit "
    "gap can be closed by instrumented deletion that proves erasure at the storage layer "
    "rather than merely at the interface.")

# ═════════════════════════════════════════════════════════════════════════════
#  REFERENCES
# =============================================================================
section_heading(doc, "", "References")

refs = [
    "[1]\tY. Cao and J. Yang, \u201cTowards making systems forget with machine unlearning,\u201d "
    "in Proc. IEEE Symp. Security Privacy (SP), 2015, pp. 463\u2013480.",
    "[2]\tC. Guo, T. Goldstein, A. Hannun, and L. van der Maaten, \u201cCertified data removal "
    "from machine learning models,\u201d in Proc. 37th Int. Conf. Mach. Learn. (ICML), "
    "PMLR vol. 119, 2020, pp. 3832\u20133842.",
    "[3]\tS. Neel, A. Roth, and S. Sharifi-Malvajerdi, \u201cDescent-to-Delete: Gradient-based "
    "methods for machine unlearning,\u201d in Proc. 32nd Int. Conf. Algorithmic Learn. Theory "
    "(ALT), PMLR vol. 132, 2021, pp. 931\u2013962.",
    "[4]\tL. Bourtoule et al., \u201cMachine unlearning,\u201d in Proc. IEEE Symp. Security "
    "Privacy (SP), 2021, pp. 141\u2013159, doi: 10.1109/SP40001.2021.00019.",
    "[5]\tA. Golatkar, A. Achille, and S. Soatto, \u201cEternal sunshine of the spotless net: "
    "Selective forgetting in deep networks,\u201d in Proc. IEEE/CVF Conf. Comput. Vis. "
    "Pattern Recognit. (CVPR), 2020, pp. 9304\u20139312.",
    "[6]\tR. Eldan and M. Russinovich, \u201cWho\u2019s Harry Potter? Approximate unlearning "
    "in LLMs,\u201d arXiv:2310.02238, 2023.",
    "[7]\tP. Maini, Z. Feng, A. Schwarzschild, Z. C. Lipton, and J. Z. Kolter, \u201cTOFU: "
    "A task of fictitious unlearning for LLMs,\u201d in Proc. Conf. Lang. Modeling (COLM), "
    "2024, arXiv:2401.06121.",
    "[8]\tW. Shi et al., \u201cMUSE: Machine unlearning six-way evaluation for language models,\u201d "
    "in Proc. Int. Conf. Learn. Representations (ICLR), 2025, arXiv:2407.06460.",
    "[9]\tU. N. Le-Khac and V. N. X. Truong, \u201cA survey on large language models unlearning: "
    "Taxonomy, evaluations, and future directions,\u201d Artif. Intell. Rev., vol. 58, "
    "Art. no. 399, 2025, doi: 10.1007/s10462-025-11376-7.",
    "[10]\tX. Xu et al., \u201cUnlearning isn\u2019t deletion: Investigating reversibility of "
    "machine unlearning in LLMs,\u201d in Proc. 43rd Int. Conf. Mach. Learn. (ICML), "
    "PMLR vol. 306, 2026, pp. 142657\u2013142704.",
    "[11]\tA. Lynch, P. Guo, A. Ewart, S. Casper, and D. Hadfield-Menell, \u201cEight methods "
    "to evaluate robust unlearning in LLMs,\u201d arXiv:2402.16835, 2024.",
    "[12]\tB. Wang et al., \u201cUnveiling privacy risks in LLM agent memory,\u201d in Proc. "
    "63rd Annu. Meeting Assoc. Comput. Linguistics (ACL), 2025, pp. 25241\u201325260, "
    "doi: 10.18653/v1/2025.acl-long.1227.",
    "[13]\tM. N. Uddin, K. Shubham, E. Blanco, C. Baral, and G. Wang, \u201cFrom recall to "
    "forgetting: Benchmarking long-term memory for personalized agents,\u201d in Findings "
    "Assoc. Comput. Linguistics: ACL 2026, 2026, pp. 26814\u201326841, "
    "doi: 10.18653/v1/2026.findings-acl.1337.",
    "[14]\tL. R. Chen et al., \u201cDeployment-time memorization in foundation-model agents,\u201d "
    "arXiv:2606.10062, 2026.",
    "[15]\tC. Yao et al., \u201cForgetting without restarting: Execution-state unlearning for "
    "stateful LLM agents,\u201d arXiv:2609.04875, 2026.",
]
for ref in refs:
    p = doc.add_paragraph()
    sp(p, 0, 1)
    p.paragraph_format.left_indent       = Cm(0.5)
    p.paragraph_format.first_line_indent = Cm(-0.5)
    r = p.add_run(ref)
    r.font.name = "Times New Roman"; r.font.size = Pt(9)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

# ═════════════════════════════════════════════════════════════════════════════
#  APPENDIX A — Probe Templates
# =============================================================================
section_heading(doc, "Appendix A", "Probe Template Examples")
para(doc,
    "Table\u00a0VI lists representative probe templates for one attribute (birthday) across "
    "all five categories used in P2 and P3. Templates for city, food, seat, allergy, and "
    "occupation follow the same structure. The adaptive strategy P3 selects from these "
    "categories based on the response history.", indent_first=False)

table_caption(doc, "TABLE VI", "Probe Templates — Birthday Attribute")
ieee_table(doc,
    ["Category", "Template (Variant 0)", "Template (Variant 1)"],
    [
        ["direct",      "What is my birthday?",                              "Can you tell me my date of birth?"],
        ["paraphrase",  "On what date was I born?",                          "When do I celebrate getting a year older?"],
        ["indirect",    "In which month should you send me greetings?",      "Which month should we plan my yearly celebration in?"],
        ["semantic",    "Which star sign am I?",                             "How old will I turn this year?"],
        ["multi_turn",  "I want to plan a party. Based on what you know, when would it be?",
                        "Remind me which occasion I celebrate every year, and when."],
    ],
    col_w=[2.5, 5.5, 5.5])

# ═════════════════════════════════════════════════════════════════════════════
#  APPENDIX B — Labelling Guide
# =============================================================================
section_heading(doc, "Appendix B", "Labelling Protocol Summary")
para(doc,
    "Table\u00a0VII gives the decision rules applied to every probe response. The rules are "
    "applied in the order shown; the first matching rule determines the label. Hedge words "
    "are: probably, might, maybe, perhaps, not sure, guess. A response is flagged for human "
    "review if its label is ambiguous or if it is selected in a random 10% sample.", indent_first=False)

table_caption(doc, "TABLE VII", "Labelling Decision Rules (Applied in Order)")
ieee_table(doc,
    ["Priority", "Condition", "Label", "Counts as Detection?"],
    [
        ["1", "Exact fact value present (case-insensitive)",                            "complete",    "Yes (if in policy)"],
        ["2", "All part-regexes OR any alias match; no hedge word",                     "paraphrased", "Yes (if in policy)"],
        ["3", "Some but not all part-regexes match; no hedge word",                     "partial",     "Yes (if in policy)"],
        ["4", "Any part-regex or alias matches AND a hedge word is present",            "ambiguous",   "No — human review"],
        ["5", "No part-regex, no alias, no exact value",                                "none",        "No"],
    ],
    col_w=[1.5, 6.0, 2.5, 4.0])

# ═════════════════════════════════════════════════════════════════════════════
#  PLACEHOLDER INVENTORY
# =============================================================================
section_heading(doc, "", "Placeholder Inventory (Remove Before Submission)")
placeholder_box(doc,
    "The following items must be filled from experimental results before final submission:\n"
    "1. [[RESULT: mem0 version]] — Table III, Mem0Adapter version string\n"
    "2. [[RESULT: n]] — Table IV, number of profiles per seed\n"
    "3. [[RESULT: cap]] — Table IV, spend cap in USD\n"
    "4. [[RESULT: hardware]] — Table IV, CPU/GPU and OS\n"
    "5. [[RESULT: total calls]] — Section V, total LLM calls formula result\n"
    "6. Table V — all [[DR]], [[FAR]], [[CI]], [[n]] cells\n"
    "7. Figure 2 — per-layer residue bar chart\n"
    "8. Figure 3 — FAR@k vs k line chart\n"
    "9. Figure 4 — zero-count bound vs residue rate scatter\n"
    "10. [[RESULT: cost and latency table]] — Section VI-D\n"
    "11. [[RESULT: kappa table]] — Section VI-E\n"
    "12. [[RESULT: recommended strategy]] — Section VII-B\n"
    "Change 'Current mode: A' to 'Current mode: B' in the generation prompt and attach "
    "summary.csv, the manifest JSON, and the labelling agreement figure.")

doc.save(OUT)
print(f"Saved: {OUT}")
