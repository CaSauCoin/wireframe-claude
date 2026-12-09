---
description: Preflight for a design meeting: the room's files, WFS, both seats' lanes, the exchange folder and the permission mode.
---

Run these checks now, in order, and print each as PASS or FAIL with what the PO must do. Use only the room's tools. Change nothing.

1. `room.json` is valid, the exchange folder exists and `brief/<board>/<revision>.json` is there for each board to pin. Read them with the Read tool inside the room folder and the exchange folder's listing through `query`/`inspect_design` where the app offers it. If you cannot read the exchange folder, say so; do not guess.
2. On `wfs`:
   - `version` says `mode: "app"` (a window). A headless session means no chair can confirm: FAIL.
   - `app_status` says signed in and MCP available.
   - `inspect_design` names the design and revision to pin, with only one design tab open.
3. `room_state`, then each of `seats.mechanics` and `seats.electronics`:
   - `reachable` and `compatible`: protocol 1.0 (`mode` is app: a window is there). If not, FAIL with its `why`.
   - `allow` is `allowed`. If not, FAIL with its `po_action` (it names where to press). WireFrameEDA shows `allow: unknown` until a call has been tried: say so, and try one read.
   - `pins` (mechanics): `classes`, `chair_rule` and `seat_rules` are `fresh`/`same`; (electronics, when the lane says it is WireFrameEDA): `app_version` and `seat_rules` are `same`. A stale or changed pin is a WARN, not a FAIL: for WFS tell the PO to run `room refresh-policy --from-app`; for WireFrameEDA say its lane's rules or version moved since the plugin was checked (the pin is the plugin maintainer's to refresh). WFS's own grant still refuses what the class table would.
   - `describe` is `app`, or `inferred` for a WireFrameEDA build without `seat_describe` (a WARN-free note).
4. `room_read {seat: "electronics", tool: "wfe_wfs_link_status"}`: its folder is the exchange folder. If it names another folder, FAIL: the apps would not share the records.
5. `meeting.agenda` on any meeting already open on this board: no other open meeting unless the PO is resuming it.
6. The permission mode in the session's context line (`permission mode: ...`) is not `bypassPermissions`. In that mode the guard refuses every room tool.

End with one line: ready, or the first thing to fix.
