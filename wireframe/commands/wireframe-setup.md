---
description: Set up the WireFrame plugin outside meeting rooms: where WireFrameShape's MCP bridge (wfs-mcp-server) is, its window's port, and (only if needed) WireFrameEDA's socket.
argument-hint: "[path to wfs-mcp-server] [port]"
---

The person's words: $ARGUMENTS

1. Call `mcp__plugin_wireframe_room__wireframe_check`. If that tool is not in your list, this folder is a meeting room: rooms keep their settings in `room.json` (`bin/room init --update`); say so and stop.
2. Show the person what each server runs now and the `todo` lines.
3. WireFrameShape, when `wfs` is off or the person wants another build: ask for the absolute path of `wfs-mcp-server`, the bridge their WireFrameShape install put on `PATH` (or inside the app folder on Windows), not a build tree they rebuild; skip it when it is already on `PATH`, or, on a Mac, when `WireFrameShape.app` is in `/Applications` or `~/Applications` (the plugin finds the bridge there by itself; the notice in step 2 names the path it looked at). Only on a Mac with the app somewhere else, ask for the path inside it (`<app>/Contents/MacOS/wfs-mcp-server`). Never guess a path and never search the disk for one unless the person asks you to. Ask whether they start WireFrameShape's window with `--control <port>`; only then set `wfs_port`. Without a port the bridge finds the app itself.
4. WireFrameEDA: the plugin's bridge finds the app's socket itself (`$XDG_RUNTIME_DIR/wireframe/mcp.sock`, else `~/.wireframe/mcp.sock`). Set `wfe_socket` only when the person says WireFrameEDA runs with another runtime folder, and `wfe_bridge` only when they want WireFrameEDA's own `wf-mcp-server` instead of the plugin's bridge (it does not wait for the app).
5. Call `mcp__plugin_wireframe_room__wireframe_setup` with what the person gave (`clear` removes a setting). Report the file it saved.
6. Tell the person to reconnect `wfs` and `wfe` (`/mcp`, then Reconnect) or restart Claude, then run `/wireframe-check`.
