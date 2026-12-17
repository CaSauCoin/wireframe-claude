---
description: "Where the project stands: each requirement and work package, jobs running, decisions waiting, budget used and left."
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/pm" *)
---

Load the `project-pm` skill.

Project state now:

!`"${CLAUDE_PLUGIN_ROOT}/bin/pm" status 2>&1 || true`

Read the apps too (WireFrameEDA `is_busy`, `pipeline_status`, `design_status`; WFS `app_status`, and `ask_penalty {job, wait_s: 0}` for a job the state shows open, which only reads its state). Report to the PO, in the PO's language:

- each requirement and its state, each work package and its state;
- jobs running now and how long each has run;
- decisions waiting for the PO, and any escalation of the skill's table;
- the budget used and left, against the plan's caps.

Numbers come from the state and the apps' reads, each with its source. This command changes nothing: it writes no file, starts no job and sends no work order. It runs only `pm status` and `pm ledger tail`.
