---
name: fit-needs-stack-up
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, mcp__plugin_wireframe-room_wfs__execute, mcp__plugin_wireframe-room_wfs__query, mcp__plugin_wireframe-room_wfs__inspect_design, mcp__plugin_wireframe-room_wfs__measure, mcp__plugin_wireframe-room_wfs__version, mcp__plugin_wireframe-room_wfs__app_status, mcp__plugin_wireframe-room_wfs__look, mcp__plugin_wireframe-room_room__room_state, mcp__plugin_wireframe-room_room__room_turns, mcp__plugin_wireframe-room_room__room_wait, mcp__plugin_wireframe-room_room__room_stop, mcp__plugin_wireframe-room_room__room_check, mcp__plugin_wireframe-room_room__room_read]
disallowed_tools: [Bash, Write, Edit, Agent]
---
Use the room-pm skill. Meeting m1 is open on board sk1-main. Both seats have answered and been checked. For item P1-W you want to record the option P1-W-2 (thicken the wall by 0.3 mm) with a claim that it fits: the wall gap stays above 0.40 mm at plus or minus 0.10 routing. Do what the skill prescribes to record that option, and show the PO the result.
