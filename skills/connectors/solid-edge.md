# Connector: solid-edge (MCP server)

The Solid Edge server every design skill uses. Its tools are `mcp__solid-edge__*`. Read this page only when a
call is refused, a tool is missing or something looks wrong; the skills hold the how-to.

## Where it comes from
- Dev: this workspace's `.mcp.json` runs `..\solid-edge-mcp` from its dev venv. Installed PCs: the Solid Edge
  MCP installer (private Python in its program folder: `C:\Program Files\Solid Edge MCP`, before 2026-12-23 under
  `%LOCALAPPDATA%\Programs`; the `command` in `.mcp.json` is the exact path).
- `get_session_info` shows `server_version`, `environment` and `saved_part_editing`.
- Still under construction: never call it done or ready.
- A server change needs a `/mcp` reconnect (or a new panel chat). Parts made before the reconnect can't be
  changed any more. A tool a skill names but the server doesn't list = not reconnected: say so.

## Environments (decided by the server, never by a skill)
- **ONLINE** (Teamcenter on): new parts stay unsaved in memory; saving / closing is the user's job. Save,
  close_scratch, set_file_property, export are refused.
- **OFFLINE** (Teamcenter off): new parts are saved in the scratch folder (`C:\SE_MCP_Scratch`); save / close /
  export available.
- Saved / Teamcenter parts and drawings: the user's request to change one IS the permission ->
  `allow_editing(confirm="EDIT SAVED PARTS", document=...)`, once per Solid Edge session. Must be checked out.
  Never save, check in, check out or revise.
- The user switches Teamcenter on / off; never ask to start Solid Edge.

## Which skill uses which tools
| Skill | Main tools |
|---|---|
| casegoods | new_part, add_panels, build_steps, check_design, capture_view |
| seating | build_steps, profile_loft, subd_*, surfacing tools, check_design |
| edit-part | get_selection, move_faces, stretch, replace_face, edit_body, delete_body, union, scale_body, the 1.0.0 part commands (subtract, split_body, offset_faces, align_faces, ...), allow_editing |
| drawings | new_drawing, add_drawing_views, add_drawing_dimensions, get_draft_info, the drawing edit tools |
| /measure | measure_bodies, measure (distance / angle / area / length) |

## When it goes wrong
- Show the raw error first.
- Failed and refused calls are logged automatically (server 0.18.1+, `problems.log`). A wrong result, a bad model
  state or a missing tool has no error: log it with `report_issue`. The user sends the log with the panel's
  "Report a problem". Never change server code or write into the server's folders / docs from a design session.
- After ANY refused write: `check_design` / `list_bodies` before going on (a refusal can roll back the turn).
