# Reference for the project-pm skill

Tool names carry a prefix: `mcp__plugin_wireframe_wfs__<tool>` (WFS), `mcp__plugin_wireframe_wfe__<tool>` (WireFrameEDA). Checked in the apps on 2026-12-17; copy, do not extend.

## WireFrameShape (WFS)

| Step | Call | Notes |
|---|---|---|
| Dispatch | `ask_penalty {task, orchestrate?, wait_s?}` | `wait_s` 0 to 240, default 50. A job still running answers `{status: "running", job}`. One job at a time |
| Poll | `ask_penalty {job, wait_s}` | Waits for the job's report |
| Report | `answer`, `steps`, `design_changed`; with stages also `turns`, `way`, `kind`, `outcome`, `repairs`, `refused_calls`, `rolled_back`, `tokens` and the engine's check of the plan's numbers | A claim, not proof |
| Failure | `failed` with the design broken: the app puts it back (`rolled_back: true`) | Escalate |
| Stages | `orchestrate: true` runs stages only when the person switched them on in Preferences | A call cannot switch them on |
| Needs | the window open, signed in, the provider key added | `app_status`, `version` |
| Checks | `inspect_design`, `measure`, `look`, `query`, `design_review`, `analyze`, `wfs_check_clearance`, `wfs_check_interference`, `wfs_get_project_digest` | Reads |
| Link | `wfs_wfe_link_status`, `wfs_import_wfe_snapshot`, `wfs_plan_enclosure`, `wfs_sync_to_wfe`, `link_lock` | Writes only for a `WP-L` |
| Meeting read | `execute meeting.agenda {meeting}` | Read-only |

## WireFrameEDA

| Step | Call | Notes |
|---|---|---|
| Commands | `list_commands` | Free. Read it before using a slash command |
| Dispatch | `run_command {command}` | Penalty runs one slash command; blocks until done |
| Dispatch | `ask_penalty {task}` | One bounded job, mode `job` by default; blocks until done. `wait_s` and `job` exist only for `mode: "consult"` |
| Brief | `write_brief {requirement}` | The PM's one design write: the approved electronics REQs as numbered `MUST:` (numbers, units, every connector with its edge) / `ASSUMED:` / `OPEN:` lines. Never `summary`. It writes to the design |
| Pipeline | `/pipeline run [until STAGE] [approved] [rollback] [model ID] [what you want]` | `approved` is the person's yes to the link's writes for that run: add it only when G2 approved them. `what you want` is one line: the brief carries the rest |
| Stages | brief, architecture, parts, netlist, schematic, board, placement, routing, verification, mechanical, release | In order |
| Run ends | `done`, `reached` (every stage through `until` committed), `needs_person` (a question only the person can answer, or a change request past 3 rounds), `waiting` (the board went to WFS and it has not answered), `blocked`, `model_failed`, `cancelled`, `budget` | Anything but `done` or `reached` is an escalation |
| Poll / stop | `is_busy`, `stop`, `job_status {job?, wait_s?}` | `job_status` is for long tools |
| Checks | `pipeline_status` (each stage's gate judged by the engines, with the numbers seen and the next step), `design_status` (`done` and what remains), `read_design`, `read_guide {topic}`, `list_projects` | Reads |
| Link | `wfe_wfs_link_status`, `wfe_export_snapshot`, `wfe_import_board_brief`, `wfe_read_mechanical_result`, `wfe_export_bom`, `wfe_link_lock`, `wfe_link_unlock` | Writes only for a `WP-L` |

The room server in a work folder offers only `room_state`, `wireframe_check`, `wireframe_setup`.

## Done-when examples (SK-1 sensor box, an invented product)

- WireFrameEDA `pipeline_status`: the gate `netlist` passes with 0 unconnected pins.
- WireFrameEDA `design_status`: `done` is true.
- WFS `wfs_check_interference`: 0 contacts between board and case.
- WFS `measure`: the wall gap at the USB connector is at least 0.30 mm.

A done-when names the tool, the field and the number. "Looks right" is not one.

## The record files' shapes

| File | Header and shape (from its template) |
|---|---|
| `pm/requirements.md` | Product, HLR verbatim in the PO's words, date. Table `id / kind / MUST, ASSUMED, OPEN / text with number and unit / source`. The PO's questions with defaults |
| `pm/plan.md` | Lead and why. Pins: WireFrameEDA project path, WFS design and revision, exchange folder. Table `id / owner / REQs / gist / done-when / depends / cap / state`. States: `planned`, `sent`, `checking`, `rework n`, `done`, `blocked`, `waiting PO`. The budget |
| `pm/journal.md` | One line per event, newest last: `time / kind / WP / detail / source`. Kinds: `po` (the PO's words verbatim), `dispatch`, `report`, `check`, `link`, `decision`, `escalation` |
| `pm/reports/<NN>.md` | Summary, REQ table with state and source, what changed per app, decisions waiting, spent, not checked, next step |
| `pm/meeting-request-<NN>.md` | Items (id, question, REQ ids, both sides' numbers with sources), pins, why it needs the room, what the project waits for |

## What the PM may write

Files under `pm/**`, WireFrameEDA's brief (`write_brief {requirement}`, from the approved REQs, after G2), and the link moves a WP names (export, import, sync, lock). Nothing else: no schematic, board, model, setting or project. A meeting room's folder is not written from here.

## An intake, done right (an invented product: a touch night light, USB-C charged)

The HLR: "A night light you tap to turn on, charged over USB-C." The message to the PO (in the PO's language) has two parts:

1. The table. Every point with a sensible default is an `ASSUMED` line the PO can change by naming it:
   `REQ-1 MUST` tap on the top turns it on and off; `REQ-2 ASSUMED` warm white, 3 brightness steps; `REQ-3 ASSUMED` 1-cell Li-ion, charged over USB-C at 5 V, at most 1 A; `REQ-4 ASSUMED` indoor, 0 to 40 degC, dry; `REQ-5 ASSUMED` no app, no radio; `REQ-6 OPEN` run time per charge; `REQ-7 OPEN` size and look.
2. The questions, at most six, each with a default, the most design-changing first:
   1. How many, and the price per unit you aim for? (Default: 5 prototypes, no unit target yet.)
   2. Size and look? (Default: at most 90 mm across, round, white.)
   3. Hours of light per charge at the middle step? (Default: 8 hours.)
   4. Where will it be sold? (Default: Vietnam only, no radio, so no radio certificate.)

Four questions, seven lines. The PO answers the questions and changes any line by its id.
