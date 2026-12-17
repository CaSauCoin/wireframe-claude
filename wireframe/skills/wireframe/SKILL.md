---
name: wireframe
description: Working in WireFrameEDA (schematics, parts, PCB layout) and WireFrameShape (parametric 3D CAD, enclosures) through the WireFrame plugin, and carrying a design between the two. Use when the person asks to design, check or change a board or a mechanical part, fit a board in a case, or link the two apps, in a folder that is not a meeting room.
---

# WireFrameEDA and WireFrameShape from Claude

The plugin starts one server per app. Each tool's name carries its server:

- `mcp__plugin_wireframe_wfe__<tool>`: **WireFrameEDA**, the person's open project, at the grant the app gives this client.
- `mcp__plugin_wireframe_wfs__<tool>`: **WireFrameShape**, the window when it runs, else a headless session.
- `mcp__plugin_wireframe_room__<tool>`: outside a meeting room only `room_state`, `wireframe_check` and `wireframe_setup`. In a folder with `room.json` it is the meeting's conductor: follow the `room-pm` skill there, not this one.

## A product to build

A whole device, or work for both apps: use `/pm` (the `project-pm` skill). It plans the project, hands the work to each app's Penalty, checks the results with the engines and reports to the person. This skill is for work the person asks Claude to do itself.

## When a server has no tools

- `wfe` lists nothing: WireFrameEDA is not running. Ask the person to start it and open the project. Its tools appear by themselves when it is up (the bridge tells Claude the list changed); do not ask them to restart Claude.
- `wfs` lists nothing: its MCP bridge (`wfs-mcp-server`) is not found or set up. It is looked for on `PATH` and, on a Mac, in `WireFrameShape.app` in `/Applications` and `~/Applications`; the notice names where. Run `/wireframe-setup`.
- `/wireframe-check` says what each server runs and what is missing.

## WireFrameEDA: you are the captain

- Before anything else call `read_guide {"topic": "start_here"}`, and read each stage's guide before that stage: they say what good looks like in this app. The app's own server instructions say the same; they are not shown when WireFrameEDA opened after Claude, so read the guide either way.
- `design_status` says whether the board is done; `read_design` reads it. A usual order: `read_design` -> `submit_bom` -> `bind_part` / `confirm_parts` -> `read_design` with pins -> `submit_netlist` -> `submit_blocks` -> `place_schematic` -> `update_pcb` -> `call_tool` for the board and layout engines (`list_design_tools`) -> `revise_design` or `edit_schematic` for changes -> `save_design`.
- Penalty, the app's own agent, is your co-pilot: hand it bounded jobs with `ask_penalty`, check what it reports against the measured change that comes back, and overrule it when you disagree.
- Look at the work after every stage (`view_sheet`, `view_placement`, `view_board`). Every write passes the same checks as Penalty's, is one undo step, and is recorded against this client.
- A long tool continues as a job: poll `job_status`, do not start it again.

## WireFrameShape

- For anything beyond one primitive call `skill_reference {"skill": "wireframeshape-modeling"}` first, then `wfs_get_project_digest {}` and `inspect_design {"measure": false}`.
- Work out the numbers first, build in a few `batch` calls, `measure` after each stage and compare with your numbers. Open a turn (`edit.turn.begin` / `edit.turn.end`) around the person's request so it is one undo step.

## Between the two apps

1. Check the link in both apps first: `wfe_wfs_link_status` (WireFrameEDA) and `wfs_wfe_link_status` (WireFrameShape) must name the same exchange folder. If they do not, tell the person; do not move files yourself.
2. Board to case: `wfe_export_snapshot` in WireFrameEDA, then `wfs_import_wfe_snapshot` in WireFrameShape (outline, holes, connectors, tall parts). `wfe_export_bom` sends the parts list.
3. Case to board: `wfs_sync_to_wfe` in WireFrameShape, then `wfe_read_mechanical_result` in WireFrameEDA (fit, keep-outs, clearances).
4. While one side changes the shared files, hold the link lock (`wfe_link_lock` / `link_lock`) and release it after.
5. A number crossing the link comes from an engine call of this session (a measure, a check, the snapshot), never from memory. Say which call.

## Ask the person only what they alone know

Budget, the case they want, preferences and trade-offs. Everything the apps can measure, measure. For a decision that needs both apps' Penalties at one table, with records, use a meeting room (`bin/room init`, then `/room` there).
