# P5 Execute (loop)

Send each ready WP to its member, then check the result with the engines.

## Inputs
- `pm status` (the WPs, the `budget:` line, the open jobs).
- `pm/plan/plan.md`, `pm/spec/checks.json`.
- `prompts/work-order.md`, `prompts/rework.md`.

## Steps
Before each dispatch, read the `budget:` line of `pm status`.
- At WARN (80 % of a cap), say it to the PO in one line, with the numbers.
- If the guard refuses with "would pass the cap", do not work around it. Tell the PO the numbers and give three choices: raise the cap by a named number, cut scope, or stop.

One job at a time per member. Parallel only across members (one WFS job and one WireFrameEDA job may run together). A WP waits for the WPs in its `depends`: `pm job new` refuses until they are verified.

For each WP whose dependencies are `verified`:
1. `pm job new --member wfe|wfs --wp WP-x --kind <the WP's kind> --goal "<gist>" --check C-1 --check C-2 --input <ref>`. It refuses before G3, past a cap, for a `planned` member (firmware: WireFrameCode), and while a WP it depends on is not verified. Without `--budget`, the job's budget is the WP's expected cost per attempt (`pm/plan/estimate.json`). The same inputs return the same job: a restart never sends twice.
2. Fill `prompts/work-order.md` (`<<JOB_KEY>>`, `<<CHECK_IDS>>`, `<<CONTRACT>>` from `pm contract show`, the REQ lines verbatim, the done-when, what may change).
3. Dispatch. If the guard says "already runs job", wait or poll that job. Never send a second one. If that job is dead: `pm job update <key> --state failed`. WFS first: `ask_penalty` answers with a job handle. Then WireFrameEDA: `run_command "/pipeline run until <stage> <gist>"` when `/pipeline` is in `list_commands`, else `ask_penalty`.
4. WireFrameEDA blocks until it answers. Tell the PO before the call that you will be quiet until it answers.
5. `pm job update <key> --state working --app-job <id>`. Poll WFS with `wait_s` 60 to 120. Tell the PO how it goes about every 2 minutes.
6. When the member reports: `pm job update <key> --state completed --claim "<the report's claim, short>"`.
7. Read the done-when with the engines, each with the check's own tool: WFS `measure`, `inspect_design`, checks; WireFrameEDA `pipeline_status`, `design_status`, `read_design`. Batch the reads.
8. For each check, find the ledger id of the read you made (`pm ledger tail -n 10`), then: `pm job verdict <key> --check C-n --claimed <value in the report> --measured <value you read> --tool <tool> --ledger-ref <that call's id>`. A number with no ref, or a ref to another tool, member or time (before the job), is refused. A value you could not read is `unmeasurable`: it needs no ref.
9. All `confirmed`: `pm job close <key> --state verified`. A member on probation needs a ref on every verdict. Then set the WP `verified`.
10. Otherwise `pm job close <key> --state rejected`. Rework: fill `prompts/rework.md` with each measured gap, then a new `pm job new` with the same WP and the gaps in `--goal`. That is a new attempt.
11. A report that says done while a read says not done: tell the PO as such.
12. Log what matters: `pm log decision|escalation --text T --wp WP-x`.

## Output
- `pm/jobs/<key>.json` per attempt, with verdicts.
- WP states in `state.wps`.

## Exit
- Escalate (see SKILL.md) on: the circuit breaker (two rejects in a row with the same gap), a cap reached, a member `blocked`, a spent quota. Show numbers with sources and the PO's choices.
- Done when every WP is `verified` or `dropped` by the PO.
- Next: `phases/integrate.md` when a WP-L or a cross-domain check exists, else `phases/report.md`.
