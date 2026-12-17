# How to write a lesson

A lesson is one rule for the next project. `pm lesson propose` stores it. The PO adopts it with words.

## The rule
- One line, at most 200 characters.
- It starts with an action: "Measure ... after ...", "Estimate ... at ...", "Ask the PO ... at G3", "Brief WFS to ... before ...".
- It adds a step, a check, a question or a brief line. It never removes one.
- Never write "skip", "trust", "no need", "without asking" or "raise the cap". `pm lesson propose` refuses a rule that reads as relaxing the constitution (exit 3).
- Say which phase it applies to (`--applies P4`, up to 8) and, if it is for one member, which (`--member wfs`).

## The kind
| kind | the rule is | example |
|---|---|---|
| `estimate` | how much a kind of job costs | Estimate a WFS case job at 3 attempts when the fit is under 0.5 mm. |
| `check` | a check to add for a kind of WP | Measure the USB wall gap with WFS measure after every case job. |
| `brief` | a line for a member's work orders | Tell WFS to measure the USB wall gap itself before it reports. |
| `ask` | a question to the PO at Clarify or G3 | Ask the PO for a rework allowance at G3 when a WP has a tight fit. |
| `order` | a step before another | Read the connector edge before the case job is sent. |

## The evidence (at most 300 characters)
- Job keys or ledger ids, and the numbers, each with its source. Example: "0b7c1d2e3f405162, -a2, -a3: gap 0.18, 0.24, 0.32 mm (WFS measure); claim 0.30 mm each time".
- The `why` (at most 300 characters): the cost the lesson saves or the failure it stops.
