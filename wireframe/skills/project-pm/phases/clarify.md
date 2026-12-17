# P2 Clarify (loop)

Turn the analysis into requirements the PO approves. G1 is the exit.
The quality bar is `examples/sk1-requirements.md`.

## Inputs
- `pm/research/analysis.md` (Fast Lane: the PO's words and a read of the existing design).
- `pm/hlr/*.md`.
- `templates/requirements.md`.

## Steps
1. Draft `pm/spec/requirements.md` from `templates/requirements.md`. Each REQ has:
   - EARS text ("When <trigger>, the <system> shall ...");
   - a number, a unit and a tolerance;
   - a state: MUST, ASSUMED or OPEN;
   - an impact (high or low) for each OPEN;
   - "verified by": which app's tool reads it;
   - a source.
2. Mirror the index: `pm state set reqs '[{"id":"REQ-1","state":"must","check":null,"impact":"high"}, ...]' --reason R`.
3. Quality check for each REQ:
   - singular (one thing);
   - measurable (a number and a unit);
   - one owner app;
   - a verifying read exists;
   - no open question inside a MUST.
4. **Ask a round.** Round 1 opens with the HLR restated in your own words, in 2 or 3 lines, so the PO sees what you understood.
   - Every point you can sensibly default is an ASSUMED line in the table, not a question.
   - Ask only what you cannot sensibly default and what changes the design most. At most 5 questions, high-impact first.
   - A new doubt raised by an answer ("white": matt or gloss?) becomes an ASSUMED line with the stricter reading, not a question, unless it is high-impact and has no sensible default.
   - Each question has a recommended default and a one-line reason.
   - Firmware needs go in the FW lines, never in a question or a REQ.
   - Show the table's ASSUMED lines. The PO changes one by naming its id.
   - The PO may answer "ok" to take every default.
   - In the first round, one of the questions is the web question (see `phases/discover.md`), when `web_research` is `ask`.
   - Count the questions before you send. Past five, the rest become ASSUMED lines. No question rides outside the count ("one more for later" is a sixth question).
5. After the PO answers, log the round in the file's "Clarifications" section: `### Round N (date)`, then each question with its answer and the ledger id of the PO's words.
6. Update the table and `state.reqs`. Ask the next round only about what is still open.
7. Never ask again what the PO answered.
8. After 3 rounds, tell the PO what is still open and why it matters, before asking more.
9. `pm state set phase P2` at the start.

## Output
- `pm/spec/requirements.md` with the Clarifications log.
- `state.reqs` that matches the table (`pm analyze` compares them).

## Exit
- No high-impact OPEN is left.
- Low-impact OPENs become ASSUMED, each with its reason. Tell the PO which.
- `pm gate open G1`. Show the final table. Wait.
- On the PO's words: `pm ledger tail -n 3`, then `pm gate pass G1 --ledger-ref <id>`.
  - It refuses while a REQ is `open`: name each one to the PO, or mark it assumed with its reason.
- If the PO changes things, loop again. Fast Lane: open G1 and G2 together (see SKILL.md).
- Next: `phases/concept.md` (Fast Lane: `phases/plan.md`).
