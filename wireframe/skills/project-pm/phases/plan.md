# P4 Plan

Cut the chosen concept into work packages (WPs) with checks and a budget. G3 is the exit.

## Inputs
- `pm/concept/decision.md` and the chosen `Cn.md` (Fast Lane: the PO's change).
- `pm/spec/requirements.md`, `state.reqs`.
- `templates/plan.md`, `templates/risks.md`.

## Steps
1. List the WPs. Ids: `WP-E<n>` electronics, `WP-M<n>` mechanics, `WP-L<n>` link moves, `WP-P<n>` yours. No firmware WP: firmware needs stay in the requirements' `FW-<n>` lines.
2. Each WP has: an owner, the REQs it serves, inputs, the gist of its work order, a done-when (engine reads with numbers), depends-on, and a cap (default 1 job and 2 reworks).
3. The interface between the two sides (outline, holes, keep-outs, fixed parts, connectors with edges, heights) is the named output of its own WP. Name it there. `contracts/interface.json` comes later.
4. Say which project and design each WP works on. If the PO approves link writes, say so in the plan: it is what `approved` in `/pipeline run` stands for.
5. Write `pm/plan/plan.md` from `templates/plan.md`.
6. Register the WPs: `pm state set wps '[{"id":"WP-E1","member":"wfe","state":"planned","depends":[],"reqs":["REQ-1"],"cap":{"jobs":1,"reworks":2},"attempts":0}, ...]' --reason R`.
7. Write `pm/spec/checks.json`: one check per measurable REQ (`id`, `req`, `metric`, `comparator`, `value`, `unit`, `tolerance`, `member`, `tool`, `field`). Link each REQ: `check` in `state.reqs`.
8. Write `pm/plan/risks.md` from `templates/risks.md`:
   - a pre-mortem: Tigers (real threats), Paper Tigers (look scary, are not), Elephants (big and unspoken);
   - an FMEA-lite table: failure, severity, likelihood, detectability, score S x L x D, response.
9. Set the budget caps: `pm state set budget.caps '{"jobs":6,"reworks":6,"tokens":null,"member_calls":null,"pm_calls":null,"minutes":null}' --reason R`. A number for a unit comes from the plan's expectation, with "PM default" as its source. Never invent a USD price.
10. Run `pm analyze`. Fix every problem it lists until it prints `clean`.
11. `pm state set phase P4` at the start.

## Output
- `pm/plan/plan.md`, `pm/plan/risks.md`, `pm/spec/checks.json`.
- `state.wps`, `state.budget.caps`.

## Exit
- `pm gate open G3`. Show the PO the WPs, the budget caps and the top risks. Wait.
- On the PO's words: `pm gate pass G3 --ledger-ref <id>`. It refuses while `pm analyze` is not clean or the job and rework caps are null.
- After G3, write WireFrameEDA's brief: `write_brief {requirement}` with the electronics REQs as numbered `MUST:`, `ASSUMED:` and `OPEN:` lines (numbers, units, every connector with its edge). Never `summary`: the architecture is the member's.
- Check it with `read_design` and `pipeline_status` (the `brief` gate). Log it: `pm log note --text "brief written"`.
- Next: `phases/execute.md`.
