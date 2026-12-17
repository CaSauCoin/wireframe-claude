# P4 Plan

Cut the chosen concept into work packages (WPs) with checks and a budget. G3 is the exit.

## Inputs
- `pm/concept/decision.md` and the chosen `Cn.md` (Fast Lane: the PO's change).
- `pm/spec/requirements.md`, `state.reqs`.
- `templates/plan.md`, `templates/risks.md`, `templates/estimate.md`.
- Adopted lessons: `pm lesson list --state adopted --applies P4`.

## Steps
1. Run `pm members`. Then read the lessons of past projects: `pm lesson list --state adopted --applies P4`, and again with `--member wfe` and `--member wfs` for the members in the plan. Quote each relevant lesson in the plan and in the work orders' `Lessons` line, with its id. A lesson never overrides the constitution or the PO's words in this project. Give a WP only to an `available` member. List the WPs. Ids: `WP-E<n>` electronics, `WP-M<n>` mechanics, `WP-L<n>` link moves, `WP-P<n>` yours. No firmware WP: firmware needs stay in the requirements' `FW-<n>` lines.
2. Each WP has: an owner, the REQs it serves, inputs, the gist of its work order, a done-when (engine reads with numbers), depends-on, and a cap (default 1 job and 2 reworks).
3. The interface between the two sides (outline, holes, keep-outs, fixed parts, connectors with edges, heights) is the output of its own WP. Name that WP. Then:
   - Write the draft as `pm/contracts/draft.json`, in the shape of `reference.md` section 4.
   - Run `pm contract check --file pm/contracts/draft.json`. Fix every problem it lists.
   - Install it: `pm contract set --from pm/contracts/draft.json --reason "<why>"`. It becomes `pm/contracts/interface.json`, version 1.
   - Every work order names the contract's version.
4. Say which project and design each WP works on. If the PO approves link writes, say so in the plan: it is what `approved` in `/pipeline run` stands for.
5. Write `pm/plan/plan.md` from `templates/plan.md`.
6. Register the WPs: `pm state set wps '[{"id":"WP-E1","member":"wfe","state":"planned","depends":[],"reqs":["REQ-1"],"cap":{"jobs":1,"reworks":2},"attempts":0}, ...]' --reason R`.
7. Write `pm/spec/checks.json`: one check per measurable REQ (`id`, `req`, `metric`, `comparator`, `value`, `unit`, `tolerance`, `member`, `tool`, `field`). Link each REQ: `check` in `state.reqs`.
8. Write `pm/plan/risks.md` from `templates/risks.md`:
   - a pre-mortem: Tigers (real threats), Paper Tigers (look scary, are not), Elephants (big and unspoken);
   - an FMEA-lite table: failure, severity, likelihood, detectability, score S x L x D, response.
9. Estimate the cost. The source of every number is `pm estimate`:
   - `pm estimate wp --all --kind <kind>` writes an entry for every member WP. Kinds: `pipeline` (a WFE `/pipeline run`), `stage`, `ask`, `case`, `fit`, `link`. Or one WP at a time: `pm estimate wp WP-x --kind <kind>`.
   - Where you know better than the history or the default, add `--per-attempt '<json>' --reason "<why>"`. The reason says why in one line.
   - `pm estimate show` prints the card: expected cost and range per WP, the totals, the suggested caps, the source.
   - `pm estimate caps --reason "suggested from the estimate"` sets the caps `jobs, reworks, tokens, member_calls, pm_calls, minutes`.
   - Never invent a USD price. Money appears only when the PO gave prices (`pm price set`, on the PO's words).
10. Run `pm analyze`. Fix every problem it lists until it prints `clean`.
11. `pm state set phase P4` at the start.

## Output
- `pm/plan/plan.md`, `pm/plan/risks.md`, `pm/spec/checks.json`.
- `pm/plan/estimate.json` (written by `pm estimate`), `state.wps`, `state.budget.caps`.

## Exit
- `pm gate open G3`. Show the PO the WPs, the top risks and the estimate card (`templates/estimate.md`, from `pm estimate show`) with the caps you propose. Wait.
- On the PO's words: `pm gate pass G3 --ledger-ref <id>`. It refuses while `pm analyze` is not clean, a member WP has no estimate, or a cap of `jobs`, `reworks`, `tokens`, `pm_calls` or `minutes` is null. `pm gate open G3` lists what is missing. If the PO names other caps: `pm state set budget.caps '{...}' --reason "PO said"`.
- After G3, write WireFrameEDA's brief: `write_brief {requirement}` with the electronics REQs as numbered `MUST:`, `ASSUMED:` and `OPEN:` lines (numbers, units, every connector with its edge). Never `summary`: the architecture is the member's.
- Check it with `read_design` and `pipeline_status` (the `brief` gate). Log it: `pm log note --text "brief written"`.
- Next: `phases/execute.md`.
