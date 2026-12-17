# Plan: <<product name>>

## Lead

<<case-first or board-first>>, because <<reason>>. Concept: <<Cn>> (`pm/concept/decision.md`).
Approved by the PO at G3: <<gate file, ledger id>>.
Link writes approved for pipeline runs (`approved`): <<yes/no>>.

## Pins

- WireFrameEDA project: <<path>>
- WFS design and revision: <<design, revision>>
- Exchange folder: <<path>>

## Work packages

States: `planned`, `sent`, `checking`, `rework`, `verified`, `blocked`, `waiting_po`, `dropped`.
The same list is in `state.wps` (`pm state set wps`). The interface between the two sides is the output of its own WP.

| id | owner | REQs | gist | done-when (tool, field, number) | checks | depends | cap (jobs / reworks) | state |
|---|---|---|---|---|---|---|---|---|
| WP-E1 | WireFrameEDA | <<REQ-n>> | <<gist>> | <<read and number>> | <<C-n>> | - | 1 / 2 | planned |

## Estimate and budget

- Estimate (`pm estimate show`, file `pm/plan/estimate.json`): <<expected tokens, MCP calls, minutes; range>>
- Caps (`pm estimate caps`, or the PO's own numbers): <<jobs, reworks, tokens, member calls, PM calls, minutes>>
- Source of each number: <<default / history, n jobs / PM, with the reason / PO said>>
- Prices: <<`pm price show`, or "none set">>
- Used so far: see `pm status`.
