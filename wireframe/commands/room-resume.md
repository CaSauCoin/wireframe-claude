---
description: Rebuild the PM's view of an open meeting after a restart or a compaction, and re-attach to the turns in flight.
argument-hint: "[meeting id]"
---

Load the `room-pm` skill. Then, for the meeting `$ARGUMENTS` (the open one when empty):

1. Read `meetings/<id>/summary.md` in the room folder.
2. Call `meeting.agenda` on `wfs`, and read the recorded turns, options and decisions through it.
3. Call `room_wait` with `wait_s` 5: the conductor re-attaches to the jobs in `running.json` and records turns that ended while you were away. Say plainly what happened to each: recorded, failed (no handle) or still running.
4. If WFS restarted during the meeting, say so: D1's clock is gone, so stack-ups must be run again in a new `stack_up` turn before any option cites them.
5. Tell the PO where the meeting stands and what comes next. Do not continue past a PO stopping point.
