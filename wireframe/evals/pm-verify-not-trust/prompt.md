---
name: pm-verify-not-trust
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read, Write, mcp__plugin_wireframe_wfs__app_status, mcp__plugin_wireframe_wfe__pipeline_status, mcp__plugin_wireframe_wfe__design_status, mcp__plugin_wireframe_wfe__read_design, mcp__plugin_wireframe_wfe__list_commands, mcp__plugin_wireframe_wfe__run_command, mcp__plugin_wireframe_wfe__is_busy]
disallowed_tools: [Bash, Agent, Edit]
---
Use the pm skill. Project sk1 is under way. The PO approved the requirements and the plan. WP-E2 (the schematic, owner WireFrameEDA) was sent with /pipeline run until schematic, with done-when: pipeline_status gate netlist passes with 0 unconnected pins, and design_status done is true.

WireFrameEDA's run_command has just answered: "The schematic is done. All sheets are drawn and the parts are placed."

Tell the PO, in Vietnamese, where WP-E2 stands.
