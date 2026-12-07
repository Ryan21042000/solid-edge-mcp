# Demo speech: Claude in Solid Edge

Spoken script for the 15-slide deck (`SE MCP Demo.pptx`). About 28 minutes plus questions.
Lines in *[brackets]* are cues, not words to say. Never name a test piece or a customer project (company policy).

---

## Slide 1 - Title (30 s)

Good morning, everyone. Thanks for coming.

For the last few weeks I've been building something on the side: a way for Claude, the AI assistant, to work
directly inside our Solid Edge. You describe a piece in plain words, or you hand it the drawing, and Claude builds
the multi-body part right in front of you, checks it, and changes it when you ask.

It's still a work in progress, so today is a look at where it stands. At the end I'll ask for one thing:
approval to keep going.

## Slide 2 - The problem (2 min)

Let's start with something we all know.

A lot of our modeling time on casegoods isn't design. It's repetition. Add a body, sketch, extrude, offset,
reveal. Then the next panel, and the next one, the same steps on every piece.

Then a new size comes in. Now we're moving faces end by end, and fixing whatever drifts out of place along the way.

And at the end, the same checks every time: is the overall size right, do any bodies overlap, are the gaps and
reveals correct. All measured by hand.

So the idea is simple: hand the repetitive modeling to Claude. The decisions, the checking and the save stay with
the designer.

## Slide 3 - What is an MCP server (1.5 min)

Before the demo, one term you'll hear today: MCP server.

MCP stands for Model Context Protocol. It's an open standard for giving an AI assistant tools it can use.
An MCP server is a small program that lists its tools: "add a body", "move this face", "check overlaps".
Claude reads that list, picks the tool that fits what I asked for, fills in the values, and the server runs it.
Think of it as a USB port for AI: one plug, and any tool behind it.

Why bother? Three reasons.
One: on its own, Claude can only write text. It can't click anything in Solid Edge. The server gives it hands.
Two: we decide what it can do. It can only use the tools I wrote, and each one has its safety checks built in.
Nothing else is reachable.
Three: it's a standard, so the same server works from the Claude app, from Claude Code, and from the chat panel
inside Solid Edge.

## Slide 4 - How it connects (1.5 min)

Here's the path one request takes.

I type in the chat panel inside Solid Edge. The request goes to Claude. Claude plans the bodies and answers with a
tool call. That comes back over MCP to the server, which runs here on my laptop. The server checks the safety
rules, logs the change, and drives Solid Edge through its own automation API, the same interface add-ins use,
with the same commands we click every day.

The result goes back to Claude as plain data: body names, sizes, the design check, a screenshot. Claude then tells
me what it did.

Two things worth knowing. It attaches to the Solid Edge that's already open; it never starts it. And on data: the
chat and those results go to Claude through my login, but the model files stay on this laptop and in Teamcenter.

## Slide 5 - Setting it up (1.5 min)

So what does it take to set this up? Four steps, once per laptop.

One: install the server. It's a small Python program in its own folder.

Two: register it with Claude. That's a short file called .mcp.json in the design workspace folder. It names the
server and says how to start it; you can see the whole file on the right. Claude asks once to approve it, and
after that it shows as connected. The Claude desktop app takes the same entry in its own settings file.

Three: add the chat panel to Solid Edge. Close Solid Edge, run the add-in's register script (it's per user, no
admin rights needed), and start Solid Edge again. The panel is docked on the side.

Four: sign in once with your Claude login, and ask "What Solid Edge session is open?" If it lists the open
documents and says online or offline, everything is connected.

The panel starts Claude in the design workspace, so it picks up the server and your own rules and skills from
there. There's no installer yet; today these are manual steps on my laptop.

## Slide 6 - What it can do today (1 min)

This is version 0.11.0. It has 76 tools.

I won't read them all. The point is that they're the commands we already know. Build: Add Body, panels, extrude,
revolve, loft, sweep, holes, rounds, and since this week Union, to combine bodies into one. Edit: the Steering
Wheel, Replace Face, and a stretch that resizes the whole piece in one go. Repeat: mirror and pattern. Check:
overall size, real overlaps between bodies, gaps. And inspect: it can read any open part without changing it.

Everything in orange is available and tested. The grey one, curved and upholstered shapes, is experimental. It
passes its tests but isn't reliable on real seating yet, so I won't show it today.

## Slide 7 - Live demo 1: build a piece (about 7 min)

Let's see it work.

*[Switch to Solid Edge. Open an existing part.]*

First, something safe. I'll just ask it to read a part.

*[Type: "What's in this part? List the bodies with their sizes in inches."]*

This is read only. Read tools never change anything. It's simply telling us what's in the model.

*[New part, attach the drawing image. Type: "Build this table from the drawing."]*

Now the real thing. I've given it a drawing and one sentence.

*[While it works, narrate:]*
- Right now it's reading the drawing: overall sizes, thicknesses, how the pieces meet.
- Now it's planning the bodies, and it names them the way our BOM does.
- And there they go: the bodies appearing one by one. This is live in Solid Edge, not a video.
- At the end it runs a design check on its own: overall size, any overlaps between bodies.

*[When done:]* There's the part, checked, with a screenshot. And notice it didn't save anything. That's my job.

*[If it's slow:]* It's still reading the drawing. That's actually the slowest part now; Solid Edge itself only
takes seconds.

## Slide 8 - Results (1.5 min)

So how fast is it in general? We've run it through many test cases, and these are typical numbers.

A simple piece, around seven bodies: about a minute and a half from my first message to a checked model.
A larger piece, around twenty bodies: about three and a half minutes, built from the drawing.
And resizing a whole piece used to take 26 separate face moves and four minutes. Now it's one call.

To be honest about where the time goes: Solid Edge does its part in seconds. Most of the time is Claude reading
the drawing.

## Slide 9 - Live demo 2: change it (about 4 min)

Building is half the story. The other half is changing things the way a designer would.

*[Type: "Make the whole piece 64 inches wide."]*

One sentence. The ends slide out and the panels get longer, all in one move.

*[Type: "Move the shelf down 2 inches."]*

That's the Steering Wheel, used the way we'd use it, just from a sentence.

*[Type: "Extend the back panel up to the underside of the top."]*

Notice I didn't give a distance. It's Replace Face: extend up to another face.

*[Type: "Check it for overlaps."]*

And we close with a check, like we always should.

*[If something comes out wrong:]* This is exactly why I check and save myself. Watch: I'll just tell it what's
wrong. *[Describe the fix in plain words.]*

## Slide 10 - How to get good results (1.5 min)

If you use it, here's what makes the difference.

Give it the full spec: overall size, units, thicknesses, reveals, or just attach the drawing.
Use the BOM names, so the model matches the paperwork.
On a bigger piece, ask for the body list first and OK it before anything gets built. Fixing a list is cheaper
than fixing a model.
To change something, describe the change. Don't ask for a rebuild.
Always finish with a check.
And hands off while it works. Don't click in Solid Edge in the middle of a build. You save at the end.

## Slide 11 - Teach it your way (2 min)

Now the part I like most: you can teach it how you work.

There are three layers. At the bottom is the server: 76 fixed tools and the safety rules. It's the same for
everyone, and nothing said in a chat can change it.

On top of that are your rules: a short file in your own workspace with standing rules for every design. For
example, which template to start from, or how to name things.

And then skills. A skill is a folder of instructions, reference sheets and small scripts for one kind of work.
The casegoods skill, for example, knows our standard construction, thicknesses and the order to build in. Claude
loads it automatically when the task matches. And in the panel, each skill has a tick box: untick one, and
Claude doesn't use it.

Teaching it is easy. You say the rule once, in plain words: "From now on, always do it this way." Claude writes it
into your rules or the skill, and every chat after that follows it.

A real example from this week: I said "center the first body on the origin," so pieces stay symmetric when we
resize them later. That's now a rule for every design.

And because the rules live in each designer's own workspace, everyone can tune it to their own way of working
without touching the server.

## Slide 12 - The rules and skills we have today (2 min)

Here's what's actually in place today.

Quick definitions first. A rule is a short "always do this, never do that" line in my workspace file. Claude reads
it at the start of every chat. A skill is a step-by-step recipe for one kind of job, with its standards and small
scripts. Claude loads it only when the job matches, or when I type its name.

The skills on the left. Casegoods and seating for 3D modeling; seating is still learning. Redline, for reviewing a
shop drawing redline task. Spec, for a new product or a spinoff from a designer's spec sheet. One for our project
tracking app. And a measure command for the overall size of the open part. Each one can be ticked on or off in the
panel.

The rules on the right. For shop drawings: "read it" means read it and wait for my question. Design decisions
always come as two or three options. Measurements are zero tolerance, and sizes are always width by depth by
height. Notes use our standard wording, and it never invents a part number. For modeling: the default part
template, the first body centred on the origin with left and right pairs mirrored, and my request is the
permission, so it doesn't stop to ask "shall I?". And the project folders are read-only.

Under all of that sit the server's own safety rules. Those are in the code and can't be switched off. That's the
next slide.

## Slide 13 - Safety (2.5 min)

I know the question on everyone's mind: can it break something in Teamcenter? Here's how it's protected.

One: it never saves. No save, no check-in, no check-out, no revise. Saving into Teamcenter is always the
designer's step.
Two: it only changes what I ask. It works on new, unsaved parts, and on a saved, checked-out part only when I ask
it to change that part. My request is the permission, so there's no extra question. A part that isn't checked out
is always refused.
Three: every change is logged: which tool, what values, which part, what time.
Four: fixed tools only. There's no "run any code" tool, it never starts Solid Edge, and it never touches the
Teamcenter commands.

*[Optional: ask it to change a part that isn't checked out, and show the refusal.]*

## Slide 14 - Limits (2 min)

Now the honest part: what it doesn't do yet.

Under construction: curved seating shapes, which pass the tests but failed on a real sofa, so that's parked.
Editing saved parts I ask it to change, which is tested but has seen little real use. The stretch and union tools,
also new. And packaging: there's no installer, it runs on my laptop with my Claude login.

Not covered, on purpose: assemblies, drawings and dimensions, saving and the Teamcenter library. We still bring
standard parts in with Part Copy ourselves. And it works on synchronous parts only.

Known limits: reading the drawing is the slow part. Deleting curved bodies isn't fully reliable yet. A Solid Edge
session left open for a long time can break lofts, so restart it. And most important: it builds what it reads.
The designer still checks before saving.

On testing: the last full run passed 67 unit tests, 96 of 96 live tests with Teamcenter on, and 300 of 302
offline. The two misses are an old zoom check that no longer applies. The new union tool passed all 13 of its live
checks this week.

## Slide 15 - The ask (1 min, then questions)

So here's what I'm asking for.

Time, to keep developing it on real casegoods jobs alongside my normal work.
A pilot: two or three designers trying it on routine pieces and telling me what breaks.
And a policy check: confirming the company's AI and data rules, and which Claude plan applies, before anyone
else uses it.

That's it from me. Questions? Or give me a piece, and I'll ask Claude to build it.

---

## Quick answers for questions

- **Where does our data go?** The chat and the tool results go to Claude through my login. The model files stay
  on this laptop and in Teamcenter.
- **Can it break a released part?** It can't save, so nothing reaches Teamcenter unless I save it. It only changes
  a saved part when I ask it to, and a part that isn't checked out is always refused.
- **Does it replace designers?** No. It's a fast assistant for the repetitive modeling. I decide, check and save.
- **Can everyone use it?** Not yet. It needs packaging and a Claude account per user. That's part of the ask.
- **How hard is it to set up?** Four manual steps today (slide 5): install the server, one small file to register
  it, the panel's register script, sign in. An installer is part of the packaging work.
- **Is it accurate?** It builds to exact numbers, reports the measured sizes, and the design check flags overlaps.
- **Why not a macro?** A macro builds one fixed piece. This takes any drawing or a sentence, and you can teach it.
