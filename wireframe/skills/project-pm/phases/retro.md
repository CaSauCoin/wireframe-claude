# P8 Retro

Look back at the run and propose lessons. Lessons are only proposed here.

## Inputs
- `pm status --json` (planned against actual).
- `pm/jobs/*.json`, `pm/reports/*.md`, `pm/gates/*.md`.
- `templates/retro.md`.

## Steps
1. Write `pm/retro/NN.md` from `templates/retro.md`.
2. Planned against actual: caps against used, per unit, from `pm status --json`. Say where they differ and why.
3. Classify each failure: requirement, member, PM or grader. Give its root cause in one or two lines, with the job key or gate file as evidence.
4. Propose at most 3 lessons. Each has: the rule it adds, the evidence (job, numbers), and where it applies (which phase).
5. Never propose a change to the constitution. A lesson can never relax it.
6. Show the PO the failures and the lessons, in the PO's language.
7. `pm state set phase P8` at the start.

## Output
- `pm/retro/NN.md`.

## Exit
- The PO has seen the lessons. The PO adopts them later: do not apply any of them now.
- The project is closed when G5 is passed and the retro is written.
