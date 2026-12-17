# Requirements: <<product name>>

- Date: <<date>>
- HLR: `pm/hlr/<<NNN>>-<<date>>.md` (the PO's words, verbatim)
- Analysis: `pm/research/analysis.md`

## Requirements

Kinds: function, electrical, mechanical, environment, cost, quantity, schedule, compliance.
Each REQ is one EARS line: "When <trigger>, the <system> shall <response>", with a number, a unit and a tolerance.
`MUST` has a number and a unit. `ASSUMED` was decided for the PO and says why. `OPEN` is a question and has an impact (high or low).
"Verified by" names the app's tool that reads it.

| id | kind | state | impact | EARS text with number, unit, tolerance | verified by | source |
|---|---|---|---|---|---|---|
| REQ-1 | <<kind>> | <<MUST>> | - | <<text>> | <<app, tool, field>> | <<PO said / assumed because ... / recall, not checked>> |

## Firmware (not available)

WireFrameCode is not available. These needs are listed so nothing is lost; they are not REQs and are never promised.

| id | need | for |
|---|---|---|
| FW-1 | <<what the firmware must do>> | <<REQ-n it serves>> |

## Clarifications

One block per round. Each question with its answer and the ledger id of the PO's words.

### Round 1 (<<date>>)

- Q1 <<question>> Default: <<proposal>>. A: <<answer>> (ledger <<id>>)
