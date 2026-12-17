---
description: "Where the project stands: each requirement and work package, jobs running, decisions waiting, budget used and left."
---

Load the `project-pm` skill. Read `pm/requirements.md`, `pm/plan.md`, the journal and the reports, and the apps' reads (WireFrameEDA `is_busy`, `pipeline_status`, `design_status`; WFS `app_status`, `ask_penalty {job, wait_s: 0}` for a job the journal shows running, which only reads its state). Report to the PO, in the PO's language:

- each requirement and its state, each work package and its state;
- jobs running now and how long each has run;
- decisions waiting for the PO, and any escalation of the skill's table;
- the budget used and left, against the plan's caps.

Numbers come from the records and the apps' reads, each with its source. This command changes nothing: it writes no file, starts no job and sends no work order.
