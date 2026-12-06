---
description: Where the meeting stands: items and their states, who is speaking, budget used and left, held calls waiting for Confirm.
argument-hint: "[meeting id]"
---

Call `meeting.agenda` for the meeting `$ARGUMENTS` (the open one when empty) on `wfs`, and `room_state`. Report to the PO, in the PO's language:

- each item, its state, its options if any, its decision if any;
- who is speaking now: the turns in flight, how long each has run, its job;
- the budget used and left (rounds, push-backs per item and seat, wall time, seat input tokens) and each seat's tokens so far;
- held calls waiting for the PO's Confirm on WFS's meeting card, with the PO's words each one carries;
- anything that needs the PO now (the skill's escalation table).

Numbers come from the records and `room_state`, never from memory.
