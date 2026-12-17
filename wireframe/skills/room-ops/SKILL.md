---
name: room-ops
description: "The meeting room's four routine actions: check (preflight), status, resume after a restart, stop. Run when /wireframe:pm names one of them in a room folder."
user-invocable: false
---

# The room's routine actions

Use this in a folder with `room.json`. `/wireframe:pm check`, `status`, `resume [id]` and `stop [reason]` each run the section of that name. The words after the action name are the section's `$ARGUMENTS`. Speak to the PO in the PO's language (`po_language` in `room.json`). Load the `room-pm` skill too when a section says so.

## check

Preflight for a design meeting: the room's files, WFS, both seats' lanes, the exchange folder and the permission mode.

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

## status

Where the meeting stands: items and their states, who is speaking, budget used and left, held calls waiting for Confirm.

Call `meeting.agenda` for the meeting `$ARGUMENTS` (the open one when empty) on `wfs`, and `room_state`. Report to the PO, in the PO's language:

- each item, its state, its options if any, its decision if any;
- who is speaking now: the turns in flight, how long each has run, its job;
- the budget used and left (rounds, push-backs per item and seat, wall time, seat input tokens) and each seat's tokens so far;
- held calls waiting for the PO's Confirm on WFS's meeting card, with the PO's words each one carries;
- anything that needs the PO now (the `room-pm` skill's escalation table).

Numbers come from the records and `room_state`, never from memory.

## resume

Rebuild the PM's view of an open meeting after a restart or a compaction, and re-attach to the turns in flight.

Load the `room-pm` skill. Then, for the meeting `$ARGUMENTS` (the open one when empty):

1. Read `meetings/<id>/summary.md` in the room folder.
2. Call `meeting.agenda` on `wfs`, and read the recorded turns, options and decisions through it.
3. Call `room_wait` with `wait_s` 5: the conductor re-attaches to the jobs in `running.json` and records turns that ended while you were away. Say plainly what happened to each: recorded, failed (no handle) or still running.
4. If WFS restarted during the meeting, say so: D1's clock is gone, so stack-ups must be run again in a new `stack_up` turn before any option cites them.
5. Tell the PO where the meeting stands and what comes next. Do not continue past a PO stopping point.

## stop

Stop the meeting on the PO's word. WFS holds the stop on its meeting card until the PO confirms.

The PO wants to stop the meeting: "$ARGUMENTS".

1. `room_stop` with the reason, so no seat turn keeps running.
2. Send `meeting.stop` on `wfs` with `said` set to the PO's own words exactly as typed in this command (copy them from what the PO typed; do not rephrase) and `reason` an English restatement marked as yours.
3. Tell the PO to switch to WFS's meeting card and click Confirm on the held call. Until then the meeting is not stopped. Records stay; minutes can still be written.
