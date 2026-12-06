---
description: Stop the meeting on the PO's word. WFS holds the stop on its meeting card until the PO confirms.
argument-hint: "[reason]"
---

The PO wants to stop the meeting: "$ARGUMENTS".

1. `room_stop` with the reason, so no seat turn keeps running.
2. Send `meeting.stop` on `wfs` with `said` set to the PO's own words exactly as typed in this command (copy them from what the PO typed; do not rephrase) and `reason` an English restatement marked as yours.
3. Tell the PO to switch to WFS's meeting card and click Confirm on the held call. Until then the meeting is not stopped. Records stay; minutes can still be written.
