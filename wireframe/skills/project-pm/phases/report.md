# P7 Report

Tell the PO where each requirement stands. G5 is the exit.

## Inputs
- `pm status --json` (REQs, WPs, budget used against caps).
- `pm actuals` (estimate against actual, per WP).
- `pm/jobs/*.json` (verdicts).
- `templates/report.md`.

## Steps
1. Refresh the REQ states from the verdicts and the engines: `pm state set reqs '[...]' --reason R`. A REQ is `met` only on an engine read of this session.
2. Write `pm/reports/NN.md` from `templates/report.md`:
   - a three-line summary;
   - each REQ: met, at risk, not met or not checked, with the number and its source;
   - what changed in each app;
   - decisions waiting;
   - what was spent (step 3);
   - what was not checked, and why;
   - which adopted lessons were used, by id (from the plan's quotes), or "no lessons used";
   - the next step.
3. The spend comes from `pm actuals`. Never estimate it in your head.
   - Table: WP, expected, actual, variance, per unit (tokens, MCP calls, minutes).
   - Each row marked `reason needed` (a unit past 25 % either way) gets a one-line reason. Take it from the jobs and the ledger. If you do not know it, say so.
   - A WP marked `open` is not judged yet.
   - Money only if `pm price show` has the PO's prices. Else say "no prices set".
   - The PM's own Claude tokens are not visible to a plugin: say so and point to `/usage`.
4. Tell the PO in the PO's language. Explain what each number means for the product. Do not just list.
5. `pm gate open G5`. Wait.
6. `pm state set phase P7` at the start.

## Output
- `pm/reports/NN.md`.

## Exit
- The PO accepts: `pm ledger tail -n 3`, then `pm gate pass G5 --ledger-ref <id>`.
- The PO asks for a change: record it as new or changed REQs and go back to `phases/clarify.md` for those REQs only. Then plan, execute and report again for them.
- Next after G5: `phases/retro.md`.
