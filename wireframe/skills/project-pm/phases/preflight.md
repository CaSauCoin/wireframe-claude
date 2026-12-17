# P0 Preflight

Run once, before any work. Nothing is sent to an app here.

## Inputs
- The PO's words from `/wireframe:pm`.
- The folder: it must not hold `room.json`.

## Steps
1. If the folder has `room.json`, stop. Tell the PO to run `/wireframe:pm` in the project folder.
2. Check the setup with `wireframe_check`.
3. Check WFS: `app_status` and `version` (a window open, signed in).
4. Check WireFrameEDA: `list_projects` and `design_status` (which project is open).
5. Run `pm members`. It says who is `available` and who is `planned`. Name members from it. WireFrameCode (firmware) is `planned`: its needs stay `FW-<n>` lines. Check each available member's app version against its minimum.
6. Check the link: `wfe_wfs_link_status` and `wfs_wfe_link_status` must name the same exchange folder.
7. If an app has another project or design open, say so in one line. Which project to use is decided in the plan (G3), so it is not a question now.
8. Any failure stops the pipeline. Tell the PO what to do, in the PO's language. Log it with `pm log escalation`.
9. With no `pm/state.json`, run `pm init --product "<name>" --lane full --po-language <code>`.
10. Run `pm status`. HLR 001 should hold the PO's `/wireframe:pm` words, word for word.
11. If it does not (`pm init` printed "no /wireframe:pm words found"), copy the PO's words exactly:
    `pm hlr add --text "<the PO's words>"`. Never reword them.
12. Choose the lane and say why in one line:
    - **Full Depth** for a new product.
    - **Fast Lane** for one change to an existing design: one WP, no Discover, no Concept. Set it with `pm state set lane fast --reason R`.
13. Set `pm state set phase P1 --reason "preflight done"` (Fast Lane: go to `phases/clarify.md` and set `P2`).

## Output
- `pm/state.json` with the lane and `po_language`.
- `pm/hlr/001-<date>.md`.
- The first ledger lines.

## Exit
- The apps answer, the link folders agree, HLR 001 exists, the lane is chosen.
- Never ask the web-research question here. It belongs to the clarify round.
- Next: `phases/discover.md` (Full Depth) or `phases/clarify.md` (Fast Lane).
