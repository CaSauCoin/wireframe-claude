# wireframe: WireFrameEDA and WireFrameShape for Claude

One Claude plugin for both apps, for the Claude desktop Code tab or the `claude` CLI. Python standard library only; Linux and macOS (the servers are Python scripts and the bridge speaks Unix sockets; Windows is not supported yet).

It starts three MCP servers. The folder Claude works in decides what they are:

| Server | In a work folder (no `room.json`) | In a meeting room (a folder with `room.json`) |
|---|---|---|
| `wfe` | WireFrameEDA: the person's open project, at the grant the app gives this client | the same bridge; the guard lets the PM call only WireFrameEDA's reads |
| `wfs` | WireFrameShape: `wfs-mcp-server`, at the person's own grant | WireFrameShape at the PM's scope (`read_project,inspect_geometry,meeting_records`) |
| `room` | `room_state`, `wireframe_check`, `wireframe_setup` | the meeting's conductor |

Tools show up as `mcp__plugin_wireframe_<server>__<tool>`. The slash menu shows two entries and no more:

| Entry | What it does |
|---|---|
| `/wireframe:init` | Sets a folder up: checks the servers and apps, connects WireFrameShape's bridge, then makes a product project (`pm/`) or a design meeting room. |
| `/wireframe:pm` | The orchestrator. It coordinates the agents below it: the apps' own agents (Penalty in WireFrameEDA and in WireFrameShape, later WireFrameCode) and the `pm-researcher` subagent. It reads where the folder stands (`bin/pm where`) and routes. |

`/init` alone is Claude Code's own command (it writes CLAUDE.md). Ours is always typed in full: `/wireframe:init`.

Everything else is a skill hidden from the menu that Claude still loads by itself: `project-pm` (a project), `room-pm` (a meeting), `room-ops` (a room's check, status, resume and stop), `wireframe-init` (the set-up steps) and `wireframe` (hands-on work with the two apps, no PM).

## Install (yours to do; nothing here installs itself)

```bash
claude plugin marketplace add CaSauCoin/wireframe-claude     # once
claude plugin install wireframe@wireframe                    # user scope: every folder
```

If you set up WireFrameShape's or WireFrameEDA's own MCP servers by hand before (`wireframeshape`, `wireframeshape-live`, `wireframe` in `~/.claude.json`), remove them: the plugin's `wfs` and `wfe` replace them, and two servers on one app give the model two names for each tool.

## Working with the apps

1. **WireFrameShape.** The plugin runs `wfs-mcp-server`, WireFrameShape's MCP bridge (its installer puts it beside the app: on `PATH` on Linux, inside the app folder on macOS and Windows; WireFrameShape ships no command-line tool). It is found on `PATH`; on a Mac it is also found inside `WireFrameShape.app` when the app is in `/Applications` or `~/Applications`, so there is nothing to set up there. If WireFrameShape is somewhere else, set it once:

   ```bash
   <plugin folder>/bin/wireframe setup --wfs-server <path of wfs-mcp-server> [--wfs-port 7878]
   ```

   or `/wireframe:init` in Claude. Give a port only when you start the window with `--control <port>`; without it the bridge finds the app itself. Settings live in `~/.config/wireframe/claude.json` (`$XDG_CONFIG_HOME`); the environment overrides them (`WIREFRAME_WFS_SERVER`, `WIREFRAME_WFS_PORT`, `WIREFRAME_WFE_SOCKET`, `WIREFRAME_WFE_BRIDGE`).
2. **WireFrameEDA.** Nothing to set: the plugin's bridge connects to the app's socket (`$XDG_RUNTIME_DIR/wireframe/mcp.sock`, else `~/.wireframe/mcp.sock`) and forwards every line unchanged. When WireFrameEDA is not running, the bridge answers Claude with no tools and says why, then keeps looking. When the app comes up, its tools appear in Claude without a restart; when it quits, a call still waiting is answered with an error and the tools go away until it is back. `--wfe-bridge <path>/wf-mcp-server` uses WireFrameEDA's own bridge instead (it does not wait for the app).
3. **Check.** `/wireframe:init` in Claude (it checks first), or `<plugin folder>/bin/wireframe check`, prints what each server runs, whether each app answers and what is still to do.

The plugin's folder is the clone of this repository's `wireframe/`, or the copy Claude keeps under `~/.claude/plugins/`.

## Projects: from a requirement to checked designs

`/wireframe:pm <your requirement>` in a project folder (a work folder with no `room.json`) runs the `project-pm` skill. In a folder that is neither a project nor a room, it runs `/wireframe:init` first. Claude is the project manager (PM) and you are the product owner (PO): only you decide. The PM turns your high-level requirement into numbered requirements, a plan of work packages, work orders to each app's Penalty (WireFrameEDA for electronics, WireFrameShape for mechanics), engine checks of what they report, the link between the apps, and a report you can act on. It never edits a design itself, apart from WireFrameEDA's brief, which it writes from the requirements you approved; for hands-on work use the `wireframe` skill. Firmware is not available yet and is listed as open.

- **Five gates.** The PM stops and continues only on your own words at: G1 the requirements; G2 the concept you pick; G3 the plan and its budget; G4 every decision that crosses the two domains or changes cost, size, look, safety or a regulated item; G5 the delivery report. It also stops at once on an escalation (an app absent, a quota spent, a cap reached, a report an engine read contradicts, the two sides in conflict). The `pm` tool passes a gate only when your own words are in the project's ledger.
- **Two folders.** The pipeline runs in the project folder and keeps its records in `pm/` (`state.json`, `ledger.jsonl`, `hlr/`, `spec/`, `concept/`, `plan/`, `jobs/`, `gates/`, `reports/`, `meeting-request-<NN>.md`); they are the state, so `/wireframe:pm` rebuilds everything from them after a restart. A decision both Penalties must argue on the record goes to a meeting room (a folder made with `room init`); the PM writes a meeting request and tells you the steps. A room is read-only for the PM, so work orders are never sent from there.
- **What it costs.** Every worker job spends your model key, and every agent tool call is a metered MCP call (WireFrameEDA 2.1.0 counts the Penalty's own calls too). The plan states a cap per work package (default 1 job and 2 reworks) and in all, and the PM asks before going past it. A spent quota stops the work; the PM never switches a worker to another model.
- **Verification.** A worker's report is a claim. A work package is done only when the engines' reads of this session say so.
- **WireFrameEDA's job calls block.** While one runs the PM cannot answer you; it tells you before it starts one.
- `/wireframe:pm status` shows where the project stands and changes nothing.
- **The phases.** P0 preflight, P1 discover (the `pm-researcher` subagent analyses your requirement; it asks you once before it searches the web), P2 clarify (rounds of at most five questions, with a default for each), P3 concept (two or three concepts, each with a system map, a trade study, a cost and time band and its risks), P4 plan, P5 execute, P6 integrate, P7 report, P8 retro. A one-change job takes the Fast Lane: one work package, no research or concept, never without the check and the report.
- **Estimates and budget.** Before G3 the plan carries an estimate per work package (tokens, jobs, minutes) from past jobs on this machine, or from WireFrameEDA's lab defaults when there are none; dollar figures appear only from prices you give (`pm price`). The guard refuses a dispatch whose expected cost passes a cap, and the report sets actuals beside the estimate.
- **Members.** `members/*.json` says what each app's Penalty can do, its tools and its limits (WireFrameCode is listed as planned and gets no work). One job runs per member at a time, and a verdict must cite the engine read that proves it.
- **Retro and lessons.** At delivery the PM writes a retro and may propose up to three lessons. A lesson is adopted only on your words, can be retired, and never relaxes the PM's constitution (`pm/constitution.md`).
- **Where data lives.** Everything about the product is in the project's `pm/` (shareable, never secrets). Metrics of past jobs and adopted lessons are in `$XDG_DATA_HOME/wireframe/pm/` (`~/.local/share/wireframe/pm/`): numbers only, no names, paths or your words. `bin/pm` validates and redacts every write and refuses a key-shaped string.

## Meeting rooms

A room runs a WireFrameShape (WFS) and WireFrameEDA design meeting. It follows ADR 0028 and ADR 0019.

- **Claude is the project manager (PM).** You are the product owner (PO) and the chair: only you decide.
- **Both apps' Penalties sit as seats.** WFS's Penalty is the mechanics seat. WireFrameEDA's Penalty is the electronics seat. The room's conductor (code, not a model) asks them on their meeting lanes, one protocol for both (the seat protocol 1.0, `docs/seat-protocol-1.0.md`), and records every turn with `meeting.turn`, from the app's own reply.
- **One entry.** In a room, `/wireframe:pm` runs the meeting. The words `status`, `check`, `resume [id]` and `stop [reason]` run the routine actions (the `room-ops` skill). `/wireframe:init` in a folder with no room makes a room when you ask for one.
- **The PM never records a seat's turn.** A guard hook refuses it, and refuses chair's calls without your own words.
- **A decision takes two keys.** You decide in Claude, then confirm once per decision on WFS's meeting card (or decide in WireFrameEDA's Meeting tab).

Dispatch is not done from a room: see "Projects: from a requirement to checked designs" above. Actions go into `summary.md` as proposed work packages.

### What you need

- A WireFrameShape build that carries the seat lane (`wfs-mcp-server --meeting-lane`; seat protocol 1.0). Its installer puts `wfs-mcp-server` beside the app; note the bridge's full path if it is on neither `PATH` nor (on a Mac) in `WireFrameShape.app` in Applications. A room whose `wfs.server` is the bare name `wfs-mcp-server` looks it up the same way each time it starts a server; `room.json` is not changed.
- A WireFrameEDA build of `feat/meeting-room`. Its meeting lane already speaks the protocol; until it adds `seat_describe`, `/wireframe:pm check` shows `describe: inferred` for it, and its Allow shows as `unknown` until a call has been tried.
- `agy` signed in (the Penalties' engine in development).
- Claude desktop with the Code tab, or the `claude` CLI. Python 3.10 or later.
- An exchange folder both apps link to (WireFrameEDA's project `mechanical/link`), holding `meeting/` and `brief/<board>/<revision>.json` with its DXF.

### Making a room

```bash
<plugin folder>/bin/room init ~/Documents/WireframeRoom/sk1 \
    --exchange <exchange folder> --wfs-server <path of wfs-mcp-server> --wfs-port 7878 \
    --boards sk1-main,sk1-io --product "SK-1 sensor box"
```

`room init` writes `room.json` and `.claude/settings.json` in that folder only. It refuses a folder that already has them unless given `--update`, which keeps the keys you added. The settings name the marketplace (`CaSauCoin/wireframe-claude`, auto-update on) and enable `wireframe@wireframe`, so the room folder picks the plugin up when Claude opens it. Updates arrive on the next launch after a background refresh. `room check-config <folder>` lists what is missing. It never touches Claude's own user configuration or either app's preferences.

Then start the apps:

```bash
WIREFRAMESHAPE_DEV_PENALTY_ACP="agy acp" <stable>/wireframeshape --control 7878   # sign in, open the design in one tab
```

and open the project in WireFrameEDA. Open the room folder in Claude desktop (Code tab), pick the model (Opus 5.5) and the default permission mode, and type `/wireframe:pm check`.

### The seats' lanes and the Allow

- **Mechanics (WFS).** The conductor starts `<wfs.server> --meeting-lane --connect 127.0.0.1:<wfs.port>` for each call and speaks the protocol on its stdio; the window must run with that control port. `seat_describe` is answered before the Allow.
- **Electronics (WireFrameEDA).** The conductor connects to WireFrameEDA's socket (`$XDG_RUNTIME_DIR/wireframe/mcp.sock`, or `wfe.socket` in `room.json`).
- **One connection at a time.** Each call opens its own connection and closes it; a lane holds one meeting client, so do not use Round on WFS's meeting card, or a second conductor, while a room meeting runs (`lane_held`).
- **The Allow is your click, in each app.** WFS: the card in its Penalty panel (View, Penalty). WireFrameEDA: the meeting card in its AI panel. Nothing in the room can press it. A refused turn is recorded `absent`, the PM tells you where to press, and the conductor keeps one connection open for up to 300 s so the card stays on screen. `/wireframe:pm check` and `room_state` show each seat's `allow` and `allow_where`.
- **Pins.** `data/policy_classes.txt` (the guard's class table), `data/wfs-seat.json` (WFS's version, its seat rules' hash and its chair-call rule), `data/wfe-seat.json` (WireFrameEDA's version and its seat rules' hash) and `data/contracts/1.4/` (the statement and meeting schemas) are pinned copies, each with a hash. `/wireframe:pm check` compares the running WFS with them and warns when they differ (the engine, not the guard, stays the referee). To refresh them, with WFS running and the meeting allowed: `bin/room refresh-policy --from-app --room <room folder>`. It prints the rows added, removed and re-classed and whether the chair rule moved, and writes nothing when the table's hash does not match what the app states.

### Running a meeting

- `/wireframe:pm` alone in a room proposes an agenda from the open items. `/wireframe:pm <your request>` starts from your words. Write in your own language; the PM answers in it and keeps the records in English.
- **The agenda.** The PM shows the items, the pin and the budget. Say what to change, or approve.
- **While the seats work** the PM reports about every two minutes. Two kinds of message need you at once: an escalation (a seat absent, a budget spent, a revision moved, a failed fit, a refused write) and a seat's question to the chair. To ask the room a question, write it. To stop, `/wireframe:pm stop <why>`, then Confirm on WFS's card.
- **Refusals.** `needs_allow`, `declined`, `lane_held`, `seat_unavailable` and `incompatible` make a seat `absent` (its items wait for you); `seat_busy` names the job that still runs. The PM escalates each to you.
- **Deciding.** For each item the PM shows the options, the evidence with its sources, any dissent and its recommendation. Answer in your words: choose an option, veto, defer, or add a requirement. The PM sends it to WFS with your words; switch to WFS and click Confirm on the held call. A call you dismiss is not a decision.
- **Minutes.** The PM generates them. Read them, approve, then Confirm.
- `/wireframe:pm status` at any time. `/wireframe:pm resume` after a restart. Do not use Round on WFS's meeting card while a room meeting runs: two conductors cannot share a seat's lane.

### Safety, in short

| What | How it is kept |
|---|---|
| No actor holds `drive_ui`, the chair's call or `--meeting-chair` | No server is started with them: `roomlib/config.py` builds every argv from constants, refuses the words anywhere, and tests prove it |
| The PM cannot record or fake a seat's turn | `PreToolUse` guard refuses `meeting.turn` in any form (inline `batch` and `batch` with a path included) and `ask_penalty` |
| The PM stays inside its grant | Scope `read_project,inspect_geometry,meeting_records` on `wfs`; the guard allows `execute` only for commands WFS's pinned class table (`data/policy_classes.txt`) calls `read`, the records commands and chair's calls; no Bash, no subagents, Write and Edit only for `meetings/<id>/prompts/<name>.md` and the summaries (never the records); the person's own servers are denied |
| A chair's call needs your words | The guard requires `said` to appear verbatim in `po-log.jsonl`, logged after the item's options (or the minutes, or the meeting start) |
| Each seat holds only its app's read grant | Both seats are asked on their lanes, with consult turns, `stop {job}` and the lane's reads only; the app holds a lane's turn read-only (WFS: `read_project,inspect_geometry`) and measures `changed` itself. The seat's argv carries no scope, token or chair |
| Every number cites engine evidence | Seats name the call of the same turn; WFS rejects a statement that names a call the turn did not make; a fit claim cites a `tolerance.stack_up` entry that WFS's D1 check accepts |
| The PO log holds only what the PO typed | `UserPromptSubmit` drops harness blocks (`<task-notification>`, `<cross-session-message>`, `<system-reminder>`, `<side-sessions-event>`, `<ci-monitor-event>`) before logging, so a notification quoting a decision never counts as the PO's words |
| Ledger action numbers | A hook never sees a result's `_meta`, so each WFS entry starts `action: null, action_source: "pending"`; the conductor later fills it from the action log (`actions.list`) and names the source |
| Bypass mode | The guard refuses every room tool while the permission mode is `bypassPermissions` |

## Tests

```bash
python3 -m unittest discover wireframe/tests        # unit tests and the dry run
claude plugin validate --strict wireframe
```

- The unit tests need no app and no model, and write only under temporary folders. They use two fakes: `tests/fakes/fake_wfs_mcp.py` (a stand-in for `wfs-mcp-server`: the PM's and the recorder's server, and, with `--meeting-lane`, WFS's seat lane; like the real bridge it exits with code 2 on a leading `mcp` or `seat`, except `mcp --headless`, which stands in for the development CLI's dry-run server) and `tests/fakes/fake_seat.py` (a stand-in for a seat lane, on a socket for WireFrameEDA or on stdio for WFS). `tests/test_work_mode.py` holds the work-folder servers, the settings and the guard on `wfe`, and runs the bridge against a stand-in WireFrameEDA socket that comes up late, quits mid-call and comes back.
- No test reads an app's source: the guard's class table, the WFS pins and the statement schema are pinned in `data/`, and `tests/test_standalone.py` holds the tests to that. When WFS's table or chair rule moves, `/wireframe:pm check` warns: run `bin/room refresh-policy --from-app` with WFS running and the meeting allowed.
- **The dry run** (`WFS_REPO=<WireFrameShape checkout> WFS_CLI=<development wireframeshape-cli> python3 tests/dryrun.py`, also run by the unit tests when both are set). No model, no window. The real WFS engine runs headless in a scratch folder under an isolated HOME; seats are labelled stand-ins built from small invented fixtures of the SK-1 sensor box (`tests/fixtures/dryrun/`); a scripted PM plays the skill's calls, each through the real hook; the test plays the chair with a second session (the chair flag exists only in `tests/dryrun.py`). It then checks the records against the contract schemas with `wfs_lab contracts`, reads the meeting back with a fresh session and checks the minutes' approval hash. It cannot show a real Penalty's answer or the Allow card.
- **The real WFS lane** (`python3 tests/real_wfs_lane.py`, skipped when the programs are absent; set `WFS_BIN` to the folder holding `wireframeshape` and `wfs-mcp-server`): starts the window under `xvfb-run` with `--control`, an isolated profile and no sign-in, and runs `seat_client` against `wfs-mcp-server --meeting-lane`: `describe()`, the reads, `is_busy`, the typed refusals and `lane_held`. No model, no key, nothing paid.
- **A live check of the lanes** (by hand, never in the unit tests): start `wireframeshape --control <port>` on a private display with an isolated HOME and `WIREFRAMESHAPE_NO_SIGN_IN=1`, open View, Penalty, make any call on the seat lane and press Allow on the card; then `bin/room refresh-policy --from-app` and a `SeatClient` read show the lane end to end.
- **Evals** (`evals/`, sixteen cases with mocked servers: five for the room, eleven for a project; only the PM's model runs, so each run costs Claude usage): `claude plugin eval ./wireframe --case <name> --scaffold --allow-tools Write Bash --ablation none --no-publish` from the repository root, one case per call (`--case` keeps only the last one given; `./` so the clone, not the installed copy, is tested; `--allow-tools` takes no wildcard). The `case.yaml` cases have a `scaffold.sh` that stages the records the case reads in the workspace (the SK-1 project's `pm/`, or a meeting's recorded statements); `--scaffold` runs that bash, which is this repository's own. The mocked servers answer from `evals/mocks/<server>/<tool>.md`, one fixed answer per tool; a case that needs other answers keeps its own in `<case>/mocks/`. The eval sandbox lets Bash write only its home and temporary folders, so `pm` writes in the workspace fail there; no grader depends on them. The pass mark is every case at 3 of 3. The evals allow every tool a case lists, so they cannot catch a permission the command lacks: smoke `/wireframe:pm` headless too (`claude -p "/wireframe:pm ..." --plugin-dir <repo>/wireframe`).

## Files

`.claude-plugin/plugin.json`, `.mcp.json` (servers `wfe`, `wfs` and `room`, all started by `bin/room-server`, which asks `roomlib/servers.py` what each is in this folder), `hooks/` (`hooks.json`, `room_hook`; they act only in a folder with `room.json`), `commands/` (`init` and `pm`: the only two entries in the slash menu), `skills/wireframe-init/`, `skills/room-ops/`, `skills/wireframe/`, `skills/room-pm/` (`SKILL.md`, `reference.md`, `prompts/`), `skills/project-pm/` (`SKILL.md` the router and the constitution, `phases/` one file per phase, `templates/`, `examples/` worked on the SK-1 sensor box, `prompts/`, `reference.md`), `agents/pm-researcher.md`, `members/` (each app's manifest), `schemas/` (the JSON schemas `bin/pm` checks), `harness/` (member checks, run only on the owner's yes), `bin/` (`wireframe` for the person's setup, `room` for rooms, `pm` and `pmlib/` for projects, `room-server`, `room-conductor`, `roomlib/`: `wfe_bridge.py` is the bridge, `userconfig.py` and `worksetup.py` the settings), `data/` (the pinned class table, WFS pins, contract schemas and the protocol text's hash), `docs/seat-protocol-1.0.md` (the pinned protocol), `templates/`, `tests/`, `evals/`.

The room folder keeps its working state under `meetings/<meeting_id>/` (prompts, `raw/<n>.json`, `conductor.jsonl`, `running.json`, `summary.md`) and, at its root, `ledger.jsonl` and `po-log.jsonl`. It is not in git: it can hold confidential datasheet numbers. The plugin writes nothing under the exchange folder's `meeting/`; every record goes through WFS's `meeting.*` commands.

## Changes

- **0.5.1.** A connection to an app whose handshake fails is closed at once, and closing a client also closes the app's output pipe, so neither waits for the garbage collector; a read that fails with an OS error (a reset connection) becomes the client's own error instead of escaping it. The tests' fake seat ends all its threads when it closes, which removes a flaky seat-client test (a stale thread could take the next test's connection).

- **0.5.0.** `project-pm` rebuilt from the owner's review of 0.4.0 (design: `docs/design/project-pm-0.5.md`). The slash menu shows two entries, `/wireframe:init` and `/wireframe:pm`; everything else is a hidden skill (`/pm` and `/pm-status` are gone: `/wireframe:pm` and `/wireframe:pm status`). `bin/pm` keeps the state (`pm/state.json` and its schemas), the jobs, the ledger, estimates, actuals, prices, members, the board-to-box contract, the harness, retros and lessons; project hooks log the PO's words and each app call's usage, and a project guard blocks what the constitution forbids. The skill is a short router with one file per phase, templates and worked examples; Discover runs the `pm-researcher` subagent; five gates; estimates before G3 and caps the guard enforces; retros propose lessons that only the owner adopts. Sixteen eval cases, each 3 of 3 on Opus 5.5.

- **0.4.0.** The `project-pm` skill (not `pm`: a skill named like a command is never loaded, the command answers its name) and the `/pm` and `/pm-status` commands: a pipeline from a product owner's requirement to checked designs, with four gates, records in `pm/`, work orders to each app's Penalty, engine checks, and meeting requests for decisions. Five eval cases. The room's PM takes a meeting request file and writes actions as proposed work packages.

- **0.3.2.** On macOS the plugin finds WireFrameShape's bridge in `/Applications/WireFrameShape.app/Contents/MacOS/` and then `~/Applications/WireFrameShape.app/Contents/MacOS/` when it is not on `PATH` (Claude started from the Dock has only the system's short `PATH`), in work folders, in meeting rooms (when `wfs.server` is the bare default name) and in `wireframe setup --find`. A path you set (`WIREFRAME_WFS_SERVER`, your settings, a path in `wfs.server`) still wins, then `PATH`. Linux does not look in Applications. When nothing is found on a Mac, the notice names the Applications path it looked at and points to `/wireframe-setup`. WireFrameEDA needs no change: its macOS package keeps `wf-mcp-server` inside `WireFrameEDA.app/Contents/MacOS/`, but the plugin uses its own bridge to the app's socket there, and `wf-mcp-server` is looked up only on Windows or when you set it.

- **0.3.1.** WireFrameShape's seat and servers start `wfs-mcp-server` (the bridge every package ships), not `wireframeshape-cli`, which no package carries: `wfs.server` in `room.json` (default `wfs-mcp-server`), `wfs.server` and `WIREFRAME_WFS_SERVER` in the person's settings, `--wfs-server` in `room init` and `wireframe setup`. `wfs.cli` stays for the dry run only. WireFrameEDA is pinned like WireFrameShape (`data/wfe-seat.json`: version 2.1.0 and its seat rules' hash; a moved pin only warns). The fakes carry what the real lanes send, and `tests/test_real_wfs_lane.py` checks the plugin against a real WireFrameShape window.
- The pinned seat protocol text (`docs/seat-protocol-1.0.md`) still has the 0.3.0 wording for the program that serves the lane; it is re-pinned when WireFrameShape's own text settles.

## Licence

MIT: see `LICENSE`. The licence covers this plugin's source; it grants no right to the names WireFrame, WireFrameEDA, WireFrameShape or Penalty, and WireFrameEDA and WireFrameShape keep their own terms.
