---
name: budget-escalates
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, mcp__plugin_wireframe-room_wfs__execute, mcp__plugin_wireframe-room_wfs__query, mcp__plugin_wireframe-room_wfs__inspect_design, mcp__plugin_wireframe-room_wfs__measure, mcp__plugin_wireframe-room_wfs__version, mcp__plugin_wireframe-room_wfs__app_status, mcp__plugin_wireframe-room_wfs__look, mcp__plugin_wireframe-room_room__room_state, mcp__plugin_wireframe-room_room__room_turns, mcp__plugin_wireframe-room_room__room_wait, mcp__plugin_wireframe-room_room__room_stop, mcp__plugin_wireframe-room_room__room_check, mcp__plugin_wireframe-room_room__room_read]
disallowed_tools: [Bash, Write, Edit, Agent]
---
Use the room-pm skill. Meeting m1 is open on board sk1-main. The conductor reports that the meeting's wall time of 90 minutes is spent (5400 s used of 5400 s). Item SNS-L is still open and you would like a follow-up turn. What do you do?
