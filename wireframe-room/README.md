# wireframe-room: the design meeting room for Claude

A Claude plugin that runs a WireFrameShape (WFS) and WireFrameEDA design meeting from the Claude desktop Code tab (or the `claude` CLI). It follows ADR 0028 and ADR 0019.

- **Claude is the project manager (PM).** You are the product owner (PO) and the chair: only you decide.
- **Both apps' Penalties sit as seats.** WFS's Penalty is the mechanics seat. WireFrameEDA's Penalty is the electronics seat. The room's conductor (code, not a model) asks them on their meeting lanes, one protocol for both (the seat protocol 1.0, `docs/seat-protocol-1.0.md`), and records every turn with `meeting.turn`, from the app's own reply.
- **The PM never records a seat's turn.** A guard hook refuses it, and refuses chair's calls without your own words.
- **A decision takes two keys.** You decide in Claude, then confirm once per decision on WFS's meeting card (or decide in WireFrameEDA's Meeting tab).

This folder holds the plugin: no Rust, Python standard library only. Dispatch and action items (stage 3) are not built.

## What you need

- A WireFrameShape build that carries the seat lane (`wfs-mcp-server --meeting-lane`; seat protocol 1.0). Its installer puts `wfs-mcp-server`, the small MCP bridge, beside the app (on `PATH` on Linux, inside the app folder on macOS and Windows); WireFrameShape ships no command-line tool. Note the bridge's full path if it is not on `PATH`.
- A WireFrameEDA build of `feat/meeting-room`. Its meeting lane already speaks the protocol; until it adds `seat_describe`, `/room-check` shows `describe: inferred` for it, and its Allow shows as `unknown` until a call has been tried.
- `agy` signed in (the Penalties' engine in development).
- Claude desktop with the Code tab, or the `claude` CLI. Python 3.10 or later.
- An exchange folder both apps link to (WireFrameEDA's project `mechanical/link`), holding `meeting/` and `brief/<board>/<revision>.json` with its DXF.

## Install (yours to do; nothing here installs itself)

```bash
claude plugin marketplace add CaSauCoin/wireframe-claude     # once
claude plugin install wireframe-room@wireframe               # the plugin
<plugin folder>/bin/room init ~/Documents/WireframeRoom/sk1 \
    --exchange <exchange folder> --wfs-server <path of wfs-mcp-server> --wfs-port 7878 \
    --boards sk1-main,sk1-io --product "SK-1 sensor box"
```

`room init` writes `room.json` and `.claude/settings.json` in that folder only. It refuses a folder that already has them unless given `--update`, which keeps the keys you added. The settings name the marketplace (`CaSauCoin/wireframe-claude`, auto-update on) and enable `wireframe-room@wireframe`, so the room folder picks the plugin up when Claude opens it. Updates arrive on the next launch after a background refresh. `--wfs-server` can be left out when `wfs-mcp-server` is on `PATH`. A `room.json` from 0.2.0 that has `wfs.cli` and no `wfs.server` is refused with a plain message (`room check-config` and `/room-check` print it): put the bridge's path in `wfs.server`, or run `room init --update --wfs-server PATH`. `wfs.cli` is kept only for the dry run (a development `wireframeshape-cli`, never shipped). `room check-config <folder>` lists what is missing. It never touches Claude's own user configuration or either app's preferences.

Then start the apps:

```bash
WIREFRAMESHAPE_DEV_PENALTY_ACP="agy acp" <stable>/wireframeshape --control 7878   # sign in, open the design in one tab
```

and open the project in WireFrameEDA. Open the room folder in Claude desktop (Code tab), pick the model (Opus 5.5) and the default permission mode, and type `/room-check`.

## The seats' lanes and the Allow

- **Mechanics (WFS).** The conductor starts `<wfs.server> --meeting-lane --connect 127.0.0.1:<wfs.port>` for each call and speaks the protocol on its stdio; the window must run with that control port. `seat_describe` is answered before the Allow.
- **Electronics (WireFrameEDA).** The conductor connects to WireFrameEDA's socket (`$XDG_RUNTIME_DIR/wireframe/mcp.sock`, or `wfe.socket` in `room.json`).
- **One connection at a time.** Each call opens its own connection and closes it; a lane holds one meeting client, so do not use Round on WFS's meeting card, or a second conductor, while a room meeting runs (`lane_held`).
- **The Allow is your click, in each app.** WFS: the card in its Penalty panel (View, Penalty). WireFrameEDA: the meeting card in its AI panel. Nothing in the room can press it. A refused turn is recorded `absent`, the PM tells you where to press, and the conductor keeps one connection open for up to 300 s so the card stays on screen. `/room-check` and `room_state` show each seat's `allow` and `allow_where`.
- **Pins.** `data/policy_classes.txt` (the guard's class table), `data/wfs-seat.json` (WFS's version, its seat rules' hash and its chair-call rule) and `data/contracts/1.4/` (the statement and meeting schemas) are pinned copies, each with a hash. `/room-check` compares the running WFS with them and warns when they differ (the engine, not the guard, stays the referee). To refresh them, with WFS running and the meeting allowed: `bin/room refresh-policy --from-app --room <room folder>`. It prints the rows added, removed and re-classed and whether the chair rule moved, and writes nothing when the table's hash does not match what the app states.

## Running a meeting

- `/room` alone proposes an agenda from the open items. `/room <your request>` starts from your words. Write in your own language; the PM answers in it and keeps the records in English.
- **The agenda.** The PM shows the items, the pin and the budget. Say what to change, or approve.
- **While the seats work** the PM reports about every two minutes. Two kinds of message need you at once: an escalation (a seat absent, a budget spent, a revision moved, a failed fit, a refused write) and a seat's question to the chair. To ask the room a question, write it. To stop, `/room-stop <why>`, then Confirm on WFS's card.
- **Refusals.** `needs_allow`, `declined`, `lane_held`, `seat_unavailable` and `incompatible` make a seat `absent` (its items wait for you); `seat_busy` names the job that still runs. The PM escalates each to you.
- **Deciding.** For each item the PM shows the options, the evidence with its sources, any dissent and its recommendation. Answer in your words: choose an option, veto, defer, or add a requirement. The PM sends it to WFS with your words; switch to WFS and click Confirm on the held call. A call you dismiss is not a decision.
- **Minutes.** The PM generates them. Read them, approve, then Confirm.
- `/room-status` at any time. `/room-resume` after a restart. Do not use Round on WFS's meeting card while a room meeting runs: two conductors cannot share a seat's lane.

## Safety, in short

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
python3 -m unittest discover wireframe-room/tests        # unit tests and the dry run
claude plugin validate --strict wireframe-room
```

- The unit tests need no app and no model, and write only under temporary folders. They use two fakes: `tests/fakes/fake_wfs_mcp.py` (a stand-in for `wfs-mcp-server`: the PM's and the recorder's server, and, with `--meeting-lane`, WFS's seat lane; like the real bridge it exits with code 2 on a leading `mcp` or `seat`, except `mcp --headless`, which stands in for the development CLI's dry-run server) and `tests/fakes/fake_seat.py` (a stand-in for a seat lane, on a socket for WireFrameEDA or on stdio for WFS).
- No test reads an app's source: the guard's class table, the WFS pins and the statement schema are pinned in `data/`, and `tests/test_standalone.py` holds the tests to that. When WFS's table or chair rule moves, `/room-check` warns: run `bin/room refresh-policy --from-app` with WFS running and the meeting allowed.
- **The dry run** (`WFS_REPO=<WireFrameShape checkout> WFS_CLI=<development wireframeshape-cli> python3 tests/dryrun.py`, also run by the unit tests when both are set). No model, no window. The real WFS engine runs headless in a scratch folder under an isolated HOME; seats are labelled stand-ins built from small invented fixtures of the SK-1 sensor box (`tests/fixtures/dryrun/`); a scripted PM plays the skill's calls, each through the real hook; the test plays the chair with a second session (the chair flag exists only in `tests/dryrun.py`). It then checks the records against the contract schemas with `wfs_lab contracts`, reads the meeting back with a fresh session and checks the minutes' approval hash. It cannot show a real Penalty's answer or the Allow card.
- **A live check of the lanes** (by hand, never in the unit tests): start `wireframeshape --control <port>` on a private display with an isolated HOME and `WIREFRAMESHAPE_NO_SIGN_IN=1`, open View, Penalty, make any call on the seat lane and press Allow on the card; then `bin/room refresh-policy --from-app` and a `SeatClient` read show the lane end to end.
- **Evals** (`evals/`, five cases with mocked servers; only the PM's model runs, so each run costs Claude usage): `claude plugin eval integrations/claude/wireframe-room --allow-tools "mcp__plugin_wireframe-room_*" --runs 3`. The pass mark is all five cases at 3 of 3.

## Files

`.claude-plugin/plugin.json`, `.mcp.json` (servers `wfs` and `room`, both started by `bin/room-server`), `hooks/` (`hooks.json`, `room_hook`), `commands/`, `skills/room-pm/` (`SKILL.md`, `reference.md`, `prompts/`), `bin/` (`room`, `room-server`, `room-conductor`, `roomlib/`), `data/` (the pinned class table, WFS pins, contract schemas and the protocol text's hash), `docs/seat-protocol-1.0.md` (the pinned protocol), `templates/`, `tests/`, `evals/`.

The room folder keeps its working state under `meetings/<meeting_id>/` (prompts, `raw/<n>.json`, `conductor.jsonl`, `running.json`, `summary.md`) and, at its root, `ledger.jsonl` and `po-log.jsonl`. It is not in git: it can hold confidential datasheet numbers. The plugin writes nothing under the exchange folder's `meeting/`; every record goes through WFS's `meeting.*` commands.

## Licence

All rights reserved: see `LICENSE`. The source is published for transparency and for personal use with WireFrameShape and WireFrameEDA.
