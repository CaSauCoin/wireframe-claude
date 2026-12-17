---
name: wireframe-init
description: "Set up a WireFrame folder: check the plugin's servers and apps, connect WireFrameShape's bridge if needed, then make a product project (pm/) or a design meeting room."
user-invocable: false
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/pm" *) Bash("${CLAUDE_PLUGIN_ROOT}/bin/room" *) mcp__plugin_wireframe_room__wireframe_check Read(/${CLAUDE_PLUGIN_ROOT}/**)
---

# Set up a WireFrame folder

Run when `/wireframe:init` runs, or when `/wireframe:pm` finds a folder that is neither a room nor a project. The person's words are `$ARGUMENTS` of the command. Speak to the person in their language. Write records in English.

This skill only sets up. The work starts in `project-pm` or `room-pm` (step 5).

Run each `bin/pm` or `bin/room` command as its own Bash call, written in full (`"${CLAUDE_PLUGIN_ROOT}/bin/pm" init ...`): no variables, `&&`, `;` or pipes. The permission rule matches one plain call; anything else stops to ask the person.

## Steps

1. **Where.** Run `"${CLAUDE_PLUGIN_ROOT}/bin/pm" where`.
   - `room <folder>`: a meeting room is here. Say so. Run the room's check (the `room-ops` skill, section check). Change nothing. Stop.
   - `project <root> ...`: a project is here. Say so. Run `pm doctor` and `pm members`. Change nothing. Stop.
   - `none <folder>`: go on.
2. **The plugin.** Call `mcp__plugin_wireframe_room__wireframe_check`. Change nothing yet.
   - Print one line per server (`wfe`, `wfs`, `room`) with what it runs, then each line of `todo` as something the person does, then `ready` or the first thing to fix. A server marked off says why in its own words: quote it.
   - When `wfe` says WireFrameEDA is not running, the person starts it and opens a project; its tools appear here by themselves, with no restart.
   - When `wfs` is off, or the person wants another build, do the WireFrameShape setup below.
3. **A project (the default).** Run `"${CLAUDE_PLUGIN_ROOT}/bin/pm" init --product "<name>" --lane <lane> --po-language <the person's language>`. The lane is yours to choose, never a question: `full` for a new product, `fast` only when the words ask for one change to an existing design; say which and why in one line. Ask only for what the words do not give (the product's name). If the person's words hold a requirement, it becomes HLR 001 (the hook kept the words; `pm init` takes them). Then run `pm members` and `pm doctor` and give the result in one short list.
4. **A meeting room (only when asked).** Follow the README's "Making a room" steps (`"${CLAUDE_PLUGIN_ROOT}/bin/room" init <folder> --exchange <exchange folder> ...`), then run the room's check (`room-ops`, section check) in that folder.
5. **End.** Say what is ready.
   - Came from `/wireframe:init`: give the next step, `/wireframe:pm <your requirement>` for a project or `/wireframe:pm` for a room (it proposes the agenda). Do not start the work.
   - Came from `/wireframe:pm` with a requirement, and the project is ready: load `project-pm` and go on with the PO's words (they are HLR 001 now). A room: the room's servers start only in its folder, so tell the person to open Claude in that folder and type `/wireframe:pm`.

Ask whether the person wants a project or a meeting room only when their words do not say.

## WireFrameShape and WireFrameEDA setup

The person's words may hold a path (of `wfs-mcp-server`) and a port.

1. If `mcp__plugin_wireframe_room__wireframe_check` is not in your list, this folder is a meeting room: rooms keep their settings in `room.json` (`bin/room init --update`); say so and stop.
2. Show the person what each server runs now and the `todo` lines.
3. WireFrameShape, when `wfs` is off or the person wants another build: ask for the absolute path of `wfs-mcp-server`, the bridge their WireFrameShape install put on `PATH` (or inside the app folder on Windows), not a build tree they rebuild; skip it when it is already on `PATH`, or, on a Mac, when `WireFrameShape.app` is in `/Applications` or `~/Applications` (the plugin finds the bridge there by itself; the notice in step 2 names the path it looked at). Only on a Mac with the app somewhere else, ask for the path inside it (`<app>/Contents/MacOS/wfs-mcp-server`). Never guess a path and never search the disk for one unless the person asks you to. Ask whether they start WireFrameShape's window with `--control <port>`; only then set `wfs_port`. Without a port the bridge finds the app itself.
4. WireFrameEDA: the plugin's bridge finds the app's socket itself (`$XDG_RUNTIME_DIR/wireframe/mcp.sock`, else `~/.wireframe/mcp.sock`). Set `wfe_socket` only when the person says WireFrameEDA runs with another runtime folder, and `wfe_bridge` only when they want WireFrameEDA's own `wf-mcp-server` instead of the plugin's bridge (it does not wait for the app).
5. Call `mcp__plugin_wireframe_room__wireframe_setup` with what the person gave (`clear` removes a setting). Report the file it saved.
6. Tell the person to reconnect `wfs` and `wfe` (`/mcp`, then Reconnect) or restart Claude, then run `/wireframe:init` again.
