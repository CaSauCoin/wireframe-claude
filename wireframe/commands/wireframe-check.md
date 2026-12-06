---
description: Check the WireFrame plugin in this folder: what its servers run, whether WireFrameEDA and WireFrameShape answer, and what is still to do.
---

Call `mcp__plugin_wireframe_room__wireframe_check`. Change nothing.

- If that tool is not in your list, this folder is a meeting room (it has `room.json`): say so and run the room's own checks with `/room-check` instead.
- Otherwise print one line per server (`wfe`, `wfs`, `room`) with what it runs, then each line of `todo` as something the person does, then `ready` or the first thing to fix. A server marked off says why in its own words: quote it.
- When `wfe` says WireFrameEDA is not running, the person starts it and opens a project; its tools appear here by themselves, with no restart.
- When `wfs` is off, offer `/wireframe-setup`.
