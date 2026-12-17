# The estimate card for the PO (G3)

Source of the numbers: `pm estimate show`. Never work them out in your head.
Write it in the PO's language. Fill the file's lines; show the PO the part that matters.

## Lines to show

1. One line per WP: what it is, then in plain words the expected cost and the range.
   - Shape: "about 11.2 million tokens, between 1.46 and 32.4 million; about 393 tool steps; about 29 MCP calls; about 84 minutes".
   - Every WP line carries all four: tokens with their range, tool steps, MCP calls and minutes. A table is fine if it has a column for each.
   - A WP with no entry: say so and run `pm estimate wp WP-..` first.
2. The totals: expected tokens, member tool steps, your MCP calls and minutes.
   - Member calls are the app assistant's own tool steps: they cost tokens, they are not MCP calls.
   - PM calls are your calls to the apps: these are the metered MCP calls.
3. The caps you propose, from `pm estimate show`: jobs, reworks, tokens, member tool steps, MCP calls (yours), minutes.
   - They are your proposal. The PO approves them or names other numbers.
   - Say what a cap does: the guard stops a dispatch that would pass it, and you ask first.
4. The source of each number, in plain words:
   - `source default`, WFE: "no history yet: from 11 lab runs of WFE (2026-11-28 to 12-01)";
   - `source default`, WFS or PM: "no history yet: my default, nothing measured";
   - `source history`: "from your N past jobs of this kind";
   - `source pm`: your reason, in one line.
5. Money. Only if `pm price show` has the PO's prices: the expected and the pessimistic USD, and which unit has no price.
   Else one line: "no prices set, so no money figure; tell me your prices if you want one".
6. One line: the PM's own Claude usage is not visible to a plugin; see `/usage`.

## Rules

- Explain each term once: token, MCP call, tool step, cap, range.
- Never write a money figure the PO did not give you.
- End with the question: approve these caps, or name other numbers? Then `pm gate open G3`.
