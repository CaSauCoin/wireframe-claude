# P6 Integrate

Move the design between the apps, check the fit, and put each conflict to the PO.

## Inputs
- `pm status`; the WPs named `WP-L<n>`.
- `pm/plan/plan.md`.
- `templates/meeting-request.md`.

## Steps
1. Move the design with the link tools a `WP-L` names. Hold the lock while one side writes (the `wireframe` skill's "Between the two apps" steps).
2. Log each move: `pm log link --text "<what moved, which tool>" --wp WP-L1`.
3. Check the fit: WFS `wfs_check_clearance` and `wfs_check_interference`, and WireFrameEDA `wfe_read_mechanical_result`. Each number carries its tool.
4. A conflict between the sides (a number differs beyond its tolerance) is a G4 decision. For each one:
   - `pm gate open G4 --reason "<the question>"`.
   - Show both sides' numbers with their sources and 2 or 3 options. Mark your recommendation as yours, if you have one.
   - The PO chooses. Then `pm ledger tail -n 3` and `pm gate pass G4 --ledger-ref <id>`.
   - Log it: `pm log decision --text "<the choice>" --ledger-ref <id>`.
   - Open G4 again for the next decision.
5. A change to the interface contract after G3 is a G4 decision. Show the PO the change and what it does to each side (the numbers, with their tools). On the PO's words: `pm contract set --from <file> --reason R --ledger-ref <po id>`. Then log it with `pm log decision`. Work orders already sent name the old version: tell each member the new one.
6. A change beyond the HLR in cost, layers, size, look, safety or a regulated item is a G4 decision too.
7. When both members must argue it on the record, write `pm/meeting-request-<NN>.md` from `templates/meeting-request.md`. Give the PO the steps: `<plugin>/bin/room init ...` once, then open that folder in Claude and type `/wireframe:pm` with the file's path.
8. Back in the project folder, read the meeting's decisions (`execute meeting.agenda {meeting}` on `wfs`, read-only). Turn them into WPs.
9. `pm state set phase P6` at the start.

## Output
- Moved designs, fit numbers with sources, `gates/G4-NN.md` per decision.
- New WPs from decisions (loop to `phases/plan.md` for them, then `phases/execute.md`).

## Exit
- No conflict is open; each decision has its gate file.
- Next: `phases/report.md`.
