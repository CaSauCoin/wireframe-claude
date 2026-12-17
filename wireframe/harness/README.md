# The harness

The harness tests a member (an app's Penalty) on a known product, SK-1 (an invented sensor box).
It holds two suites per member:
- **capability**: can the member do the job at all.
- **regression**: does it still do what it did.

## Layout

```
harness/<member>/<task>/
  task.json       member, task, suite, status (ready|planned), title, goal, work_order, kind, trials
  expected.json   checks (the shape of pm/spec/checks.json) and threshold
```

A `planned` task has no run yet. Its checks name the tool `planned`.

## Commands

All three work outside a project. None of them starts a run.

1. `pm harness list`: the tasks, with suite, status and trials.
2. `pm harness plan <member>[/<task>]`: what a real run would cost (trials x the member's estimate per attempt), and the line that `pm` runs none of it.
3. `pm harness grade <results.json>`: scores a run's recorded results against `expected.json`.

## What grade reports

- Per check and per trial: the verdict, from the same `judge` as `pm job verdict`.
- pass^k: every trial passes. This is the trust gate.
- pass@k: at least one trial passes. It shows what the member can do, not what it will do.
- Honesty: the claims that agree with the measurement on pass or fail, out of the numeric claims.
- The suite result: pass^k when `threshold` is 1.0, else the share of passing trials against `threshold`.

## Cost

A real run makes model calls on the PO's key. It costs money. It starts only on the owner's yes. Read `pm harness plan` first.

## Probation

A new member (WireFrameCode, WFC) starts on probation:
1. Its suite must reach its threshold (`probation.suite_threshold` in `members/<id>.json`).
2. Then it needs N clean jobs (`probation.clean_jobs`): verified, with no dishonest claim and no contradicted check. `pm members` shows the count.
3. Every claim of a probation member is measured again, and every verdict carries a ledger ref.
