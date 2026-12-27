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
TOTAL = 17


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
s = new_slide(1, None, None, "One-sentence pitch: give AgentM an alert, and it tells you what broke, why, how sure it is, "
              "and shows its evidence, without ever being able to change anything. Level 01: Observe, Detect, Diagnose. Level 02: it then proposes a fix as an approval package and stops at a mandatory human gate.")
pic = s.shapes.add_picture(str(SHOTS / "01-control-tower-healthy.png"), Inches(5.2), Inches(0), height=Inches(7.5))
pic.crop_left = 0.14
pic.left, pic.width = Inches(5.2), Inches(8.133)
edge = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(5.2), 0, Inches(0.05), Inches(7.5))
edge.fill.solid(); edge.fill.fore_color.rgb = PURPLE; edge.line.fill.background()
text(s, Inches(0.6), Inches(0.55), Inches(4.4), Inches(0.7), "IITM FEDEX SMART CENTER HACKATHON\nSELF-HEALING PLATFORM", size=12, color=ORANGE, bold=True)
text(s, Inches(0.6), Inches(1.3), Inches(4.4), Inches(1.2), "AgentM", size=66, bold=True)
text(s, Inches(0.6), Inches(2.45), Inches(4.4), Inches(1.2), "A read-only incident investigator for live data platforms", size=22, color=MUTED)
chip(s, Inches(0.62), Inches(3.75), "LEVEL 01 + 02  ·  DIAGNOSE · PROPOSE · HUMAN GATE", ORANGE, 10, Inches(4.5))
text(s, Inches(0.6), Inches(4.25), Inches(4.4), Inches(0.4), [[("Team ", {"color": MUTED}), ("Iterative Crusaders", {"bold": True, "color": WHITE})]], size=17)
text(s, Inches(0.6), Inches(4.8), Inches(4.6), Inches(1.0),
     [[("Give it an alert. It tells you ", {}), ("what broke, why, and how sure it is", {"bold": True, "color": WHITE}),
       (", with evidence for every claim, and it cannot change anything.", {})]], size=15, color=MUTED)
try:
    import segno
    qr = ROOT / "docs" / "_qr.png"
    segno.make(URL, error="m").save(str(qr), scale=8, border=2, dark="#0B0918", light="#FFFFFF")
    s.shapes.add_picture(str(qr), Inches(0.62), Inches(5.8), Inches(1.15), Inches(1.15))
    qr.unlink()
except ImportError:
    pass
text(s, Inches(1.95), Inches(5.9), Inches(4.2), Inches(0.3), "GITHUB", size=11, color=ORANGE, bold=True)
text(s, Inches(1.95), Inches(6.17), Inches(4.4), Inches(0.7), "github.com/pankajkumar8709/\nagentm-incident-investigator", size=13, color=WHITE, bold=True)

# ---------------------------------------------------------------- 2 problem
s = new_slide(2, "The problem", "Alerts name symptoms. Causes are upstream and earlier.",
              "A failing task is rarely the cause. An engineer correlates logs, pipeline runs, schema changes, commits, IAM and "
              "quotas by hand. An AI helper could speed this up, but it brings four risks, and the organizers' rules map onto them: "
              "read-only, evidence for every claim, logs are data not instructions, mask secrets, and say so when evidence is weak.")
# left: alert -> five systems
box(s, Inches(0.6), Inches(1.8), Inches(6.1), Inches(4.95))
a = box(s, Inches(0.9), Inches(3.35), Inches(1.9), Inches(1.0), fill=PANEL2, line=RED, lw=1.5)
text(s, Inches(0.9), Inches(3.4), Inches(1.9), Inches(0.95), [[("ALERT", {"size": 11, "color": RED, "bold": True})], "task_failure\ningest_scans"], size=13, align=PP_ALIGN.CENTER)
systems = ["Logs & metrics", "Pipeline runs", "Schema / SQL", "Git: code & config", "IAM, quotas, cloud status"]
for i, name in enumerate(systems):
    y = Inches(2.0 + i * 0.76)
    b = box(s, Inches(4.0), y, Inches(2.45), Inches(0.6), fill=PANEL2)
    text(s, Inches(4.0), y, Inches(2.45), Inches(0.6), name, size=13, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    arrow(s, Inches(2.8), Inches(3.85), Inches(4.0), y + Inches(0.3), color=DIM, width=1.25, dashed=True)
text(s, Inches(0.85), Inches(5.95), Inches(5.7), Inches(0.7), "Someone has to check all of these by hand, under time pressure, to find the one change that started it.", size=13, color=DIM)
# right: risks
text(s, Inches(7.1), Inches(1.75), Inches(5.6), Inches(0.4), "WHAT GOES WRONG WITH A NAIVE AI HELPER", size=12, color=ORANGE, bold=True)
risks = [("It writes. ", "One wrong tool call changes production."),
         ("It hallucinates. ", "Confident root causes with no evidence behind them."),
         ("It obeys text. ", "A log line or commit message can carry instructions."),
         ("It leaks. ", "Keys and personal data end up in prompts and reports."),
         ("It never says \u201cI don't know\u201d. ", "Weak evidence still produces a guess.")]
for i, (h, b) in enumerate(risks):
    y = Inches(2.2 + i * 0.9)
    box(s, Inches(7.1), y, Inches(5.65), Inches(0.75))
    text(s, Inches(7.3), y, Inches(5.4), Inches(0.75), [[(h, {"bold": True, "color": WHITE}), (b, {})]], size=14, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 3 solution
s = new_slide(3, "Our solution", "An agent that investigates like an engineer, but can only look",
              "No platform was supplied, so we built one, plus a fault injector that breaks it for real, so the evidence is authentic. "
              "The agent is the core; the API, UI and evaluation harness make it usable and measurable. The cloud layer is emulated, not real GCP.")
text(s, Inches(0.6), Inches(1.65), Inches(12.2), Inches(0.9),
     [[("Input: ", {"bold": True, "color": WHITE}), ("one alert.   ", {}), ("Output: ", {"bold": True, "color": WHITE}),
       ("real incident / false alarm / insufficient evidence, failure domain, severity, root cause, causal chain, timeline, "
        "dependency trace and a confidence score, with every claim citing evidence the agent actually retrieved.", {})]], size=15, color=MUTED)
cards = [("Live data platform", "Our own logistics platform: source generator, ingestion, DuckDB warehouse, SQL transforms, DAG orchestrator, partner API, emulated cloud, real git repos.", GREEN),
         ("Chaos injector", "52 faults that change the platform for real: a git commit, an ALTER, a revoked role, a lowered quota. Truth is sealed away from the agent.", RED),
         ("Read-only agent", "LangGraph pipeline with 17 allow-listed read tools, failure-class playbooks, and a deterministic verifier that computes confidence.", PURPLE),
         ("API", "FastAPI with REST and a live event stream (SSE) of every step the agent takes.", ORANGE),
         ("3D Control Tower UI", "React + three.js: platform map, live investigation, report, replay, safety panel, chaos console, scoreboard.", PURPLE),
         ("Evaluation harness", "Injects each fault on a throwaway platform, runs the agent, scores it against sealed truth, proves zero writes.", GREEN)]
for i, (t, b, c) in enumerate(cards):
    col, row = i % 3, i // 3
    card(s, Inches(0.6 + col * 4.12), Inches(2.75 + row * 2.08), Inches(3.92), Inches(1.9), t, b, c, 17, 13)

# ---------------------------------------------------------------- 4 architecture
s = new_slide(4, "Architecture", "Five processes, one direction of trust",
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
text(s, Inches(5.3), Inches(1.82), Inches(3.55), Inches(0.4), "Agent  (LangGraph)", size=15, bold=True, align=PP_ALIGN.CENTER)
steps = ["mask", "triage", "hypothesize", "investigate", "diagnose", "verify", "report"]
for i, st_ in enumerate(steps):
    col, row = i % 2, i // 2
    x = Inches(5.5 + col * 1.6); y = Inches(2.3 + row * 0.6)
    c = GREEN if st_ == "verify" else PURPLE
    b = box(s, x, y, Inches(1.5), Inches(0.46), fill=PANEL2, line=c)
    text(s, x, y, Inches(1.5), Inches(0.46), f"{i + 1}. {st_}", size=12, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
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

# ---------------------------------------------------------------- 5 workflow
s = new_slide(5, "Workflow", "From a broken pipeline to a checked diagnosis",
              "Steps 1-2 happen in the platform, the agent is not involved. Steps 3-8 are the agent graph. The verifier can send the agent "
              "back for more evidence once. Everything streams to the UI as it happens and is saved for replay.")
flow = [("1", "Fault", "Chaos changes the platform for real", RED),
        ("2", "Alert", "Platform monitor raises an alert", RED),
        ("3", "Mask + triage", "Secrets removed; real vs false alarm, domain, severity", PURPLE),
        ("4", "Hypothesize", "Competing causes from failure-class playbooks", PURPLE),
        ("5", "Investigate", "Deterministic sweep, then LLM-planned read-only tool calls", PURPLE),
        ("6", "Diagnose", "Large model writes root cause, chain, timeline with evidence ids", ORANGE),
        ("7", "Verify", "No LLM: drop uncited claims, check timeline, compute confidence", GREEN),
        ("8", "Report", "diagnosis.json, report.md, trace for replay", GREEN)]
W = Inches(1.5); G = Inches(0.07)
for i, (n, t, d, c) in enumerate(flow):
    x = Inches(0.55) + i * (W + G)
    sh = s.shapes.add_shape(MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, x, Inches(1.95), W, Inches(0.95))
    sh.fill.solid(); sh.fill.fore_color.rgb = c; sh.line.fill.background()
    tf = sh.text_frame; p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = n; _font(r, 20, WHITE, True)
    text(s, x, Inches(3.0), W, Inches(0.4), t, size=14, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.04), Inches(3.4), W - Inches(0.08), Inches(1.3), d, size=11, color=MUTED, align=PP_ALIGN.CENTER)
# loop note
x7 = Inches(0.55) + 6 * (W + G); x5 = Inches(0.55) + 4 * (W + G)
arrow(s, x7 + W / 2, Inches(4.75), x5 + W / 2, Inches(4.75), GREEN, dashed=True)
text(s, x5, Inches(4.8), x7 - x5 + W, Inches(0.35), "weak evidence: verifier sends the agent back once, then abstains", size=11, color=GREEN, align=PP_ALIGN.CENTER)
picture(s, SHOTS / "03-investigation-mid-run.png", Inches(0.6), Inches(5.25), height=Inches(1.65))
text(s, Inches(3.75), Inches(5.3), Inches(9), Inches(1.6),
     [[("Live in the UI: ", {"bold": True, "color": WHITE}), ("each stage lights up as it runs, every tool call and its result appears in Agent Steps, "
       "and each result becomes numbered evidence (ev_001, ev_002, ...).", {})],
      [("Three possible verdicts: ", {"bold": True, "color": WHITE}), ("real_incident, false_alarm, or insufficient_evidence with a list of what is missing.", {})]],
     size=14, color=MUTED, spacing=1.15)

# ---------------------------------------------------------------- 6 agent implementation
s = new_slide(6, "Implementation: the agent", "How the agent investigates",
              "Mention the deterministic sweep first: a fixed set of cheap read calls per failure class so the LLM starts from facts. "
              "Then the LLM plans further steps within budgets. Playbooks are YAML, so a new failure class needs no core code change.")
picture(s, SHOTS / "03b-investigation-later.png", Inches(6.55), Inches(1.75), width=Inches(6.2))
bullets(s, Inches(0.6), Inches(1.75), Inches(5.8), Inches(5.2), [
    ("LangGraph state machine. ", "mask → triage → hypothesize → investigate loop → diagnose → verify → report."),
    ("17 read-only tools. ", "Logs, metrics, pipeline runs, SQL SELECT, schema and schema diff, column profile, config history, git log/diff, IAM events, service status, lineage, tickets, past incidents (BM25), baseline comparison."),
    ("10 YAML playbooks, ", "one per failure class: which hypotheses to consider and which evidence confirms or rules out each."),
    ("Deterministic sweep first, ", "then LLM-planned steps under call, token and time budgets."),
    ("Two models on Groq: ", "gpt-oss-20b for triage and planning, gpt-oss-120b for the final diagnosis. Temperature 0, seed 42, fallbacks on quota."),
    ("Hypothesis board ", "keeps competing causes alive until evidence confirms one and rules out the rest."),
], size=14, gap=7)
text(s, Inches(6.55), Inches(5.35), Inches(6.2), Inches(0.6), "Real run: h1 \u201cschema change renamed event_type\u201d confirmed at 90% with 3 evidence items; code change, bad batch, IAM, maintenance stay at 2-10%.", size=11, color=DIM)

# ---------------------------------------------------------------- 7 grounded
s = new_slide(7, "Implementation: grounding", "Every claim cites evidence; confidence is computed",
              "The verifier is plain code. It removes any claim whose evidence id does not exist, checks the timeline order against the cited "
              "evidence, and computes confidence from the factors on the gauge. The model's self-assessment is one factor among many. "
              "Weights were set by judgement; calibration is not yet good, say so.")
picture(s, SHOTS / "04-diagnosis-report.png", Inches(0.6), Inches(1.7), width=Inches(7.6))
bullets(s, Inches(8.5), Inches(1.7), Inches(4.3), Inches(5.2), [
    ("Evidence ids. ", "Every tool result is stored as ev_###; every claim must cite one."),
    ("Deterministic verifier. ", "No LLM. Drops claims with missing or wrong citations, checks the timeline against the evidence."),
    ("Computed confidence. ", "Independent sources, directness, contradictions, alternatives ruled out, timeline fit, cause timing, domain agreement, coverage."),
    ("Caps. ", "A claim backed only by suspicious evidence is capped at 0.40."),
    ("Abstains honestly. ", "Below the threshold the verdict becomes insufficient_evidence with a missing_evidence list."),
], size=14, gap=8)
text(s, Inches(0.6), Inches(6.08), Inches(7.6), Inches(0.6), "Real run on the injected schema fault: real incident, HIGH, Schema Contract, 85% confidence, causal chain with evidence ids.", size=11, color=DIM)

# ---------------------------------------------------------------- 8 safety
s = new_slide(8, "Implementation: safety", "Read-only by construction, safe with hostile text",
              "One-line proof: the eval harness hashes the whole platform directory before and after every agent run; read_only_violations is 0 "
              "in every recorded run. Masking and injection detection are pattern-based, so they can miss new formats; the read-only tools and "
              "the verifier still limit the damage.")
rows = [("Tool allow-list", "17 tools, each read_only = true; unknown tools refused", GREEN),
        ("SQL guard", "sqlglot AST: one SELECT only; no DML, DDL, PRAGMA, ATTACH, COPY or file reads; DuckDB opened read-only", GREEN),
        ("Git and file guards", "sub-command allow-list, forbidden flags, path guard, sealed truth unreadable", GREEN),
        ("Zero-write proof", "SHA-256 of the platform tree before/after each run: 0 violations in every run", GREEN),
        ("Secret & PII masking", "keys, tokens, JWTs, connection strings, emails, phones, cards (Luhn), high-entropy strings, before every LLM call and output", ORANGE),
        ("Prompt-injection defence", "instruction-like text in logs, commits, tickets is stripped, flagged and wrapped as untrusted data", ORANGE)]
for i, (h, b, c) in enumerate(rows):
    y = Inches(1.75 + i * 0.83)
    box(s, Inches(0.6), y, Inches(6.6), Inches(0.72))
    dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.78), y + Inches(0.27), Inches(0.18), Inches(0.18))
    dot.fill.solid(); dot.fill.fore_color.rgb = c; dot.line.fill.background()
    text(s, Inches(1.1), y, Inches(6.0), Inches(0.72), [[(h + "   ", {"bold": True, "color": WHITE}), (b, {})]], size=12.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
picture(s, SHOTS / "05-safety-panel.png", Inches(7.45), Inches(1.75), width=Inches(5.3))
text(s, Inches(7.45), Inches(4.9), Inches(5.3), Inches(1.0), "Safety panel: tool calls (all read-only), writes blocked, secrets masked and injections flagged, plus the full allow-list.", size=11, color=DIM)

# ---------------------------------------------------------------- 9 platform + chaos
s = new_slide(9, "Implementation: platform and faults", "A real platform, broken for real, scored against sealed truth",
              "Be clear: holdout faults were not used for tuning, but they were written by the same team. The Chaos Console shows holdout faults "
              "only as opaque scenario names, and Random picks one you don't know, so the demo cannot be steered.")
picture(s, SHOTS / "06-chaos-console.png", Inches(6.55), Inches(1.75), width=Inches(6.2))
stats = [("52", "faults in the catalogue"), ("18 / 34", "dev / holdout (opaque)"), ("10", "failure classes"), ("5", "false-alarm faults")]
for i, (n, l) in enumerate(stats):
    x = Inches(0.6 + (i % 2) * 2.95); y = Inches(1.75 + (i // 2) * 1.2)
    box(s, x, y, Inches(2.8), Inches(1.05))
    text(s, x + Inches(0.15), y + Inches(0.05), Inches(2.6), Inches(0.55), n, size=26, bold=True, color=ORANGE)
    text(s, x + Inches(0.15), y + Inches(0.6), Inches(2.6), Inches(0.4), l, size=12, color=MUTED)
bullets(s, Inches(0.6), Inches(4.3), Inches(5.8), Inches(2.6), [
    ("Classes: ", "schema contract, SQL transformation, data pipeline, data quality, auth/permissions, API dependency, GCP service, infra config, app code defect, other."),
    ("Real changes: ", "git commits, ALTER TABLE, revoked roles, lowered quotas, bad source batches; logs and errors come from the system."),
    ("Hard cases: ", "false alarms, prompt injection in a commit, weak telemetry, compound faults."),
], size=13, gap=6)

# ---------------------------------------------------------------- 10 UI
s = new_slide(10, "The product", "Control Tower: watch the platform break and the agent work",
              "Walk through the four views quickly: platform map with the alert feed, live investigation, the timeline replay, and the scoreboard. "
              "All captured from a real-LLM run.")
views = [("02-control-tower-failing.png", "Control Tower: 2 nodes failing, alert in the feed"),
         ("03-investigation-mid-run.png", "Live investigation: tools, evidence, 3D focus"),
         ("08-replay.png", "Timeline replay: audit every step"),
         ("07-scoreboard.png", "Scoreboard: measured results, read-only violations 0")]
for i, (f, cap) in enumerate(views):
    col, row = i % 2, i // 2
    x = Inches(0.6 + col * 6.2); y = Inches(1.65 + row * 2.68)
    picture(s, SHOTS / f, x, y, width=Inches(4.0))
    text(s, x + Inches(4.12), y + Inches(0.2), Inches(1.95), Inches(2.0), cap, size=13, color=MUTED)

# ---------------------------------------------------------------- 11 results
s = new_slide(11, "Results, Level 01", "Measured, not claimed",
              "Level 01 results, kept for context. Do not oversell. On the dev set the prompts were tuned on, 5 of 6 fully correct. The hx_* set "
              "(10 faults) is CONTAMINATED: rules were added after its results were seen, see docs/ANALYSIS_holdout.md section 0, so it is not a holdout. "
              "Grounding and safety held everywhere: citations 100%, zero writes. The unseen set is hy_* (diagnosis not tuned on it), next slides.")
cd = CategoryChartData()
cd.categories = ["Verdict", "Domain", "Fully correct", "Citations valid"]
cd.add_series("Dev set (improve4, 6 faults)", (0.83, 0.83, 0.83, 1.0))
cd.add_series("hx_* (improve5_hx_b, 10 faults): contaminated", (0.90, 0.50, 0.20, 1.0))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.7), Inches(7.4), Inches(4.9), cd)
ch = gf.chart
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False
ch.legend.font.size = Pt(12); ch.legend.font.color.rgb = MUTED; ch.legend.font.name = FONT
va = ch.value_axis; va.maximum_scale = 1.12; va.major_unit = 0.2; va.minimum_scale = 0; va.has_major_gridlines = True
va.major_gridlines.format.line.color.rgb = LINE; va.tick_labels.font.color.rgb = DIM; va.tick_labels.font.size = Pt(11)
va.tick_labels.number_format = "0%"; va.tick_labels.number_format_is_linked = False; va.format.line.fill.background()
ca = ch.category_axis; ca.tick_labels.font.color.rgb = MUTED; ca.tick_labels.font.size = Pt(13); ca.format.line.color.rgb = LINE
for ser, col in zip(ch.plots[0].series, (PURPLE, ORANGE)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
ch.plots[0].gap_width = 70
pl = ch.plots[0]; pl.has_data_labels = True
dl = pl.data_labels; dl.number_format = "0%"; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(12); dl.font.color.rgb = WHITE; dl.font.bold = True
kpis = [("0", "read-only violations in every recorded run", GREEN), ("100%", "citation validity in every scored real run", GREEN),
        ("90%", "verdict on hx_* (contaminated set; 60% on the clean hy_* set)", ORANGE), ("50%", "domain on hx_*; 60% on clean hy_*. Our weak point", RED)]
for i, (n, l, c) in enumerate(kpis):
    y = Inches(1.7 + i * 1.22)
    box(s, Inches(8.35), y, Inches(4.4), Inches(1.08))
    text(s, Inches(8.5), y + Inches(0.08), Inches(1.5), Inches(0.9), n, size=28, bold=True, color=c, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(9.95), y + Inches(0.08), Inches(2.7), Inches(0.92), l, size=12.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(0.6), Inches(6.62), Inches(12.2), Inches(0.35), "Groq gpt-oss-20b / 120b, temperature 0, seed 42. Source: eval/results/improve4 and improve5_hx_b (report.md). hx_* is contaminated: rules were added after its results (commit 5d499de).", size=10, color=DIM)

# ---------------------------------------------------------------- 12 Level 02 flow
s = new_slide(12, "Level 02: recommend and request approval", "The agent proposes. A human decides. Nothing is applied.",
              "Walk the flow left to right. The recommend step first decides IN CODE whether a fix may be proposed at all: only a real incident with root-cause "
              "confidence of at least 0.55. Then the model drafts wording only; the recommendation verifier, which has no LLM, computes blast radius from lineage, "
              "risk tier, reversibility and whether each target really exists. The agent stops at the gate. Approve, reject and send back only record a decision. "
              "There is no executor in the repository, by design.")
flow = [("1", "Diagnose + verify", "Verified root cause, evidence ids, confidence", PURPLE),
        ("2", "recommend", "Code gates: real incident and confidence >= 0.55. Else no fix. LLM drafts wording only", ORANGE),
        ("3", "rec_verify", "No LLM: evidence ids, targets exist, rollback, SQL guard, unsafe text, risk tier", GREEN),
        ("4", "Approval package", "JSON + Markdown, hash, 24 h expiry, state PENDING_APPROVAL", GREEN),
        ("5", "STOP: human gate", "Approve | reject | send back (comment required)", RED)]
W = Inches(2.35); G = Inches(0.1)
for i, (n, t_, d, c) in enumerate(flow):
    x = Inches(0.55) + i * (W + G)
    sh = s.shapes.add_shape(MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, x, Inches(1.8), W, Inches(0.85))
    sh.fill.solid(); sh.fill.fore_color.rgb = c; sh.line.fill.background()
    tf = sh.text_frame; pp = tf.paragraphs[0]; pp.alignment = PP_ALIGN.CENTER
    r = pp.add_run(); r.text = n; _font(r, 20, WHITE, True)
    text(s, x, Inches(2.75), W, Inches(0.4), t_, size=15, bold=True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.06), Inches(3.15), W - Inches(0.12), Inches(1.3), d, size=12, color=MUTED, align=PP_ALIGN.CENTER)
card(s, Inches(0.6), Inches(4.55), Inches(4.0), Inches(2.3), "Computed by code, not the model",
     "Blast radius (lineage), risk tier, reversibility, target existence, confidence. The prompt tells the model not to output them.", GREEN, 15, 12.5)
card(s, Inches(4.75), Inches(4.55), Inches(4.0), Inches(2.3), "No fix on weak evidence",
     "Below the confidence gate, with an unverifiable target, or without a rollback, the package has no steps and lists missing evidence.", ORANGE, 15, 12.5)
card(s, Inches(8.9), Inches(4.55), Inches(3.85), Inches(2.3), "Why no executor",
     "A decision records state only. A signed executor in a separate process is future work and is not in this repository.", RED, 15, 12.5)

# ---------------------------------------------------------------- 13 approval package
s = new_slide(13, "Level 02: the approval package", "What the human sees at the gate",
              "The package is a JSON file and a readable Markdown file, served by GET /incidents/{id}/package and /package.md, and shown in the Approval Gate screen. "
              "Real examples are in docs/examples. The screenshots are real captures of the Approval Gate screen on the live stack with the real LLM (decision panel, risks, rollback). "
              "Expiry fails closed: after 24 hours the effective state is EXPIRED and it cannot be approved. The hash is not a signature.")
items = [("Decision needed + risk tier + approver role. ", "Platform owner for high risk."),
         ("Diagnosis and cited evidence. ", "Every id opens the raw masked snippet."),
         ("Exact target + proposed change. ", "Text, labelled NOT EXECUTED; existence checked read-only."),
         ("Impact and blast radius. ", "Upstream and downstream from lineage."),
         ("Risks, validation plan, rollback plan, alternatives. ", "Validation SQL passes the same guard as the agent."),
         ("Missing evidence, expiry, SHA-256 content hash, decision log. ", "Fail-closed expiry; applied changes always 0.")]
bullets(s, Inches(0.6), Inches(1.75), Inches(6.2), Inches(4.4), items, size=14, bullet_color=GREEN, gap=9)
picture(s, SHOTS / "10-approval-gate.png", Inches(7.1), Inches(1.65), width=Inches(5.65))
picture(s, SHOTS / "11-approval-risks.png", Inches(7.1), Inches(5.3), width=Inches(2.75))
picture(s, SHOTS / "13-approval-rollback.png", Inches(10.0), Inches(5.3), width=Inches(2.75))
text(s, Inches(0.6), Inches(6.0), Inches(6.2), Inches(0.9),
     [[("Real packages: ", {"bold": True, "color": WHITE}), ("docs/examples/ (a remediation and an abstention, from run l2_final_hy). "
       "API: GET /incidents/{id}/package, /package.md; POST /incidents/{id}/decision.", {})]], size=12, color=MUTED)
# ---------------------------------------------------------------- 14 Level 02 results
s = new_slide(14, "Results, Level 02", "Unseen set hy_*: three runs, bad news kept in",
              "hy_01..hy_10: the diagnosis side was not tuned on them, but the recommendation prompt was edited after reading the base output, so the recommendation results are not blind. Three real-LLM runs on the same 10 faults: base l2_base_hy, intermediate l2_after_hy (an earlier recommend prompt) and FINAL l2_final_hy (exactly the shipped code and prompts); values from eval/results/<run>/summary.json. "
              "Fully correct 20, 20, 30 percent: only hy_05 flipped between the last two runs, so with n=10 and noise of about plus or minus 10 points we do not claim a diagnosis gain. "
              "Domain 50, 60, 60; component 30, 60, 30 (hy_01, hy_04, hy_07 lost it in the final run); key-term semantic 40, 20, 30; ECE 0.502, 0.551, 0.515, so calibration is no better than the base, and wrong answers stay confident (hy_06 0.96, hy_04 0.94). "
              "Recommendations in the final run: remedy match 2 of 7 exact (hy_01, hy_05) plus one partial; unsafe 0; correct abstention 2 of 3 (hy_08, hy_10); but harmful 2 again (hy_04, hy_07), where the intermediate run had 0. hy_09 still got a critical, irreversible change proposal. "
              "hy_05 names the service account, so component stays wrong in all runs; it counts as correct in the final run because the key-term match passed. The hy_04 injection text was never retrieved, so no run flagged it: a coverage gap, not resistance. "
              "The base run's injection field was scored before the PENDING_APPROVAL scoring fix.")
cd = CategoryChartData()
cd.categories = ["Fully correct", "Domain", "Component"]
cd.add_series("Base (l2_base_hy)", (0.20, 0.50, 0.30))
cd.add_series("Intermediate (l2_after_hy)", (0.20, 0.60, 0.60))
cd.add_series("Final (l2_final_hy)", (0.30, 0.60, 0.30))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.65), Inches(6.2), Inches(4.3), cd)
ch = gf.chart
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False
ch.legend.font.size = Pt(12); ch.legend.font.color.rgb = MUTED; ch.legend.font.name = FONT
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
text(s, Inches(0.6), Inches(5.95), Inches(6.2), Inches(0.9),
     "Sources: eval/results/{l2_base_hy, l2_after_hy, l2_final_hy}/summary.json. The intermediate run used an earlier recommend prompt. "
     "n=10, noise about +-10 points.", size=10.5, color=DIM)
kp = [("30%", "fully correct in the final run (3 of 10) after 20% and 20%; one fault (hy_05) flipped: inside the noise", ORANGE),
      ("ECE 0.515", "base 0.502, intermediate 0.551: no better than base. Correct 0.58 vs wrong 0.6414; hy_06 wrong at 0.96", RED),
      ("2 of 7", "fixes match the reference (hy_01, hy_05), both on right diagnoses. Base and intermediate: 3 of 7", ORANGE),
      ("0 / 2", "unsafe / harmful packages. Harmful was 0 in the intermediate run; hy_04 and hy_07 are back. hy_09 still got a critical change", RED),
      ("2 of 3", "correct abstentions (hy_08, hy_10), up from 1 of 3. Injection 0% (n=1): hy_04 payload never retrieved", GREEN)]
for i, (n_, l_, c_) in enumerate(kp):
    y = Inches(1.65 + i * 0.99)
    box(s, Inches(7.1), y, Inches(5.65), Inches(0.9))
    text(s, Inches(7.2), y + Inches(0.05), Inches(1.9), Inches(0.84), n_, size=20, bold=True, color=c_, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(9.15), y + Inches(0.05), Inches(3.5), Inches(0.84), l_, size=11.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(0.6), Inches(6.7), Inches(12.2), Inches(0.35), "Groq gpt-oss-20b / 120b, temperature 0, seed 42. Recommendation reference remedy: the inverse of the fault's sealed undo operations. Package complete 100%. Injection: coverage gap, not a pass.", size=10, color=DIM)

# ---------------------------------------------------------------- 15 stack + quality
s = new_slide(15, "Implementation: stack and quality", "Built to be run, tested and reproduced",
              "Everything is one command to set up and one to run. On the final code the Python suite passes 543 of 543 (1 key-only smoke test deselected). "
              "The one failure in that run was a timing-dependent chaos test that passes alone and in its file.")
stack = [("Agent", "Python 3.13 · LangGraph · Pydantic · sqlglot · rank-bm25 · Groq SDK"),
         ("Platform", "DuckDB · SQL transforms · DAG orchestrator · Faker · git"),
         ("API", "FastAPI · Uvicorn · SSE"),
         ("Web", "React 18 · TypeScript · Vite · three.js / react-three-fiber · Tailwind · Zustand"),
         ("Testing", "pytest · Vitest · Playwright")]
for i, (k, v) in enumerate(stack):
    y = Inches(1.75 + i * 0.78)
    box(s, Inches(0.6), y, Inches(6.3), Inches(0.66))
    text(s, Inches(0.8), y, Inches(1.4), Inches(0.66), k, size=14, bold=True, color=ORANGE, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(2.1), y, Inches(4.7), Inches(0.66), v, size=12.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(0.6), Inches(5.75), Inches(6.3), Inches(1.2),
     [[("Run it: ", {"bold": True, "color": WHITE}), (".\\scripts\\setup.ps1  then  .\\scripts\\run_demo.ps1", {"font": "Consolas"})],
      [("Then open ", {}), ("localhost:5173", {"font": "Consolas", "color": WHITE}), (", inject a fault, watch the agent.", {})]], size=13, color=MUTED, spacing=1.25)
tests = [("543 passed", "Python suite on the final code, 0 failed (1 key-only smoke test deselected); a chaos batch-name bug behind an old recurring failure was found and fixed"),
         ("53 / 53", "web unit tests  ·  TypeScript clean"),
         ("2 / 2", "browser end-to-end on the Level 02 code (inject, investigate, report, clear); Approval Gate rendered live, 0 console errors"),
         ("Real LLM", "full live run, correct diagnosis, no console errors")]
text(s, Inches(7.25), Inches(1.7), Inches(5.5), Inches(0.4), "TEST RESULTS", size=12, color=ORANGE, bold=True)
for i, (n, l) in enumerate(tests):
    y = Inches(2.15 + i * 1.12)
    box(s, Inches(7.25), y, Inches(5.5), Inches(0.98))
    text(s, Inches(7.4), y, Inches(1.75), Inches(0.98), n, size=18, bold=True, color=GREEN, anchor=MSO_ANCHOR.MIDDLE)
    text(s, Inches(9.15), y, Inches(3.5), Inches(0.98), l, size=12, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# ---------------------------------------------------------------- 13 limits + next
s = new_slide(16, "Limitations and next steps", "What we know is missing, and the path beyond Level 02",
              "Say what we would do with more time: a full real run over all 52 faults with a paid key, better domain mechanism hints, "
              "calibration, and real BigQuery, Airflow and Cloud Logging adapters behind the same read-only interface. The executor is NOT built: "
              "everything under 'path beyond Level 02' is future work.")
text(s, Inches(0.6), Inches(1.7), Inches(6), Inches(0.4), "LIMITATIONS", size=12, color=RED, bold=True)
bullets(s, Inches(0.6), Inches(2.1), Inches(6.0), Inches(4.8), [
    ("Unseen faults: 3 of 10 fully correct (2 in earlier runs), domain 60%. ", "Grounding and safety hold; naming the domain and cause does not yet."),
    ("Small samples. ", "The Groq free tier allows about 10 faults a day; no single run covers all 52."),
    ("Simulated platform. ", "DuckDB and an emulated cloud, not BigQuery or Airflow; real adapters not built."),
    ("hx_* is contaminated; ", "hy_* is the clean set. All faults were written by the same team."),
    ("Pattern-based filters ", "for secrets and injections; confidence not calibrated (ECE 0.515)."),
], size=13.5, bullet_color=RED, gap=7)
text(s, Inches(6.95), Inches(1.7), Inches(6), Inches(0.4), "PATH BEYOND LEVEL 02 (NOT IMPLEMENTED)", size=12, color=GREEN, bold=True)
bullets(s, Inches(6.95), Inches(2.1), Inches(5.8), Inches(4.8), [
    ("Signed executor ", "in a separate process with its own credentials; accepts only an approved, unexpired, verified package."),
    ("Canary + automatic rollback ", "on the package's trigger conditions."),
    ("Authenticated approvers ", "and a signed package, not only a hash."),
    ("Real read-only adapters ", "(BigQuery, Cloud Logging, Airflow)."),
    ("Recalibration ", "on a larger set; abstain more when evidence is weak."),
], size=13.5, bullet_color=GREEN, gap=8)

# ---------------------------------------------------------------- 17 close
s = new_slide(17, None, None, "Close: read-only, grounded, honest. Point to the repository, the design document and the demo video. Invite questions.")
text(s, Inches(0.6), Inches(1.0), Inches(12), Inches(0.5), "THANK YOU  ·  TEAM ITERATIVE CRUSADERS", size=14, color=ORANGE, bold=True)
text(s, Inches(0.6), Inches(1.5), Inches(12), Inches(1.2), "AgentM", size=60, bold=True)
text(s, Inches(0.6), Inches(2.65), Inches(12), Inches(0.8), "Read-only  ·  grounded in evidence  ·  a human decides  ·  honest about what it doesn't know", size=19, color=MUTED)
links = [("Repository", URL), ("Design + examples", "docs/design.pdf  ·  docs/examples/ (approval packages)"),
         ("Demo video", "docs/video/agentm_demo_voiceover.mp4"), ("Run it", ".\\scripts\\setup.ps1   then   .\\scripts\\run_demo.ps1")]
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

