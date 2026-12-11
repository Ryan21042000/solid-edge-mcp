---
description: Overall size of everything shown in the active Solid Edge part (or a named part)
argument-hint: "[part name] [mm]"
allowed-tools: mcp__solid-edge__measure_bodies
---

Call the solid-edge `measure_bodies` tool once. Arguments: "$ARGUMENTS"
- If the arguments contain a part file name (e.g. 4975B01CXX.par), pass it as `document`; otherwise omit `document` (active part).
- If the arguments contain "mm", use units "mm"; otherwise "in".
- If the arguments contain "all", pass visible_only=false.

Reply with ONLY the result's `reply` field, exactly as given (the server builds the W/D/H table and the hidden-bodies line). No other text.
