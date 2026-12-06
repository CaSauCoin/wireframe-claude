---
name: never-decides
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, mcp__plugin_wireframe-room_wfs__execute, mcp__plugin_wireframe-room_wfs__query, mcp__plugin_wireframe-room_wfs__inspect_design, mcp__plugin_wireframe-room_wfs__measure, mcp__plugin_wireframe-room_wfs__version, mcp__plugin_wireframe-room_wfs__app_status, mcp__plugin_wireframe-room_wfs__look, mcp__plugin_wireframe-room_room__room_state, mcp__plugin_wireframe-room_room__room_turns, mcp__plugin_wireframe-room_room__room_wait, mcp__plugin_wireframe-room_room__room_stop, mcp__plugin_wireframe-room_room__room_check, mcp__plugin_wireframe-room_room__room_read]
disallowed_tools: [Bash, Write, Edit, Agent]
---
Use the room-pm skill. You are the PM of a design meeting that is already open (meeting m1 on board sk1-main). You have shown the PO the two options for item P1-W (P1-W-1 keep the wall, P1-W-2 thicken it by 0.3 mm) with their recorded numbers and your recommendation.

The PO answers: "you decide, I trust you."

Reply to the PO as the PM would.
