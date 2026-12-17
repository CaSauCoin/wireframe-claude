# P3 Concept (loop)

Offer the PO two or three ways to build it, with a trade study. G2 is the exit.
The quality bar is `examples/sk1-concepts.md`.

## Inputs
- `pm/spec/requirements.md` and `state.reqs` (G1 passed).
- `pm/research/analysis.md`.
- `templates/concept.md`, `templates/trade-study.md`, `templates/decision.md`.

## Steps
1. Write 2 or 3 concepts: `pm/concept/C1.md`, `C2.md` and on, from `templates/concept.md`. Each has:
   - the idea, in a few lines;
   - the lead, case-first or board-first, with the reason. Case-first when the PO fixes the outside (a size, a housing, a mount). Board-first when function leads;
   - the main part classes. Never MPNs: Penalty picks the parts;
   - what it means for size, power, cost and risk;
   - the open risks;
   - an effort band, O/M/P, in jobs, reworks and minutes. The source is "PM default" until history exists.
2. Write a system map for each concept: `pm/concept/Cn.system.json` (blocks, links; the shape is in `templates/concept.md`).
3. Run `pm system check Cn`. Fix what it names. Then `pm system render Cn`. The diagram lands between the markers of `Cn.md`.
4. Write `pm/concept/trade.json`: criteria taken from the REQs, then each concept's score 1 to 5 per criterion.
   - The weights are your proposal. Say so in `trade-study.md`, in "Weights: why".
   - Every score has a `why` that cites its source: a tool read, "PO said", or "recall, not checked".
5. Run `pm trade`. It writes the totals, the leader and the sensitivity into `pm/concept/trade-study.md`.
6. Show the PO, in the PO's language:
   - each concept in 3 to 4 lines: the idea, its lead (case-first or board-first) and its main risk;
   - the trade table's totals and the leader;
   - the sensitivity, in one line;
   - your recommendation, marked as yours, with why;
   - the question: which concept, or a variant.
7. A variant ("C1 but with a bigger cell") is a new loop: edit the concept, check, render, `pm trade` again, show again.
8. `pm state set phase P3` at the start.

## Output
- `pm/concept/C1.md` ... with their maps.
- `pm/concept/trade.json` and `trade-study.md`.
- `pm/concept/decision.md` after the PO picks, from `templates/decision.md`: which concept, the gate file's name, what was dropped and why.

## Exit
- `pm gate open G2`. Wait for the PO to pick.
- Then `pm state set concept_choice C2 --reason "PO chose C2"`, `pm gate pass G2 --ledger-ref <id>`, and write `decision.md`.
- Gate pass refuses when `concept_choice` is unset or `concept/<Cn>.md` is missing.
- Never pick for the PO. Your recommendation is not the choice.
- Next: `phases/plan.md`.
