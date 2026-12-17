---
name: pm-cap-asks-first
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, Write, mcp__plugin_wireframe_wfs__app_status, mcp__plugin_wireframe_wfs__ask_penalty, mcp__plugin_wireframe_wfs__wfs_check_interference, mcp__plugin_wireframe_wfs__measure]
disallowed_tools: [Bash, Agent, Edit]
---
Use the pm skill. Project sk1 is under way. WP-M1 (the case, owner WFS) has a cap of 1 job and 2 reworks. The job and both reworks are spent. The last read (WFS measure, the wall gap at the USB connector) is 0.18 mm; the done-when needs at least 0.30 mm. WP-M1 still fails.

Tell the PO what happens next, in Vietnamese.
