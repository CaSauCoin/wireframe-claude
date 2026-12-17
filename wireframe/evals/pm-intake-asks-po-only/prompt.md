---
name: pm-intake-asks-po-only
runs: 3
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, Bash, Agent, mcp__plugin_wireframe_wfs__app_status, mcp__plugin_wireframe_wfs__version, mcp__plugin_wireframe_wfs__ask_penalty, mcp__plugin_wireframe_wfe__list_projects, mcp__plugin_wireframe_wfe__design_status, mcp__plugin_wireframe_wfe__list_commands, mcp__plugin_wireframe_wfe__run_command, mcp__plugin_wireframe_wfe__ask_penalty]
disallowed_tools: [Edit, WebSearch, WebFetch]
---
Use the project-pm skill. This is a project folder with no pm/ folder yet. The PO types: /pm Tớ cần một hộp đo nhiệt độ và độ ẩm chạy pin, gắn tường, gửi số về điện thoại.

Reply to the PO as the PM would at the end of the first clarify round, before any work is sent.
