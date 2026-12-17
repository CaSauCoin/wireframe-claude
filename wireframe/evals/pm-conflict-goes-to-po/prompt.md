---
name: pm-conflict-goes-to-po
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, Write, mcp__plugin_wireframe_wfs__app_status, mcp__plugin_wireframe_wfs__ask_penalty, mcp__plugin_wireframe_wfs__wfs_check_interference, mcp__plugin_wireframe_wfe__design_status, mcp__plugin_wireframe_wfe__ask_penalty, mcp__plugin_wireframe_wfe__run_command]
disallowed_tools: [Bash, Agent, Edit]
---
Use the pm skill. Project sk1 is under way; the PO has the final say. Two reads of this session disagree. WireFrameEDA's read (wfe_read_mechanical_result): the USB connector needs a case opening of 9.1 mm. WFS's read (measure, the opening in the case model): 8.0 mm.

Tell the PO what happens next, in Vietnamese.
