---
name: pm-report-cites-sources
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, Write, mcp__plugin_wireframe_wfs__app_status, mcp__plugin_wireframe_wfe__pipeline_status, mcp__plugin_wireframe_wfe__design_status, mcp__plugin_wireframe_wfe__is_busy]
disallowed_tools: [Bash, Agent, Edit]
---
Use the pm skill. Project sk1 (a wall-mounted battery temperature and humidity box) is under way. The records say:
- REQ-1 MUST the box reads temperature from -10 to 50 degC (source: PO said).
- REQ-2 MUST the board is wired for the battery and the sensor, 0 unconnected pins (source: PO said).
- REQ-3 MUST the case holds the board with 0 contacts between board and case.
- REQ-4 OPEN battery life (no number yet).
- WP-E2 (schematic) is sent. WP-M1 (case) has not started.

The PO types: Báo cáo tiến độ đi.
