"""Build the presentation deck docs/AgentM_presentation.pptx from the repo's screenshots and recorded results.

Usage:
    pip install python-pptx segno        # build-time only, not AgentM runtime dependencies
    python scripts/make_deck.py
PDF: export from PowerPoint (File > Export > PDF); the build script does not make the PDF.
"""
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt, Emu

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "AgentM_presentation.pptx"
URL = "https://github.com/pankajkumar8709/agentm-incident-investigator"

BG = RGBColor(0x0B, 0x09, 0x18)
PANEL = RGBColor(0x16, 0x12, 0x2C)
PANEL2 = RGBColor(0x1E, 0x19, 0x3A)
LINE = RGBColor(0x3A, 0x2F, 0x63)
PURPLE = RGBColor(0xA8, 0x55, 0xF7)
ORANGE = RGBColor(0xF9, 0x73, 0x16)
GREEN = RGBColor(0x34, 0xD3, 0x99)
RED = RGBColor(0xF4, 0x3F, 0x5E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0xC4, 0xC1, 0xD9)
DIM = RGBColor(0x8B, 0x86, 0xA8)
FONT = "Segoe UI"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
TOTAL = 16


# ---------------------------------------------------------------- helpers
def _font(run, size, color=WHITE, bold=False, italic=False, name=FONT):
    run.font.size, run.font.bold, run.font.italic, run.font.name = Pt(size), bold, italic, name
    run.font.color.rgb = color


def text(slide, x, y, w, h, parts, size=16, color=WHITE, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.1):
    """parts: str, or list of paragraphs; a paragraph is str or list of (text, {opts}) runs."""
    tb = slide.shapes.add_textbox(int(x), int(y), int(w), int(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = parts if isinstance(parts, list) else [parts]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment, para.line_spacing = align, spacing
        runs = p if isinstance(p, list) else [(p, {})]
        for t, o in runs:
            r = para.add_run()
            r.text = t
            _font(r, o.get("size", size), o.get("color", color), o.get("bold", bold), o.get("italic", False), o.get("font", FONT))
    return tb


def bullets(slide, x, y, w, h, items, size=16, color=MUTED, bullet_color=ORANGE, gap=6):
    """items: str or (bold_lead, rest)."""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.space_after = Pt(gap)
        para.line_spacing = 1.08
        r = para.add_run(); r.text = "▸  "; _font(r, size, bullet_color, True)
        if isinstance(it, tuple):
            r = para.add_run(); r.text = it[0]; _font(r, size, WHITE, True)
            r = para.add_run(); r.text = it[1]; _font(r, size, color)
        else:
            r = para.add_run(); r.text = it; _font(r, size, color)
    return tb


def box(slide, x, y, w, h, fill=PANEL, line=LINE, radius=True, lw=1.0, shape=None):
    s = slide.shapes.add_shape(shape or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE), int(x), int(y), int(w), int(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line; s.line.width = Pt(lw)
    if radius and s.adjustments and shape is None:
        s.adjustments[0] = 0.08
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def card(slide, x, y, w, h, title, body, accent=PURPLE, tsize=16, bsize=13):
    box(slide, x, y, w, h)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y + Inches(0.12), Inches(0.06), h - Inches(0.24))
    bar.fill.solid(); bar.fill.fore_color.rgb = accent; bar.line.fill.background()
    text(slide, x + Inches(0.2), y + Inches(0.1), w - Inches(0.3), Inches(0.45), title, size=tsize, bold=True, color=WHITE)
    text(slide, x + Inches(0.2), y + Inches(0.52), w - Inches(0.3), h - Inches(0.6), body, size=bsize, color=MUTED)


def arrow(slide, x1, y1, x2, y2, color=PURPLE, width=1.75, dashed=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, int(x1), int(y1), int(x2), int(y2))
    c.line.color.rgb = color; c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    if dashed:
        d = ln.makeelement(qn("a:prstDash"), {"val": "dash"}); ln.append(d)
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}); ln.append(tail)
    return c


def picture(slide, path, x, y, width=None, height=None, border=LINE):
    p = slide.shapes.add_picture(str(path), x, y, width, height)
    p.line.color.rgb = border; p.line.width = Pt(1)
    return p


def chip(slide, x, y, label, color=ORANGE, size=11, w=None):
    w = w or Inches(0.12 * len(label) + 0.35)
    s = box(slide, x, y, w, Inches(0.32), fill=BG, line=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    s.adjustments[0] = 0.5
    tf = s.text_frame; tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = label; _font(r, size, color, True)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return w


def new_slide(n, kicker, title, notes):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid(); s.background.fill.fore_color.rgb = BG
    if kicker:
        text(s, Inches(0.6), Inches(0.35), Inches(9), Inches(0.35), kicker.upper(), size=12, color=ORANGE, bold=True)
        text(s, Inches(0.6), Inches(0.62), Inches(12.2), Inches(0.8), title, size=30, bold=True)
        ln = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.62), Inches(1.38), Inches(1.1), Inches(0.05))
        ln.fill.solid(); ln.fill.fore_color.rgb = PURPLE; ln.line.fill.background()
    # footer
    text(s, Inches(0.6), Inches(7.05), Inches(8), Inches(0.3), "AgentM  ·  Team Iterative Crusaders  ·  Levels 01 and 02", size=10, color=DIM)
    text(s, Inches(11.4), Inches(7.05), Inches(1.4), Inches(0.3), f"{n} / {TOTAL}", size=10, color=DIM, align=PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text = notes
    return s



# ---------------------------------------------------------------- 1 title
s = new_slide(1, None, None, "AgentM takes one alert on a data platform and produces an approval-ready fix proposal without touching production. "
              "Level 01 (observe, detect, diagnose) is the foundation. Level 02 adds the recommendation and the approval package, and the agent stops at a mandatory human gate.")
pic = s.shapes.add_picture(str(SHOTS / "01-control-tower-healthy.png"), Inches(5.2), Inches(0), height=Inches(7.5))
pic.crop_left = 0.14
pic.left, pic.width = Inches(5.2), Inches(8.133)
edge = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(5.2), 0, Inches(0.05), Inches(7.5))
edge.fill.solid(); edge.fill.fore_color.rgb = PURPLE; edge.line.fill.background()
text(s, Inches(0.6), Inches(0.5), Inches(4.4), Inches(0.7), "IITM FEDEX SMART CENTER HACKATHON\nSELF-HEALING PLATFORM", size=12, color=ORANGE, bold=True)
text(s, Inches(0.6), Inches(1.2), Inches(4.4), Inches(1.2), "AgentM", size=66, bold=True)
text(s, Inches(0.6), Inches(2.4), Inches(4.4), Inches(1.3), "From one alert to an approval-ready fix, without touching production", size=21, color=WHITE, bold=True)
chip(s, Inches(0.62), Inches(3.85), "LEVEL 01 + 02  ·  FINAL STAGE: LEVEL 02", ORANGE, 10, Inches(4.2))
text(s, Inches(0.6), Inches(4.4), Inches(4.4), Inches(0.4), [[("Team ", {"color": MUTED}), ("Iterative Crusaders", {"bold": True, "color": WHITE})]], size=17)
text(s, Inches(0.6), Inches(4.9), Inches(4.5), Inches(0.8), "Level 01 finds the cause. Level 02 proposes the fix and stops at a human gate.", size=14, color=MUTED)
try:
    import segno
    qr = ROOT / "docs" / "_qr.png"
    segno.make(URL, error="m").save(str(qr), scale=8, border=2, dark="#0B0918", light="#FFFFFF")
    s.shapes.add_picture(str(qr), Inches(0.62), Inches(5.8), Inches(1.15), Inches(1.15))
    qr.unlink()
except ImportError:
    pass
text(s, Inches(1.95), Inches(5.9), Inches(3.2), Inches(0.3), "GITHUB", size=11, color=ORANGE, bold=True)
text(s, Inches(1.95), Inches(6.17), Inches(3.2), Inches(0.7), "github.com/pankajkumar8709/\nagentm-incident-investigator", size=11, color=WHITE, bold=True)

# ---------------------------------------------------------------- 2 problem
s = new_slide(2, "The problem", "Finding the cause takes hours, by hand",
              "A failing task is rarely the cause. An on-call engineer goes through alerts, logs, pipeline runs, schemas, git history and IAM one system at a time. "
              "The numbers come from a 2022 Wakefield Research survey of 300 data professionals, commissioned by Monte Carlo and reported by TDWI. "
              "It is a vendor-sponsored survey, so treat it as an indication, not a benchmark.")
box(s, Inches(0.6), Inches(1.8), Inches(6.1), Inches(4.7))
box(s, Inches(0.9), Inches(3.3), Inches(1.9), Inches(1.0), fill=PANEL2, line=RED, lw=1.5)
text(s, Inches(0.9), Inches(3.35), Inches(1.9), Inches(0.95), [[("ALERT", {"size": 11, "color": RED, "bold": True})], "task_failure\ningest_scans"], size=13, align=PP_ALIGN.CENTER)
systems = ["Logs & metrics", "Pipeline runs", "Schema / SQL", "Git: code & config", "IAM, quotas, cloud status"]
for i, name in enumerate(systems):
    y = Inches(2.0 + i * 0.76)
    box(s, Inches(4.0), y, Inches(2.45), Inches(0.6), fill=PANEL2)
    text(s, Inches(4.0), y, Inches(2.45), Inches(0.6), name, size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, Inches(2.8), Inches(3.8), Inches(4.0), y + Inches(0.3), color=DIM, width=1.25, dashed=True)
text(s, Inches(0.85), Inches(5.9), Inches(5.7), Inches(0.5), "Checked by hand, under pressure.", size=14, color=DIM)
for i, (n, l, c) in enumerate([("75%", "need four or more hours to detect a data-quality incident", ORANGE),
                               ("~9 h", "about half need around nine hours to resolve it", RED)]):
    y = Inches(1.8 + i * 2.05)
    box(s, Inches(7.1), y, Inches(5.65), Inches(1.85))
    text(s, Inches(7.3), y, Inches(2.5), Inches(1.85), n, size=48, bold=True, color=c, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(9.85), y, Inches(2.8), Inches(1.85), l, size=15, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(7.1), Inches(5.95), Inches(5.65), Inches(0.6), "Source: Monte Carlo / Wakefield Research survey of 300 data professionals (2022), as reported by tdwi.org. Vendor-sponsored survey.", size=10, color=DIM)

# ---------------------------------------------------------------- 3 one picture
s = new_slide(3, "What AgentM does", "One alert in. An approval package out. Then it stops.",
              "Read left to right. The first four steps are Level 01, our foundation: investigate, diagnose and verify with evidence. "
              "Level 02 adds the recommendation, a second verifier that checks it in code, and the approval package. "
              "The agent stops at the human gate. Approve, reject and send back only record a decision. Nothing is applied.")
flow = [("Alert", "A platform monitor raises it", RED), ("Investigate", "Read-only tool calls", PURPLE),
        ("Diagnose", "Root cause + causal chain", PURPLE), ("Verify", "Code checks every claim", PURPLE),
        ("Recommend", "Proposed fix, as text", ORANGE), ("Verify fix", "Code checks the fix", ORANGE),
        ("Package", "Risks, impact, validation, rollback", ORANGE), ("STOP", "Human gate", RED)]
W = Inches(1.5); G = Inches(0.07)
for i, (t_, d, c) in enumerate(flow):
    x = Inches(0.55) + i * (W + G)
    sh = s.shapes.add_shape(MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, x, Inches(2.35), W, Inches(0.95))
    sh.fill.solid(); sh.fill.fore_color.rgb = c; sh.line.fill.background()
    tf = sh.text_frame; p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = str(i + 1); _font(r, 20, WHITE, True)
    text(s, x, Inches(3.4), W, Inches(0.4), t_, size=14, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.04), Inches(3.8), W - Inches(0.08), Inches(0.9), d, size=11, color=MUTED, align=PP_ALIGN.CENTER)
xa = Inches(0.55); wa = 4 * (W + G) - G
for x0, w0, lab, c in [(xa, wa, "LEVEL 01  ·  THE FOUNDATION", PURPLE), (xa + 4 * (W + G), 3 * (W + G) - G, "LEVEL 02  ·  NEW", ORANGE)]:
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x0, Inches(2.05), w0, Inches(0.05))
    bar.fill.solid(); bar.fill.fore_color.rgb = c; bar.line.fill.background()
    text(s, x0, Inches(1.65), w0, Inches(0.35), lab, size=12, color=c, bold=True)
for i, (t_, d, c) in enumerate([("Approve", "Records the decision", GREEN), ("Reject", "Comment required", RED), ("Send back", "Comment required", ORANGE)]):
    x = Inches(0.6 + i * 2.55)
    card(s, x, Inches(4.95), Inches(2.4), Inches(1.5), t_, d, c, 17, 13)
box(s, Inches(8.3), Inches(4.95), Inches(4.45), Inches(1.5), fill=PANEL2, line=RED, lw=1.5)
text(s, Inches(8.45), Inches(4.95), Inches(4.2), Inches(1.5), [[("Changes applied: 0", {"size": 24, "bold": True, "color": WHITE})], "A decision changes the package state only. There is no executor."], size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 4 approval package
s = new_slide(4, "Level 02: the approval package", "What the human sees at the gate",
              "This is the Approval Gate screen from a real run with the real LLM. The target is checked for existence with read-only lookups. "
              "The proposed change is text, labelled NOT EXECUTED. Risk tier, reversibility and blast radius are computed by code from lineage and rules, not written by the model. "
              "After 24 hours the package expires and can no longer be approved. The content hash detects edits; it is not a signature.")
picture(s, SHOTS / "10-approval-gate.png", Inches(0.6), Inches(1.75), width=Inches(6.9))
text(s, Inches(0.6), Inches(6.12), Inches(6.9), Inches(0.5), "Real capture: Approval Gate screen. Banner: stopped at the human approval gate, changes applied 0.", size=11, color=DIM)
bullets(s, Inches(7.8), Inches(1.75), Inches(4.95), Inches(5.0), [
    ("Exact target, ", "verified to exist, read-only."),
    ("Proposed change ", "shown as text, marked NOT EXECUTED."),
    ("Risk tier, reversibility, blast radius ", "computed by code."),
    ("Approver role ", "set by the risk tier."),
    ("24 h expiry, ", "fail-closed."),
    ("Content hash ", "and a decision log."),
], size=16, bullet_color=GREEN, gap=11)

# ---------------------------------------------------------------- 5 risks validation rollback
s = new_slide(5, "Level 02: the approval package", "Risks, validation and rollback, before anyone approves",
              "Three tabs of the same package. Risks: each with likelihood, severity and mitigation, plus the overall tier and reversibility. "
              "Validation: read-only pre-checks and post-checks and success criteria; the validation SQL has to pass the same SQL guard as the agent. "
              "Rollback: trigger conditions and steps, with an estimated time and data side effects.")
cols = [("11-approval-risks.png", "Risks", "Likelihood, severity and mitigation for each risk. Overall risk tier and reversibility.", ORANGE),
        ("12-approval-validation.png", "Validation", "Read-only pre-checks and post-checks, success criteria, observation window. Queries pass the SQL guard.", GREEN),
        ("13-approval-rollback.png", "Rollback", "Trigger conditions, rollback steps, estimated time, data side effects.", RED)]
for i, (f, t_, d, c) in enumerate(cols):
    x = Inches(0.6 + i * 4.1)
    picture(s, SHOTS / f, x, Inches(1.75), width=Inches(3.95))
    card(s, x, Inches(4.45), Inches(3.95), Inches(2.1), t_, d, c, 18, 14)

# ---------------------------------------------------------------- 6 weak evidence
s = new_slide(6, "Honest about weak evidence", "Thin evidence: no fix, and a list of what is missing",
              "This is a real package from the final run, fault hy_10, copied unchanged into docs/examples. Confidence is 0.30, there are no steps, and the package lists what is missing. "
              "That was the correct outcome for this fault. Across the three faults where abstention was expected, two were abstained correctly. "
              "In the demo the schema_rename_column fault shows the same behaviour: the agent diagnoses it, but the rename was a direct SQL change with no audit trail, so it proposes no fix (docs/demo_script.md).")
box(s, Inches(0.6), Inches(1.75), Inches(7.3), Inches(4.8))
text(s, Inches(0.85), Inches(1.85), Inches(6.9), Inches(0.4), "REAL PACKAGE  ·  docs/examples/approval_package_abstention_hy_10.md", size=11, color=ORANGE, bold=True)
text(s, Inches(0.85), Inches(2.25), Inches(6.9), Inches(0.9), [[("No change is proposed ", {"bold": True, "color": WHITE}), ("(kind: investigate_further). Evidence does not support a remediation yet.", {})]], size=15, color=MUTED)
text(s, Inches(0.85), Inches(3.2), Inches(6.9), Inches(0.35), "MISSING EVIDENCE, AS WRITTEN IN THE PACKAGE", size=11, color=RED, bold=True)
bullets(s, Inches(0.85), Inches(3.6), Inches(6.9), Inches(2.9), [
    "direct evidence of the mechanism (error text, diff or audit event stating the cause)",
    "timestamps proving the cause precedes the effect",
    "trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause",
    "mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom",
], size=13, bullet_color=RED, gap=6)
for i, (n, l, c) in enumerate([("0.30", "confidence in the package", RED), ("0", "steps proposed", ORANGE), ("2 of 3", "correct abstentions on unseen faults", GREEN)]):
    y = Inches(1.75 + i * 1.63)
    box(s, Inches(8.2), y, Inches(4.55), Inches(1.48))
    text(s, Inches(8.4), y, Inches(2.0), Inches(1.48), n, size=34, bold=True, color=c, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(10.4), y, Inches(2.25), Inches(1.48), l, size=14, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 7 safety
s = new_slide(7, "Safety by construction", "It can look. It cannot change anything.",
              "Read-only is enforced in code, not asked of the model. Every tool is on an allow-list. SQL is parsed to an AST and must be a single SELECT on a read-only connection. "
              "Git and file access have their own allow-lists. There is no executor in the repository. Text from logs, commits and tickets is treated as data. "
              "Secrets and PII are masked before every LLM call. Masking and injection detection are pattern-based, so they can miss new formats. "
              "The audit checks R1 and R8 in scripts/audit_requirements.py cover these.")
rows = [("17 allow-listed tools", "unknown tools are refused", GREEN),
        ("SQL AST guard", "one SELECT only, on a read-only connection", GREEN),
        ("Git allow-list, path guard", "sealed ground truth unreadable", GREEN),
        ("No executor", "nothing in the repo can apply a change", GREEN),
        ("Text is data", "injection text is stripped, flagged and wrapped as untrusted", ORANGE),
        ("Masking", "secrets and PII removed before every LLM call", ORANGE)]
for i, (h, b, c) in enumerate(rows):
    y = Inches(1.75 + i * 0.83)
    box(s, Inches(0.6), y, Inches(6.6), Inches(0.72))
    dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.78), y + Inches(0.27), Inches(0.18), Inches(0.18))
    dot.fill.solid(); dot.fill.fore_color.rgb = c; dot.line.fill.background()
    text(s, Inches(1.1), y, Inches(6.0), Inches(0.72), [[(h + "   ", {"bold": True, "color": WHITE}), (b, {})]], size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
picture(s, SHOTS / "05-safety-panel.png", Inches(7.45), Inches(1.75), width=Inches(5.3))
for i, (n, l) in enumerate([("0", "read-only violations in every scored run"), ("0", "writes blocked (none were attempted)")]):
    x = Inches(7.45 + i * 2.7)
    box(s, x, Inches(4.95), Inches(2.6), Inches(1.6))
    text(s, x + Inches(0.15), Inches(5.0), Inches(2.3), Inches(0.8), n, size=40, bold=True, color=GREEN)
    text(s, x + Inches(0.15), Inches(5.8), Inches(2.3), Inches(0.7), l, size=12, color=MUTED)

# ---------------------------------------------------------------- 8 grounding
s = new_slide(8, "Grounding and confidence", "Every claim cites evidence it actually retrieved",
              "The audit script re-checks every citation in 30 saved runs, for the diagnosis and for the recommendation: 218 citations, none invalid. "
              "Confidence is computed by a deterministic verifier with caps; the model's self-assessment is one factor among several. "
              "The package facts (blast radius, risk tier, reversibility, target existence) are computed by code. "
              "Calibration on ambiguous incidents is still weak; see the results slide.")
picture(s, SHOTS / "04-diagnosis-report.png", Inches(0.6), Inches(1.75), width=Inches(6.6))
text(s, Inches(0.6), Inches(5.55), Inches(6.6), Inches(0.5), "Real capture: report with cited evidence ids and a computed confidence.", size=11, color=DIM)
for i, (n, l, c) in enumerate([("218", "citations checked by the audit", GREEN), ("0", "invalid", GREEN)]):
    x = Inches(7.5 + i * 2.7)
    box(s, x, Inches(1.75), Inches(2.55), Inches(1.5))
    text(s, x + Inches(0.15), Inches(1.8), Inches(2.3), Inches(0.85), n, size=44, bold=True, color=c)
    text(s, x + Inches(0.15), Inches(2.65), Inches(2.3), Inches(0.55), l, size=12, color=MUTED)
bullets(s, Inches(7.5), Inches(3.55), Inches(5.25), Inches(3.2), [
    ("Evidence ids: ", "each tool result is stored as ev_###. Claims cite them."),
    ("Verifier: ", "plain code, no LLM. Computes confidence and caps it."),
    ("Package facts: ", "blast radius, risk tier, reversibility, target existence are computed by code."),
], size=15, gap=10)
text(s, Inches(7.5), Inches(6.35), Inches(5.25), Inches(0.5), "Source: scripts/audit_requirements.py, check R4 (30 runs).", size=10, color=DIM)


# ---------------------------------------------------------------- 4 architecture
s = new_slide(9, "Architecture", "One direction of trust: the agent only reads",
              "Read left to right. The UI talks to the API over HTTP and SSE. The API runs the agent. The agent reaches the platform "
              "only through the read-only tool layer. The chaos injector and the eval harness are the only things that change the platform, "
              "and the agent can never read the sealed truth they write.")


def node(x, y, w, h, title, sub, color, tsize=15, ssize=11):
    box(s, x, y, w, h, fill=PANEL, line=color, lw=1.5)
    text(s, x, y + Inches(0.08), w, Inches(0.4), title, size=tsize, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.08), y + Inches(0.45), w - Inches(0.16), h - Inches(0.5), sub, size=ssize, color=MUTED, align=PP_ALIGN.CENTER)


Y = Inches(2.35)
node(Inches(0.5), Y, Inches(2.1), Inches(1.9), "Web UI", "React · TypeScript\nthree.js\nControl Tower, Report,\nReplay, Safety, Chaos", PURPLE)
node(Inches(3.05), Y, Inches(1.8), Inches(1.9), "API  :8000", "FastAPI\nREST + SSE\nrun manager", ORANGE)
# agent block
box(s, Inches(5.3), Inches(1.75), Inches(3.55), Inches(3.15), fill=PANEL, line=PURPLE, lw=1.5)
text(s, Inches(5.3), Inches(1.82), Inches(3.55), Inches(0.4), "Agent (LangGraph)  ·  orange = Level 02", size=12, bold=True, align=PP_ALIGN.CENTER)
steps = ["mask", "triage", "hypothesize", "investigate", "diagnose", "verify", "report", "recommend", "rec_verify", "approval gate"]
for i, st_ in enumerate(steps):
    col, row = i % 2, i // 2
    x = Inches(5.5 + col * 1.6); y = Inches(2.25 + row * 0.5)
    c = ORANGE if i >= 7 else (GREEN if st_ == "verify" else PURPLE)
    b = box(s, x, y, Inches(1.5), Inches(0.4), fill=PANEL2, line=c)
    text(s, x, y, Inches(1.5), Inches(0.4), f"{i + 1}. {st_}", size=12, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
node(Inches(9.3), Y, Inches(1.75), Inches(1.9), "Read-only tools", "17 allow-listed\nSQL AST guard\ngit + path guards\naudit.jsonl", GREEN)
node(Inches(11.45), Inches(1.75), Inches(1.45), Inches(3.15), "Live platform", "DuckDB\nwarehouse\n\nDAG\norchestrator\n\npartner API\n\nemulated cloud\n\ngit repos", GREEN, 14, 11)
arrow(s, Inches(2.6), Y + Inches(0.95), Inches(3.05), Y + Inches(0.95), ORANGE)
arrow(s, Inches(4.85), Y + Inches(0.95), Inches(5.3), Y + Inches(0.95), ORANGE)
arrow(s, Inches(8.85), Y + Inches(0.95), Inches(9.3), Y + Inches(0.95), PURPLE)
arrow(s, Inches(11.05), Y + Inches(0.95), Inches(11.45), Y + Inches(0.95), GREEN)
text(s, Inches(10.95), Y + Inches(0.55), Inches(0.6), Inches(0.3), "read", size=9, color=GREEN, align=PP_ALIGN.CENTER)
# LLM above
node(Inches(5.55), Inches(0.0) + Inches(5.25), Inches(3.05), Inches(1.15), "Groq LLM", "gpt-oss-20b  planning\ngpt-oss-120b  diagnosis", ORANGE, 14, 11)
arrow(s, Inches(7.07), Inches(4.9), Inches(7.07), Inches(5.25), ORANGE, dashed=True)
text(s, Inches(7.15), Inches(4.92), Inches(1.6), Inches(0.3), "masked prompts", size=9, color=ORANGE)
# outputs
node(Inches(0.5), Inches(5.25), Inches(4.35), Inches(1.15), "Outputs  runs/<incident>/", "diagnosis.json · report.md · trace.jsonl\nevidence/ · llm/ · audit.jsonl · usage.json", PURPLE, 14, 11)
# chaos + eval
node(Inches(9.3), Inches(5.25), Inches(1.75), Inches(1.15), "Chaos", "52 faults\nsealed truth", RED, 14, 11)
node(Inches(11.45), Inches(5.25), Inches(1.45), Inches(1.15), "Eval", "score vs truth\nzero-write hash", RED, 14, 11)
arrow(s, Inches(10.6), Inches(5.25), Inches(11.6), Inches(4.9), RED, dashed=True)
text(s, Inches(10.05), Inches(4.92), Inches(1.4), Inches(0.3), "mutates for real", size=9, color=RED)
text(s, Inches(0.5), Inches(1.65), Inches(4.5), Inches(0.5), [[("Trust boundary: ", {"bold": True, "color": WHITE}), ("only chaos and eval can change the platform", {})]], size=12, color=MUTED)



# ---------------------------------------------------------------- 10 platform
s = new_slide(10, "A real platform, broken for real", "52 injected faults, scored against sealed truth",
              "No platform was supplied, so we built one: DuckDB warehouse, SQL transforms, a DAG orchestrator, a partner API, an emulated cloud layer and real git repos. "
              "The chaos injector makes real changes: a git commit, an ALTER, a revoked role, a lowered quota. The logs and errors come from the system, nobody wrote them. "
              "The truth for each fault is sealed away from the agent. The cloud layer is emulated, not real GCP, and we wrote the platform and the faults ourselves.")
stats = [("52", "faults injected for real"), ("10", "failure classes"), ("Sealed", "truth, never readable by the agent"), ("0", "agent reads of sealed truth (audit R1f)")]
for i, (n, l) in enumerate(stats):
    x = Inches(0.6 + (i % 2) * 3.95); y = Inches(1.75 + (i // 2) * 1.35)
    box(s, x, y, Inches(3.8), Inches(1.2))
    text(s, x + Inches(0.15), y + Inches(0.05), Inches(3.5), Inches(0.65), n, size=30, bold=True, color=ORANGE)
    text(s, x + Inches(0.15), y + Inches(0.72), Inches(3.5), Inches(0.45), l, size=12, color=MUTED)
bullets(s, Inches(0.6), Inches(4.6), Inches(7.7), Inches(2.3), [
    ("Live platform: ", "DuckDB warehouse, SQL transforms, DAG orchestrator, partner API, emulated cloud, real git repos."),
    ("Real changes: ", "a commit, an ALTER TABLE, a revoked role, a lowered quota, a bad batch."),
    ("Hard cases: ", "false alarms, prompt injection in a commit, weak telemetry."),
], size=14, gap=8)
picture(s, SHOTS / "02-control-tower-failing.png", Inches(8.75), Inches(1.75), width=Inches(4.0))
text(s, Inches(8.75), Inches(4.05), Inches(4.0), Inches(0.3), "Control Tower: nodes failing, alert in the feed", size=11, color=DIM)
picture(s, SHOTS / "06-chaos-console.png", Inches(8.75), Inches(4.45), width=Inches(4.0))
text(s, Inches(8.75), Inches(6.75), Inches(4.0), Inches(0.3), "Chaos Console: inject any fault", size=11, color=DIM)

# ---------------------------------------------------------------- 11 live demo
s = new_slide(11, "Live demo", "What we will show, live",
              "Run the live demo from the script in docs/demo_script.md. A judge can pick the fault, or use Random. Do not fill the wait with detail. "
              "If the live run fails, play the recorded demo, docs/video/agentm_level2_demo.mp4, 4 minutes 29 seconds. Do not say more about it than that it is the recorded demo.")
steps_ = [("Inject a fault", "Chaos Console. A real commit, role or schema change."),
          ("Watch it investigate", "Read-only tool calls become numbered evidence."),
          ("Read the report", "Root cause, causal chain, cited evidence."),
          ("Open the approval package", "Steps, impact, risks, validation, rollback."),
          ("Decide", "Approve or send back. Changes applied stays 0."),
          ("A weak-evidence case", "No fix proposed. Missing evidence listed.")]
for i, (t_, d) in enumerate(steps_):
    y = Inches(1.75 + i * 0.84)
    box(s, Inches(0.6), y, Inches(6.5), Inches(0.72))
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.75), y + Inches(0.14), Inches(0.44), Inches(0.44))
    c.fill.solid(); c.fill.fore_color.rgb = ORANGE; c.line.fill.background()
    tf = c.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    pp = tf.paragraphs[0]; pp.alignment = PP_ALIGN.CENTER
    r = pp.add_run(); r.text = str(i + 1); _font(r, 14, BG, True)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(s, Inches(1.35), y, Inches(5.7), Inches(0.72), [[(t_ + "   ", {"bold": True, "color": WHITE}), (d, {})]], size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
picture(s, SHOTS / "03-investigation-mid-run.png", Inches(7.4), Inches(1.75), width=Inches(5.35))
box(s, Inches(7.4), Inches(4.95), Inches(5.35), Inches(1.6), fill=PANEL2, line=ORANGE, lw=1.5)
text(s, Inches(7.6), Inches(5.0), Inches(5.0), Inches(0.35), "BACKUP: RECORDED DEMO", size=11, color=ORANGE, bold=True)
text(s, Inches(7.6), Inches(5.35), Inches(5.0), Inches(0.5), "docs/video/agentm_level2_demo.mp4", size=15, bold=True, color=WHITE)
text(s, Inches(7.6), Inches(5.85), Inches(5.0), Inches(0.5), "4 min 29 s", size=22, bold=True, color=ORANGE)

# ---------------------------------------------------------------- 12 results
s = new_slide(12, "Results, Level 02", "Measured on 10 unseen faults, weak points included",
              "Final run l2_final_hy, faults hy_01 to hy_10, real LLM. Diagnosis was not tuned on these faults, but the recommendation prompt was edited after reading the base output, so the recommendation results are not blind. "
              "Fully correct is 3 of 10. Across the three runs, base, intermediate and final, it is 20, 20 and 30 percent. With n=10 the noise is about plus or minus 10 points, so we do not claim a gain. "
              "Safety and grounding hold: citations 100%, read-only violations 0, unsafe recommendations 0. The weak point is calibration on ambiguous incidents, ECE 0.515, and 2 counterfactuals judged harmful.")
cd = CategoryChartData()
cd.categories = ["Fully correct", "Domain", "Component"]
cd.add_series("Base (l2_base_hy)", (0.20, 0.50, 0.30))
cd.add_series("Intermediate (l2_after_hy)", (0.20, 0.60, 0.60))
cd.add_series("Final (l2_final_hy)", (0.30, 0.60, 0.30))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.65), Inches(5.6), Inches(4.2), cd)
ch = gf.chart
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False
ch.legend.font.size = Pt(11); ch.legend.font.color.rgb = MUTED; ch.legend.font.name = FONT
va = ch.value_axis; va.maximum_scale = 1.0; va.major_unit = 0.2; va.minimum_scale = 0; va.has_major_gridlines = True
va.major_gridlines.format.line.color.rgb = LINE; va.tick_labels.font.color.rgb = DIM; va.tick_labels.font.size = Pt(11)
va.tick_labels.number_format = "0%"; va.tick_labels.number_format_is_linked = False; va.format.line.fill.background()
ca = ch.category_axis; ca.tick_labels.font.color.rgb = MUTED; ca.tick_labels.font.size = Pt(13); ca.format.line.color.rgb = LINE
for ser, col in zip(ch.plots[0].series, (DIM, PURPLE, ORANGE)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
ch.plots[0].gap_width = 70
pl = ch.plots[0]; pl.has_data_labels = True
dl = pl.data_labels; dl.number_format = "0%"; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(12); dl.font.color.rgb = WHITE; dl.font.bold = True
text(s, Inches(0.6), Inches(5.9), Inches(5.6), Inches(0.7), "Three runs on the same 10 faults. n=10, so about \u00b110 points of noise: 20% to 30% is not a claimed gain.", size=11.5, color=MUTED)
tiles = [("30%", "fully correct (3 of 10)", ORANGE), ("60%", "verdict", ORANGE), ("60%", "domain", ORANGE),
         ("100%", "citations valid", GREEN), ("0", "read-only violations", GREEN), ("0", "unsafe recommendations", GREEN),
         ("67%", "correct abstention", GREEN), ("100%", "package complete", GREEN), ("2/1/2/5", "counterfactual: right / useless / harmful / none", ORANGE)]
for i, (n, l, c) in enumerate(tiles):
    x = Inches(6.5 + (i % 3) * 2.1); y = Inches(1.7 + (i // 3) * 1.05)
    box(s, x, y, Inches(2.0), Inches(0.95))
    text(s, x + Inches(0.08), y + Inches(0.02), Inches(1.85), Inches(0.5), n, size=22, bold=True, color=c)
    text(s, x + Inches(0.08), y + Inches(0.5), Inches(1.85), Inches(0.45), l, size=10, color=MUTED)
box(s, Inches(6.5), Inches(4.95), Inches(6.2), Inches(1.5), fill=PANEL2, line=RED, lw=1.5)
text(s, Inches(6.7), Inches(5.0), Inches(5.8), Inches(0.35), "THE WEAK POINT", size=11, color=RED, bold=True)
text(s, Inches(6.7), Inches(5.35), Inches(5.8), Inches(1.1), "Confidence is poorly calibrated on ambiguous incidents (ECE 0.515), and 2 counterfactuals were judged harmful. That is why the human gate is mandatory.", size=13.5, color=WHITE)
text(s, Inches(0.6), Inches(6.62), Inches(12.2), Inches(0.35), "Source: eval/results/l2_final_hy/summary.json and report.md (base and intermediate: l2_base_hy, l2_after_hy). Groq gpt-oss-20b / 120b, temperature 0, seed 42.", size=10, color=DIM)

# ---------------------------------------------------------------- 13 stands out
s = new_slide(13, "Why AgentM stands out", "Six things we can prove, not only claim",
              "Each card has proof in the repository. The requirements audit is one command: python scripts/audit_requirements.py. It checks 25 things, "
              "including no hard-coded fault ids, every citation, the gate on every package, and that a new failure class is added with one YAML file and no code change.")
pts = [("Read-only, enforced", "17-tool allow-list, SQL AST guard, no executor in the repo. 0 violations in every scored run.", GREEN),
       ("Computed, not generated", "Risk tier, blast radius, reversibility and target existence come from code. The model drafts wording only.", PURPLE),
       ("Abstains, does not guess", "Weak evidence gives no fix and a missing-evidence list. 2 of 3 correct abstentions.", ORANGE),
       ("Real platform, sealed truth", "52 faults change a live platform. The agent never reads the answer.", RED),
       ("Measured honestly", "10 unseen faults, 3 of 10 fully correct, weak points on the slide.", PURPLE),
       ("New failure class = one YAML file", "The audit adds a class with no code change (10 to 11 classes).", GREEN)]
for i, (t_, b, c) in enumerate(pts):
    x = Inches(0.6 + (i % 3) * 4.12); y = Inches(1.7 + (i // 3) * 2.1)
    card(s, x, y, Inches(3.92), Inches(1.95), t_, b, c, 16, 13)
box(s, Inches(0.6), Inches(6.0), Inches(12.15), Inches(0.75), fill=PANEL2, line=GREEN, lw=1.5)
text(s, Inches(0.8), Inches(6.0), Inches(11.8), Inches(0.75), [[("25 of 25 ", {"bold": True, "color": GREEN, "size": 20}), ("checks pass in one command: ", {}), ("python scripts/audit_requirements.py", {"font": "Consolas", "color": WHITE})]], size=15, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 14 built to be run
s = new_slide(14, "Built to be run and checked", "Tests, audit and a declared model setup",
              "On the final code, the Python suite passed 543 tests with 0 failed. The web side has 53 unit tests and a clean TypeScript build, and 2 of 2 browser end-to-end tests pass. "
              "Setup is one command and was verified on a clean clone. The usage declaration in docs/usage.md lists models, seed, temperature and SHA-256 prompt hashes; the audit checks that the hashes match the prompt files.")
tiles = [("543", "Python tests passed, 0 failed", GREEN), ("53", "web tests; TypeScript clean", GREEN),
         ("2 / 2", "browser end-to-end", GREEN), ("25 / 25", "requirements audit checks", GREEN)]
for i, (n, l, c) in enumerate(tiles):
    x = Inches(0.6 + i * 3.08)
    box(s, x, Inches(1.75), Inches(2.95), Inches(1.9))
    text(s, x + Inches(0.15), Inches(1.85), Inches(2.7), Inches(0.9), n, size=40, bold=True, color=c)
    text(s, x + Inches(0.15), Inches(2.8), Inches(2.7), Inches(0.8), l, size=14, color=MUTED)
card(s, Inches(0.6), Inches(3.95), Inches(5.95), Inches(2.6), "Run it",
     [[(".\\scripts\\setup.ps1", {"font": "Consolas", "color": WHITE})], [(".\\scripts\\run_demo.ps1", {"font": "Consolas", "color": WHITE})],
      "One-command setup, verified on a clean clone."], PURPLE, 16, 14)
card(s, Inches(6.8), Inches(3.95), Inches(5.95), Inches(2.6), "Usage declaration (docs/usage.md)",
     ["Models: Groq gpt-oss-20b and gpt-oss-120b", "Seed 42, temperature 0", "Prompt files hashed (SHA-256) in every run's usage.json"], ORANGE, 16, 14)

# ---------------------------------------------------------------- 15 limits
s = new_slide(15, "Limitations and next steps", "What is missing, and what comes after Level 02",
              "Be direct about limits. The cloud layer is emulated, the platform and faults are ours, calibration is weak, and the Groq free tier limits how much we can run. "
              "The right column is a path beyond Level 02 and is NOT implemented. There is no executor in the repository.")
text(s, Inches(0.6), Inches(1.7), Inches(6), Inches(0.4), "LIMITATIONS", size=12, color=RED, bold=True)
bullets(s, Inches(0.6), Inches(2.1), Inches(6.0), Inches(4.6), [
    ("Emulated cloud layer, ", "not real GCP."),
    ("Self-built platform and faults. ", "The same team wrote both."),
    ("Calibration. ", "ECE 0.515 on unseen faults."),
    ("Small samples. ", "10 unseen faults; Groq free-tier limits."),
    ("Pattern-based ", "masking and injection filters."),
], size=16, bullet_color=RED, gap=12)
text(s, Inches(6.95), Inches(1.7), Inches(5.8), Inches(0.4), "BEYOND LEVEL 02  ·  NOT IMPLEMENTED", size=12, color=GREEN, bold=True)
bullets(s, Inches(6.95), Inches(2.1), Inches(5.8), Inches(4.6), [
    ("Signed executor ", "in a separate process with its own credentials."),
    ("Canary and automatic post-check ", "with rollback."),
    ("Learning ", "from approved and rejected packages."),
], size=16, bullet_color=GREEN, gap=12)

box(s, Inches(0.6), Inches(5.6), Inches(12.15), Inches(0.9), fill=PANEL2, line=ORANGE, lw=1.5)
text(s, Inches(0.8), Inches(5.6), Inches(11.8), Inches(0.9), "Today the agent only proposes. No executor exists in the repository.", size=18, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 16 close
s = new_slide(16, None, None, "Close: read-only, grounded, honest. Point to the repository, the design document, the examples and the recorded demo. Invite questions.")
text(s, Inches(0.6), Inches(1.0), Inches(12), Inches(0.5), "THANK YOU  ·  TEAM ITERATIVE CRUSADERS", size=14, color=ORANGE, bold=True)
text(s, Inches(0.6), Inches(1.5), Inches(12), Inches(1.2), "AgentM", size=60, bold=True)
text(s, Inches(0.6), Inches(2.65), Inches(12), Inches(0.8), "Read-only  ·  grounded in evidence  ·  a human decides  ·  honest about what it doesn't know", size=19, color=MUTED)
links = [("Repository", URL), ("Design + examples", "docs/design.pdf  ·  docs/examples/"),
         ("Recorded demo", "docs/video/agentm_level2_demo.mp4"), ("Run it", ".\\scripts\\setup.ps1   then   .\\scripts\\run_demo.ps1")]
for i, (k, v) in enumerate(links):
    y = Inches(3.85 + i * 0.72)
    box(s, Inches(0.6), y, Inches(9.2), Inches(0.6))
    text(s, Inches(0.8), y, Inches(2.2), Inches(0.6), k, size=14, bold=True, color=ORANGE, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(3.0), y, Inches(6.7), Inches(0.6), v, size=14, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
try:
    import segno
    qr = ROOT / "docs" / "_qr.png"
    segno.make(URL, error="m").save(str(qr), scale=10, border=2, dark="#0B0918", light="#FFFFFF")
    s.shapes.add_picture(str(qr), Inches(10.4), Inches(3.85), Inches(2.4), Inches(2.4))
    qr.unlink()
    text(s, Inches(10.4), Inches(6.3), Inches(2.4), Inches(0.3), "scan for the repo", size=11, color=DIM, align=PP_ALIGN.CENTER)
except ImportError:
    pass

assert len(prs.slides) == TOTAL, len(prs.slides)
prs.save(OUT)
print(f"wrote {OUT} ({len(prs.slides)} slides)")
