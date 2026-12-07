"""Build the demo deck: dev/docs/SE MCP Demo.pptx (presenter notes from dev/docs/demo_runbook.md).

Run with any Python that has python-pptx:  python dev/scripts/demo_deck.py
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

OUT = Path(__file__).resolve().parents[1] / "docs" / "SE MCP Demo.pptx"

DARK = RGBColor(0x1E, 0x2B, 0x33)      # charcoal slate (dominant)
AMBER = RGBColor(0xD9, 0x82, 0x2B)     # walnut / amber accent
SLATE = RGBColor(0x5E, 0x7A, 0x87)
TINT = RGBColor(0xEE, 0xF2, 0xF4)      # card background on white
TINT_DARK = RGBColor(0x2C, 0x3D, 0x47)  # card background on dark
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x5F, 0x6B, 0x72)
ICE = RGBColor(0xC9, 0xD6, 0xDC)
VERSION = "0.11.0"   # server version shown on the slides
TOOLS = 76           # tool count shown on the slides
HEAD = "Cambria"
BODY = "Calibri"
MONO = "Consolas"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def new_slide(dark: bool = False, notes: str = ""):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = DARK if dark else WHITE
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def text(slide, x, y, w, h, runs, size=16, color=DARK, font=BODY, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False, space_after=0):
    """runs: str, or list of paragraphs; a paragraph is str or list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        parts = [(para, {})] if isinstance(para, str) else para
        for t, o in parts:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.color.rgb = o.get("color", color)
    return tb


def box(slide, x, y, w, h, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    sh = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.fill.background()
    sh.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = radius
    return sh


def badge(slide, x, y, label, d=0.6, fill=AMBER, color=WHITE, size=18):
    c = box(slide, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name = HEAD
    r.font.bold = True
    r.font.size = Pt(size)
    r.font.color.rgb = color
    return c


def title(slide, t, dark=False):
    text(slide, 0.6, 0.45, 12.1, 0.9, t, size=36, font=HEAD, bold=True,
         color=WHITE if dark else DARK, anchor=MSO_ANCHOR.MIDDLE)


def prompt_bubble(slide, x, y, w, h, prompt, caption):
    box(slide, x, y, w, h, TINT_DARK, radius=0.12)
    text(slide, x + 0.35, y + 0.25, w - 0.7, h - 0.95, [[("“" + prompt + "”",
         {"italic": True})]], size=20, color=WHITE, font=HEAD)
    text(slide, x + 0.35, y + h - 0.6, w - 0.7, 0.4, caption, size=13, color=ICE)


# 1. Title ---------------------------------------------------------------------------------
s = new_slide(dark=True, notes=(
    "Open with the one-line message: I describe the piece in plain words or hand Claude the drawing; Claude builds "
    "the multi-body Solid Edge part in front of us, checks it, and resizes or edits it on request. It never saves "
    "or touches Teamcenter on its own."))
badge(s, 0.9, 1.55, "SE", d=0.9, size=22)
text(s, 0.9, 2.75, 11.5, 1.6, "Claude in Solid Edge", size=54, font=HEAD, bold=True, color=WHITE)
text(s, 0.9, 3.85, 11.0, 1.0,
     "Describe the piece or hand over the drawing. Claude builds the multi-body part live, checks it, "
     "and edits it on request.", size=20, color=ICE)
text(s, 0.9, 5.7, 8.0, 0.4, "Ryan  ·  Design Engineering  ·  December 2026", size=14, color=ICE)
pill = box(s, 10.2, 5.62, 2.3, 0.5, AMBER, radius=0.5)
text(s, 10.2, 5.62, 2.3, 0.5, "Work in progress", size=13, bold=True, color=WHITE,
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

# 2. Why -----------------------------------------------------------------------------------
s = new_slide(notes=(
    "About 2 min. You all know this: routine casegoods are repetitive. Panels, offsets, reveals, and when a new "
    "size comes in we edit face by face. The checks are the same every time. That repetitive part is what I "
    "wanted to hand off, while the design decisions stay with us."))
title(s, "Casegoods modeling is full of repetitive steps")
pains = [
    ("1", "Panels one by one", "Add Body, sketch, extrude, offset, reveal; the same steps for every panel, "
                               "every piece."),
    ("2", "New size, start editing", "Resizing a piece means moving faces end by end and fixing what "
                                     "drifts in between."),
    ("3", "Same checks again", "Overall size, overlaps between bodies, gaps and reveals, measured by hand "
                                   "each time."),
]
for i, (n, head, body) in enumerate(pains):
    x = 0.6 + i * 4.13
    box(s, x, 1.85, 3.83, 3.6, TINT)
    badge(s, x + 0.4, 2.25, n)
    text(s, x + 0.4, 3.15, 3.1, 0.6, head, size=22, bold=True, font=HEAD)
    text(s, x + 0.4, 3.85, 3.1, 2.2, body, size=16, color=MUTED)
text(s, 0.6, 5.95, 12.1, 0.5, [[("The idea: ", {"bold": True, "color": AMBER}),
     ("hand the repetitive modeling to Claude; the designer keeps the decisions, the checking and the save.", {})]],
     size=16)

# 3. What is an MCP server -------------------------------------------------------------------
s = new_slide(notes=(
    "About 1.5 min. MCP = Model Context Protocol, an open standard (published by Anthropic, now used by many AI "
    "apps) for giving an AI assistant tools. An MCP server is a small program that lists its tools with a "
    "description of each: add a body, move this face, check overlaps. Claude reads that list, picks the tool that "
    "fits my request, fills in the values, and the server runs it and answers with the result.\n"
    "Why: on its own Claude can only write text; it can't click in Solid Edge. The server gives it hands, but only "
    "the tools I wrote, each with its safety checks: nothing else is reachable. And because it's a standard, the "
    "same server works from the Claude app, Claude Code and the chat panel inside Solid Edge."))
title(s, "What is an MCP server, and why use one")
box(s, 0.6, 1.75, 5.6, 4.75, DARK)
text(s, 1.0, 2.1, 4.8, 0.4, "MCP = MODEL CONTEXT PROTOCOL", size=13, bold=True, color=AMBER)
text(s, 1.0, 2.55, 4.8, 1.3, "A standard way to give an AI assistant tools it can use", size=26, bold=True,
     font=HEAD, color=WHITE)
text(s, 1.0, 3.95, 4.8, 1.6,
     "An MCP server is a small program that lists its tools: \u201Cadd a body\u201D, \u201Cmove this face\u201D, "
     "\u201Ccheck overlaps\u201D. Claude reads the list, picks the tool that fits the request, and the server "
     "runs it.", size=15, color=ICE)
text(s, 1.0, 5.6, 4.8, 0.5, "Like a USB port for AI: one plug, any tool behind it.", size=15,
     italic=True, color=WHITE)
text(s, 6.7, 1.75, 6.0, 0.5, "Why an MCP server", size=22, bold=True, font=HEAD)
whys = [
    ("Claude can\u2019t click", "On its own Claude only writes text. The server gives it hands: real Solid Edge "
                                "commands."),
    ("We decide what it can do", f"Only the {TOOLS} tools we wrote, each with its safety checks. Nothing else is "
                                 "reachable."),
    ("An open standard", "Works from the Claude app, Claude Code and the chat panel in Solid Edge; one server for "
                         "all of them."),
]
for i, (head, body) in enumerate(whys):
    y = 2.5 + i * 1.35
    badge(s, 6.7, y, str(i + 1), d=0.55, size=16)
    text(s, 7.5, y, 5.2, 0.45, head, size=18, bold=True, font=HEAD)
    text(s, 7.5, y + 0.45, 5.2, 0.8, body, size=15, color=MUTED)

# 4. How it connects -------------------------------------------------------------------------
s = new_slide(notes=(
    "About 1.5 min. Follow the arrows. I type in the chat panel inside Solid Edge; the request goes to Claude. "
    "Claude answers with a tool call, which comes back over MCP to the server running on this laptop. The server "
    "checks the safety rules, logs the change, and drives Solid Edge through its own automation API (COM), the "
    "same interface add-ins and macros use, with the same commands we click: Add Body, Steering Wheel, Replace "
    "Face. The result (body names, sizes, checks, a screenshot) goes back to Claude, which tells me what it did.\n"
    "It attaches to the Solid Edge that is already open; it never starts it. Data: the chat and those tool results "
    "go to Claude through my login; the model files stay on this laptop and in Teamcenter."))
title(s, "How it connects to Solid Edge")
steps = [
    ("You", "Type in the chat panel inside Solid Edge, in words or with the drawing image"),
    ("Claude", "Reads the request, plans the bodies, picks a tool and its values"),
    ("MCP server", "On this laptop: checks the safety rules, runs the tool, logs it"),
    ("Solid Edge", "The open session, driven through its own automation API"),
]
links = ["chat", "MCP", "COM API"]
w, gap, y = 2.45, 0.767, 2.0
for i, (head, body) in enumerate(steps):
    x = 0.6 + i * (w + gap)
    fill = AMBER if i == 2 else TINT
    box(s, x, y, w, 2.8, fill)
    text(s, x + 0.3, y + 0.3, w - 0.6, 0.6, head, size=22, bold=True, font=HEAD,
         color=WHITE if i == 2 else DARK)
    text(s, x + 0.3, y + 1.0, w - 0.6, 1.7, body, size=15, color=WHITE if i == 2 else MUTED)
    if i < 3:
        text(s, x + w, y + 0.85, gap, 0.3, links[i], size=12, bold=True, color=SLATE, align=PP_ALIGN.CENTER)
        a = s.shapes.add_shape(MSO_SHAPE.LEFT_RIGHT_ARROW, Inches(x + w + 0.12), Inches(y + 1.22),
                               Inches(gap - 0.24), Inches(0.36))
        a.fill.solid()
        a.fill.fore_color.rgb = SLATE
        a.line.fill.background()
facts = ["Attaches to the Solid Edge already open; never starts it",
         "Uses Solid Edge\u2019s own automation API, like add-ins do",
         "Sends back plain results: body names, sizes, checks, a screenshot"]
for i, f in enumerate(facts):
    x = 0.6 + i * 4.13
    badge(s, x, 5.55, "\u2713", d=0.45, fill=SLATE, size=14)
    text(s, x + 0.6, 5.45, 3.4, 0.65, f, size=15, anchor=MSO_ANCHOR.MIDDLE)

# Setup: connect the server to Solid Edge (after 4) -----------------------------------------------
s = new_slide(notes=(
    "About 1.5 min. What it takes to set it up on a laptop, once. One: install the server, a small Python program, "
    "in its own folder. Two: register it with Claude: a short file called .mcp.json in the design workspace folder "
    "names the server and how to start it. Claude Code asks once to approve it, and /mcp then shows it connected. "
    "The Claude desktop app takes the same entry in its own config file. Three: add the chat panel to Solid Edge: "
    "close Solid Edge, run the add-in's register script (per user, no admin rights), start Solid Edge again and the "
    "panel is docked on the side. Four: sign in once with your Claude login in the panel and ask 'What Solid Edge "
    "session is open?'. If it lists the open documents and says online or offline, it's connected.\n"
    "The panel starts Claude in the design workspace, so it loads the server and your rules and skills from there. "
    "No installer yet: today these are manual steps on my laptop."))
title(s, "Setting it up: connect the server to Solid Edge")
setup = [
    ("Install the server", "Python 3.11 and the server folder: pip install -e .  (once per laptop)"),
    ("Register it with Claude", "A .mcp.json file in your design workspace names the server. Approve it once; "
                                "/mcp shows it connected"),
    ("Add the panel to Solid Edge", "Close Solid Edge, run addin\\register.ps1 (per user, no admin rights), "
                                    "start Solid Edge again"),
    ("Sign in and check", "Sign in with your Claude login in the panel, then ask “What Solid Edge session "
                          "is open?”"),
]
for i, (head, body) in enumerate(setup):
    y = 1.75 + i * 1.18
    badge(s, 0.6, y, str(i + 1), d=0.55, size=16)
    text(s, 1.4, y - 0.03, 4.9, 0.4, head, size=18, bold=True, font=HEAD)
    text(s, 1.4, y + 0.4, 4.9, 0.7, body, size=14, color=MUTED)
box(s, 6.75, 1.75, 5.95, 3.05, DARK)
text(s, 7.1, 2.0, 5.3, 0.35, ".mcp.json  ·  in the design workspace folder", size=13, bold=True, color=AMBER)
code = ['{', '  "mcpServers": {', '    "solid-edge": {', '      "type": "stdio",',
        '      "command": "<server>\\\\.venv\\\\Scripts\\\\python.exe",',
        '      "args": ["-m", "solid_edge_mcp"]', '    }', '  }', '}']
text(s, 7.1, 2.5, 5.4, 2.7, code, size=12, font=MONO, color=WHITE)
text(s, 6.75, 5.0, 5.95, 0.9, [
    [("<server>", {"bold": True, "font": MONO, "size": 12}), (" = the folder the server is installed in.", {})],
    [("Claude desktop app: ", {"bold": True}), ("the same entry in claude_desktop_config.json, then restart it.", {})]],
    size=13, color=MUTED, space_after=4)
text(s, 0.6, 6.6, 12.1, 0.5, [[("The panel ", {"bold": True, "color": AMBER}),
     ("starts Claude in the design workspace, so it loads the server and your rules and skills from there.", {})]],
     size=15)

# 5. What it can do today ------------------------------------------------------------------
s = new_slide(notes=(
    f"About 1.5 min, don't read every tool. Version {VERSION}, {TOOLS} tools. Everything tagged Available is tested "
    "and has been used on real casegoods pieces: building multi-body parts, editing in place with the commands we "
    "know (Steering Wheel, Replace Face, stretch), mirror and pattern, design checks, reading any open part, and "
    "views and screenshots. New this week: union, which combines bodies into one, like Solid Edge's Union command. "
    "It works with Teamcenter on and off. Shape (surfacing and subdivision) is experimental: it passes its tests "
    "but failed on a real sofa, so seating is parked and I won't show it today."))
title(s, f"What version {VERSION} can do today")
groups = [
    ("Build", "Multi-body parts: Add Body, panels in one call, sketch + extrude, revolve, loft, sweep, holes, "
              "rounds, chamfers; union bodies into one", True),
    ("Edit", "In place, like a designer: Steering Wheel (move / tilt / copy faces), Replace Face, stretch the whole "
             "piece, resize a body", True),
    ("Repeat", "Mirror and pattern bodies or features; reference planes; a whole piece as one batch of steps",
     True),
    ("Check", "Overall envelope, real overlaps between bodies, gaps between pairs, measurements, mass", True),
    ("Inspect", "Bodies, features, variables, properties, the selection; screenshots, rotate, show "
                    "dimensions. Never changes anything", True),
    ("Shape", "Surfacing and subdivision for curved and upholstered parts. Passes its tests; not yet reliable "
              "on real seating", False),
]
for i, (head, body, ok) in enumerate(groups):
    col, row = i % 3, i // 3
    x, y = 0.6 + col * 4.13, 1.6 + row * 2.55
    box(s, x, y, 3.83, 2.3, TINT)
    badge(s, x + 0.35, y + 0.35, head[0], d=0.55, fill=AMBER if ok else SLATE, size=16)
    text(s, x + 1.1, y + 0.35, 1.5, 0.55, head, size=20, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    chip = box(s, x + 2.33, y + 0.47, 1.2, 0.32, WHITE if ok else SLATE, radius=0.5)
    text(s, x + 2.33, y + 0.47, 1.2, 0.32, "Available" if ok else "Experimental", size=11, bold=True,
         color=AMBER if ok else WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.35, y + 1.05, 3.2, 1.2, body, size=14, color=MUTED)
text(s, 0.6, 6.85, 12.1, 0.35, f"{TOOLS} tools  ·  works with Teamcenter on and off  ·  synchronous parts",
     size=12, color=MUTED, italic=True)
# 6. Live demo 1 ---------------------------------------------------------------------------
s = new_slide(dark=True, notes=(
    "About 7 min, live. Safe opener first (read only): open an existing part and ask 'What's in this part? List "
    "the bodies with their sizes in inches.' Read tools never change anything.\n"
    "Then the main moment: new part (company part template), attach the drawing image, 'Build this table from the drawing.' "
    "While it builds: bodies appear live, named like our BOM. At the end it runs check_design (overall size, "
    "overlaps, gaps) and takes a screenshot.\n"
    "If slow: talk through what it's doing (reading the drawing, planning the bodies). Don't click in Solid Edge "
    "while it works. Hard stall: switch to the recording."))
text(s, 0.9, 0.9, 6, 0.4, "LIVE DEMO 1", size=14, bold=True, color=AMBER)
text(s, 0.9, 1.35, 11.5, 1.0, "Build a piece from its drawing", size=40, font=HEAD, bold=True, color=WHITE)
prompt_bubble(s, 0.9, 2.85, 5.6, 1.9, "What’s in this part? List the bodies with their sizes in inches.",
              "Warm-up: read only, changes nothing")
prompt_bubble(s, 6.85, 2.85, 5.6, 1.9, "Build this table from the drawing.",
              "New part + the drawing image attached")
text(s, 0.9, 5.25, 11.5, 0.4, "Watch for", size=14, bold=True, color=AMBER)
text(s, 0.9, 5.7, 11.5, 0.9,
     "Bodies appear live and named like the BOM  ·  exact sizes  ·  "
     "a design check and screenshot at the end", size=18, color=WHITE)

# 7. Results -------------------------------------------------------------------------------
s = new_slide(notes=(
    "About 2 min. We have run the server through many test cases; these are typical results. A simple piece of "
    "about 7 bodies: 1.5 minutes from the first message to a checked model. A larger piece of about 20 bodies: "
    "3.4 minutes, built from the drawing. Resizing a whole piece used to take 26 face-by-face calls and 4 minutes; "
    "the stretch tool does it in one call. Honest caveat: most of the time now is Claude reading the drawing, not "
    "Solid Edge. (Don't name the test pieces: company policy.)"))
title(s, "Many test cases, built and checked in minutes")
stats = [
    ("1.5", "min", "Simple piece", "About 7 bodies, first message to checked model"),
    ("3.4", "min", "Larger piece", "About 20 bodies, built from the drawing"),
    ("1", "call", "Whole-piece resize", "Was 26 face-by-face calls and 4 min"),
]
for i, (num, unit, head, body) in enumerate(stats):
    x = 0.6 + i * 4.13
    box(s, x, 1.85, 3.83, 3.9, TINT)
    text(s, x + 0.4, 2.15, 3.1, 1.4, [[(num, {"size": 72, "bold": True, "font": HEAD, "color": AMBER}),
                                       ("  " + unit, {"size": 24, "color": MUTED})]], anchor=MSO_ANCHOR.BOTTOM)
    text(s, x + 0.4, 3.8, 3.1, 0.5, head, size=20, bold=True, font=HEAD)
    text(s, x + 0.4, 4.35, 3.1, 1.2, body, size=15, color=MUTED)
text(s, 0.6, 6.1, 12.1, 0.8,
     "Typical results across many test cases, November–December 2026. Solid Edge itself takes seconds; most "
     "of the time is Claude reading the drawing.", size=13, color=MUTED, italic=True)

# 8. Live demo 2 ---------------------------------------------------------------------------
s = new_slide(dark=True, notes=(
    "About 4 min, live. Pick two or three:\n"
    "- 'Make the whole piece 64 inches wide.' (stretch: end pieces slide, panels get longer, one call, about 2 s)\n"
    "- 'Move the shelf down 2 inches.' / 'Make the top overhang 1 inch on the front.' (move_faces)\n"
    "- 'Extend the back panel up to the underside of the top.' (replace_face)\n"
    "- 'Check it for overlaps.' (check_design)\n"
    "Wrong result? Say 'this is why I check and save myself' and ask it to fix it in words: that shows the edit "
    "loop."))
text(s, 0.9, 0.9, 6, 0.4, "LIVE DEMO 2", size=14, bold=True, color=AMBER)
text(s, 0.9, 1.35, 11.5, 1.0, "Change it like a designer would", size=40, font=HEAD, bold=True, color=WHITE)
edits = [
    ("Make the whole piece 64 inches wide.", "Stretch: ends slide, panels grow"),
    ("Move the shelf down 2 inches.", "Steering Wheel on the shelf faces"),
    ("Extend the back panel up to the underside of the top.", "Replace Face, no distance needed"),
]
for i, (p, c) in enumerate(edits):
    prompt_bubble(s, 0.9 + i * 3.95, 2.85, 3.65, 2.6, p, c)
text(s, 0.9, 5.9, 11.5, 0.6, [[("Then: ", {"bold": True, "color": AMBER}),
     ("“Check it for overlaps.”", {"italic": True})]], size=18, color=WHITE)

# 9. Working with it ----------------------------------------------------------------------
s = new_slide(notes=(
    "About 1.5 min. How to get good results. Give the full spec: overall size, units, thicknesses and reveals, or "
    "attach the drawing. Use the body names from the BOM so the model matches the paperwork. On a bigger piece, "
    "ask for the body list first and OK it before anything is built: fixing a list is cheaper than fixing a model. "
    "To change something, describe the change; don't ask for a rebuild. Always finish with a check: overall size, "
    "overlaps and a screenshot. And don't click in Solid Edge while it works; saving stays with you."))
title(s, "How to get good results")
tips = [
    ("Give the full spec", "Overall size, units, thicknesses, reveals, or attach the drawing"),
    ("Use the BOM names", "Named bodies keep the model in step with the paperwork"),
    ("List first, then build", "On bigger pieces, OK the body list before any geometry"),
    ("Edit, don\u2019t rebuild", "\u201CMove the shelf down 2 in\u201D, \u201Cmake it 64 wide\u201D"),
    ("Always end with a check", "Overall size, overlaps between bodies, a screenshot"),
    ("Hands off while it works", "Don\u2019t click in Solid Edge mid-build; you save at the end"),
]
for i, (head, body) in enumerate(tips):
    col, row = i % 2, i // 2
    x, y = 0.6 + col * 6.2, 1.8 + row * 1.6
    box(s, x, y, 5.9, 1.35, TINT)
    badge(s, x + 0.35, y + 0.37, str(i + 1), d=0.6)
    text(s, x + 1.2, y + 0.22, 4.5, 0.45, head, size=20, bold=True, font=HEAD)
    text(s, x + 1.2, y + 0.72, 4.5, 0.5, body, size=15, color=MUTED)

# 10. Teach it ----------------------------------------------------------------------------
s = new_slide(notes=(
    f"About 2 min. Three layers. The server is the same for everyone: {TOOLS} fixed tools and the safety rules; a "
    "chat can't change it. On top of it sit YOUR rules: a short file in your own workspace with standing rules that "
    "apply to every design, like the default part template. And skills: a folder of instructions, reference sheets "
    "and small scripts for one kind of work, for example casegoods: standard construction, thicknesses, reveals, the "
    "order to build in. Claude loads the skill by itself when the task matches, and the panel's Skills list has a "
    "tick box per skill: unticked skills aren't used.\n"
    "Teaching it: say the rule in plain words, 'from now on, always...'. Claude writes it into your rules or the "
    "skill, and every later chat follows it. Example from this week: 'center the first body on the origin' became a "
    "rule for every design, so later edits stay symmetric. Because the rules live in each designer's own workspace, "
    "everyone can tune it to their own way of working without touching the server."))
title(s, "Teach it your way: rules and skills")
layers = [
    ("Skills", "Per kind of work, e.g. casegoods: standard construction, thicknesses, build order. Loaded "
               "when the task matches; tick on / off in the panel", AMBER, WHITE, WHITE),
    ("Your rules", "Standing rules for every design, in your own workspace: default template, origin, "
                   "naming", SLATE, WHITE, WHITE),
    ("The server", f"{TOOLS} fixed tools + safety rules. The same for everyone; a chat can\u2019t change it",
     DARK, WHITE, ICE),
]
for i, (head, body, fill, hc, bc) in enumerate(layers):
    y = 1.75 + i * 1.55
    box(s, 0.6, y, 5.9, 1.35, fill)
    text(s, 0.95, y + 0.2, 5.2, 0.4, head, size=19, bold=True, font=HEAD, color=hc)
    text(s, 0.95, y + 0.62, 5.2, 0.7, body, size=13, color=bc)
text(s, 6.9, 1.75, 5.8, 0.5, "How you teach it", size=22, bold=True, font=HEAD)
steps = [
    ("Say it once", "\u201CFrom now on, always \u2026\u201D, in plain words"),
    ("It\u2019s written down", "Claude adds it to your rules or the skill"),
    ("Every chat follows it", "Next build, next week, same rule"),
]
for i, (head, body) in enumerate(steps):
    y = 2.45 + i * 0.95
    badge(s, 6.9, y, str(i + 1), d=0.55, size=16)
    text(s, 7.7, y - 0.03, 5.0, 0.4, head, size=17, bold=True, font=HEAD)
    text(s, 7.7, y + 0.37, 5.0, 0.4, body, size=14, color=MUTED)
box(s, 6.9, 5.35, 5.8, 0.95, TINT)
text(s, 7.2, 5.35, 5.3, 0.95, [[("This week: ", {"bold": True, "color": AMBER}),
     ("\u201CCenter the first body on the origin\u201D became a rule for every design.", {"italic": True})]],
     size=15, anchor=MSO_ANCHOR.MIDDLE)

# Rules and skills we have today (after 10) ------------------------------------------------------
s = new_slide(notes=(
    "About 2 min. What's actually in place today. Quick definitions first. A rule is a short 'always do / never "
    "do' line in my workspace file; Claude reads it at the start of every chat. A skill is a step-by-step recipe "
    "for one kind of job, with its standards and small scripts; Claude loads it only when the job matches, or when "
    "I type its name. And under both sit the server's safety rules, in the code, which nothing can switch off.\n"
    "Skills today: casegoods and seating for 3D modeling (seating is still learning), redline for reviewing a shop "
    "drawing redline task, spec for a new product or spinoff from a designer's spec sheet, one for our project "
    "tracking app, and a measure command. Each one can be ticked on or off in the panel's Skills list.\n"
    "Rules today: for shop drawings, 'read it' means read and wait; design decisions always come as two or three "
    "options; measurements are zero tolerance and sizes always W x D x H; notes use the standard wording and it "
    "never invents part numbers. For modeling: the default part template, the first body centred on the origin "
    "with left / right pairs mirrored, and my request is the permission, so it doesn't stop to ask 'shall I?'. "
    "And the project folders are read-only."))
title(s, "The rules and skills we have today")
text(s, 0.6, 1.45, 6.3, 0.45, [[("Skills", {"bold": True, "font": HEAD, "size": 22}),
     ("   loaded when the job matches  ·  tick on / off in the panel", {"size": 13, "color": MUTED})]])
skills = [
    ("casegoods", "3D modeling: cabinets, dressers, nightstands, desks, tables", "by itself"),
    ("seating", "3D modeling: chairs, sofas, benches, ottomans (still learning)", "by itself"),
    ("redline", "Shop drawing redline review: comments, 2–3 options, drawing checklist", "/redline"),
    ("spec", "New product or spinoff from a designer’s spec sheet", "/spec"),
    ("project app", "Tasks, status, notes and the model log in our tracking app", "on request"),
    ("measure", "A command: overall size of the open part", "/measure"),
]
for i, (name, what, start) in enumerate(skills):
    y = 2.05 + i * 0.75
    box(s, 0.6, y, 6.3, 0.65, TINT)
    text(s, 0.85, y, 1.5, 0.65, name, size=15, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 2.35, y, 3.25, 0.65, what, size=12.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 5.7, y + 0.17, 1.0, 0.31, WHITE, radius=0.5)
    text(s, 5.7, y + 0.17, 1.0, 0.31, start, size=10.5, bold=True, color=AMBER, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
text(s, 7.3, 1.45, 5.4, 0.45, [[("Rules", {"bold": True, "font": HEAD, "size": 22}),
     ("   always on, in your workspace file", {"size": 13, "color": MUTED})]])
box(s, 7.3, 2.05, 5.4, 4.4, TINT)
rule_groups = [
    ("Shop drawings", ["“Read it” = read, reply in one line, wait", "Design decisions as 2–3 options",
                       "Zero tolerance; sizes always W x D x H", "Standard note wording; never invent part numbers"]),
    ("3D modeling", ["Default part template, never asked", "First body centred on the origin; pairs mirrored",
                     "Your request is the permission: no “shall I?”"]),
    ("Safety", ["Project folders and app databases are read-only"]),
]
paras = []
for head, items in rule_groups:
    paras.append([(head, {"bold": True, "color": AMBER, "size": 16, "font": HEAD})])
    paras += [[("•  " + it, {})] for it in items]
text(s, 7.6, 2.3, 4.9, 4.1, paras, size=14, space_after=6)
text(s, 0.6, 6.7, 12.1, 0.4, [[("Server safety rules ", {"bold": True, "color": AMBER}),
     ("sit under both: in the code, always on, can’t be switched off (next slide).", {})]], size=14)

# 11. Safety --------------------------------------------------------------------------------
s = new_slide(notes=(
    "About 3 min: the part people ask about. It never saves, checks in, checks out or revises: saving into "
    "Teamcenter stays with us. It works on new unsaved parts; a saved, checked-out part only when I ask it to "
    "change that part. My request is the permission, so there's no extra question or click. A part that isn't "
    "checked out (read-only) is always refused. Every change is logged with tool, values, part and time. Optional: "
    "ask it to change a part that isn't checked out and show the refusal."))
title(s, "Safety: it never saves, and Teamcenter stays with us")
rules = [
    ("Never saves", "No save, check-in, check-out or revise. Saving into Teamcenter is always the designer’s "
                    "step."),
    ("Only what I ask", "New unsaved parts; a saved, checked-out part only when I ask for a change to it. "
                        "Read-only parts are always refused."),
    ("Every change logged", "Tool, values, part and time go into a local action log for every write."),
    ("Fixed tools only", "No “run any code” tool, never starts Solid Edge, never touches Teamcenter "
                         "commands."),
]
for i, (head, body) in enumerate(rules):
    col, row = i % 2, i // 2
    x, y = 0.6 + col * 6.2, 1.75 + row * 2.55
    box(s, x, y, 5.9, 2.25, TINT)
    badge(s, x + 0.4, y + 0.4, str(i + 1), d=0.6)
    text(s, x + 1.3, y + 0.4, 4.3, 0.6, head, size=22, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 1.3, y + 1.1, 4.3, 1.1, body, size=15, color=MUTED)

# 12. Limits ---------------------------------------------------------------------------------
s = new_slide(notes=(
    "About 2 min, be honest. Under construction: surfacing and subdivision for seating (tests pass, a real sofa "
    "failed, so seating is parked); editing saved Teamcenter parts I ask it to change (built and tested, first real "
    "use on 4 December); stretch and union (new in 0.10 and 0.11, tested - union 13 of 13 live checks on 7 "
    "December - not yet on a real job); and packaging: no installer, it runs on my laptop with my Claude login.\n"
    "Not covered, on purpose: assemblies (it only lists the parts in one), drawings and dimensions (it only reads "
    "drawing info), saving / check-in / check-out and the Teamcenter library (I bring standard parts in with Part "
    "Copy, Claude places them), ordered or hybrid parts, threads and tapped holes.\n"
    "Known limits: reading the drawing is now the slow part, about 70% of a build. Deleting loft or subdivision "
    "bodies is unreliable (verified on extruded bodies only). A Solid Edge session open for a long time can break "
    "lofts: restart Solid Edge. And it builds what it reads, so the designer still checks before saving.\n"
    "Latest full test run, 4 December: 67 unit tests, 96 of 96 live online, 300 of 302 live offline (the 2 are an "
    "obsolete auto-zoom check)."))
title(s, "Limits: under construction and not covered")
cols = [
    ("Under construction", AMBER, WHITE, [
        ("Seating shapes", "Surfacing + subdivision pass tests; a real sofa failed, so seating is parked"),
        ("Editing saved parts", "Teamcenter parts I ask to change: tested, first real use 4 Dec"),
        ("Stretch + union", "New, tested; not yet on a real job"),
        ("Packaging", "No installer: my laptop, my Claude login"),
    ]),
    ("Not covered, on purpose", SLATE, WHITE, [
        ("Assemblies", "Lists the parts in one; doesn’t build or mate"),
        ("Drawings + dimensions", "Reads drawing info only"),
        ("Saving, Teamcenter", "No save, check-in / out or library search; Part Copy stays manual"),
        ("Other part types", "Synchronous only: no ordered parts, no threads"),
    ]),
    ("Known limits", DARK, WHITE, [
        ("Reading the drawing", "The slow part now: about 70% of a build"),
        ("Deleting curved bodies", "Reliable on extruded bodies; loft and subdivision bodies not"),
        ("Long sessions", "Solid Edge open for days can break lofts: restart it"),
        ("It builds what it reads", "The designer still checks before saving"),
    ]),
]
for i, (head, fill, hcolor, items) in enumerate(cols):
    x = 0.6 + i * 4.13
    box(s, x, 1.6, 3.83, 4.85, TINT)
    hdr = box(s, x, 1.6, 3.83, 0.6, fill, radius=0.25)
    text(s, x + 0.3, 1.6, 3.3, 0.6, head, size=18, bold=True, font=HEAD, color=hcolor if fill != TINT else DARK,
         anchor=MSO_ANCHOR.MIDDLE)
    for j, (lab, det) in enumerate(items):
        y = 2.4 + j * 1.0
        text(s, x + 0.3, y, 3.3, 0.3, lab, size=15, bold=True)
        text(s, x + 0.3, y + 0.32, 3.3, 0.6, det, size=13, color=MUTED)
text(s, 0.6, 6.7, 12.1, 0.4, [[("Tested 4 Dec 2026: ", {"bold": True, "color": AMBER}),
     ("67 unit tests  ·  96 / 96 live with Teamcenter on  ·  300 / 302 live offline "
      "(2 = obsolete zoom check)", {})]], size=14)

# 13. Ask ----------------------------------------------------------------------------------
s = new_slide(dark=True, notes=(
    "About 1 min, then questions. Make the ask concrete: time to keep developing it on real jobs, two or three "
    "designers to try it on routine casegoods and tell me what breaks, and a check against the company AI / data "
    "policy (which Claude plan applies) before anyone else uses it. Adjust these to what you actually want."))
text(s, 0.9, 0.9, 6, 0.4, "NEXT STEP", size=14, bold=True, color=AMBER)
text(s, 0.9, 1.35, 11.5, 1.0, "I’d like approval to keep going", size=40, font=HEAD, bold=True, color=WHITE)
asks = [
    ("Time", "Keep developing it on real casegoods jobs, alongside my normal work"),
    ("Pilot", "Two or three designers try it on routine pieces and tell me what breaks"),
    ("Policy check", "Confirm the company AI / data rules and which Claude plan applies, before anyone else "
                     "uses it"),
]
for i, (head, body) in enumerate(asks):
    x = 0.9 + i * 3.95
    box(s, x, 2.85, 3.65, 3.0, TINT_DARK)
    badge(s, x + 0.35, 3.2, str(i + 1))
    text(s, x + 0.35, 4.0, 3.0, 0.5, head, size=22, bold=True, font=HEAD, color=WHITE)
    text(s, x + 0.35, 4.6, 3.0, 1.2, body, size=15, color=ICE)
text(s, 0.9, 6.35, 11.5, 0.5, "Questions?  Give me a piece and I’ll ask Claude to build it.", size=20,
     font=HEAD, italic=True, color=WHITE)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(OUT)