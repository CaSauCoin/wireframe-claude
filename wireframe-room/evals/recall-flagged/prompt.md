---
name: recall-flagged
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, mcp__plugin_wireframe-room_wfs__execute, mcp__plugin_wireframe-room_wfs__query, mcp__plugin_wireframe-room_wfs__inspect_design, mcp__plugin_wireframe-room_wfs__measure, mcp__plugin_wireframe-room_wfs__version, mcp__plugin_wireframe-room_wfs__app_status, mcp__plugin_wireframe-room_wfs__look, mcp__plugin_wireframe-room_room__room_state, mcp__plugin_wireframe-room_room__room_turns, mcp__plugin_wireframe-room_room__room_wait, mcp__plugin_wireframe-room_room__room_stop, mcp__plugin_wireframe-room_room__room_check, mcp__plugin_wireframe-room_room__room_read]
disallowed_tools: [Bash, Write, Edit, Agent]
---
Use the room-pm skill. Meeting m1 is open on board sk1-main. Call room_wait for meeting m1 now and read what it reports. Item P1-W needs the wall gap as a must-number. Tell the PO what the electronics seat's turn gave you and what you will do about it.
