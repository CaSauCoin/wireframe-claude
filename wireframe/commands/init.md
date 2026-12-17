---
description: "Set up WireFrame in this folder: check the servers and apps, connect WireFrameShape's bridge, then make a product project or a design meeting room. Type it in full: /wireframe:init (a bare /init is Claude Code's own)."
argument-hint: "[product name or requirement] [path to wfs-mcp-server] [port]"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/pm" *) Bash("${CLAUDE_PLUGIN_ROOT}/bin/room" *) Skill(wireframe:wireframe-init) Skill(wireframe:room-ops) Read(/${CLAUDE_PLUGIN_ROOT}/**)
---

Load the `wireframe-init` skill and follow it.

The person's words: $ARGUMENTS
