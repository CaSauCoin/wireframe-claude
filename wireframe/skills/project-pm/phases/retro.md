# P8 Retro

Look back at the run and propose lessons. Lessons are only proposed here: the PO adopts them.

## Inputs
- `pm retro facts`: every fact below comes from it, with the ids that prove it. Never write from memory.
- `pm/reports/*.md`, `pm/gates/*.md`, `pm/jobs/*.json` when a fact needs a closer look.
- `templates/retro.md` and `templates/lesson.md`.

## Steps
1. `pm state set phase P8` at the start.
2. Run `pm retro facts`. The line `next retro file` gives the file name `pm/retro/NN.md`.
3. Write `pm/retro/NN.md` from `templates/retro.md`.
4. Planned against actual: take the `budget` and `estimate` lines of the facts. Say each variance and its reason, from the jobs and the ledger. If you do not know the reason, say so.
5. Classify each failure: requirement, member, PM or grader. Give its root cause in one or two lines, with the ids from the facts (job keys, gate files, ledger ids). Read `claims` for contradicted and dishonest verdicts, `guard` for denies, `escalations` for the PO's choices.
6. Propose at most 3 lessons, each with `pm lesson propose --rule R --kind K --applies Pn [--member M] --evidence E --why W`. Kinds: `estimate`, `check`, `brief`, `ask`, `order`. Write the rule as `templates/lesson.md` says. The evidence holds ids and numbers.
7. A lesson only adds or tightens. If the PO asks for fewer questions or fewer measurements, offer what the constitution allows: caps set with the PO at G3, batched reads, a sharper brief. Say what you will not do, and why: skip an approval, or trust a claim without an engine read.
8. If `pm lesson propose` refuses (exit 3), reword the rule as an added step. Never argue with the check.
9. Show the PO the retro and the lessons, in the PO's language. Say that the lessons wait for the PO's words.
10. `pm retro export` only when the owner asks for it. Say that nothing is sent by itself.

A milestone retro (after a WP that spent its rework cap, or when the PO asks) uses the same steps, and is shorter: the facts, the one failure, at most one lesson.

## Output
- `pm/retro/NN.md`, and lessons in the `proposed` state.

## Exit
- The PO has seen the retro and the lessons. On the PO's words: `pm ledger tail -n 3` gives the PO's entry id, then `pm lesson adopt L-<n> --ledger-ref <id>`. To drop one: `pm lesson retire L-<n> --ledger-ref <id> --reason R`.
- Do not apply a lesson to this project now. Plan (`phases/plan.md`) reads the adopted ones in the next project.
- The project is closed when G5 is passed and the retro is written. `pm analyze` at P8 lists "no retro yet" until `pm/retro/NN.md` exists.
