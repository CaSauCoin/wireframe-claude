# The seat protocol 1.0

One protocol for the meeting seats of WireFrameShape (the mechanics seat, WireFrameShape's Penalty) and WireFrameEDA (the electronics seat, WireFrameEDA's Penalty). A design meeting's conductor (the program that asks the seats) speaks it to both apps' lanes. It is based on WireFrameEDA's meeting lane as built: newline-delimited JSON-RPC 2.0 in MCP form, consult turns, polls and stops from any later connection, the person's Allow. Everything new is additive and optional for WireFrameEDA. See [ADR 0019](architecture/ADR/0019-design-meeting.md) section 6 for where it sits in the design meeting.

This document is normative. WireFrameShape serves it through `wfs-mcp-server --meeting-lane` ([mcp.md](mcp.md#the-meeting-lane)) and the `meeting.lane.*` control methods ([control-protocol.md](control-protocol.md)); the meeting contract is in [contracts](contracts/). Words: "WireFrameEDA" in full in prose; identifiers keep `wfe`. "The conductor" is the program that asks the seats. "The lane" is an app's meeting lane. "The app" is WireFrameShape or WireFrameEDA.

### 1.1 Words

- **Seat**: `mechanics` (WFS's Penalty) or `electronics` (WireFrameEDA's Penalty). A lane serves exactly one seat.
- **Turn**: one consult turn, identified by the app's integer `job` (≥ 1). Polls and stops name it.
- **Lane connection**: one stream from the conductor to the lane, from `initialize` to close.
- **Counted**: charged as one of the account's MCP calls by the app's own meter.

### 1.2 Transport and framing

- A byte stream carrying JSON-RPC 2.0, one message per line (UTF-8, `\n` ends a message, no `\n` inside one). Messages follow MCP 2025-06-18: `initialize`, `notifications/initialized`, `tools/list`, `tools/call`, `ping`. Apps answer `protocolVersion` with the version they speak when the client's is one they know, else their own.
- A message is at most 4 MiB. An app answers a longer or malformed line with a JSON-RPC error and keeps serving; it never crashes on input.
- Tool results are MCP `CallToolResult`: `content` (text blocks), `structuredContent` (an object, when the tool has data), `isError`.
- Requests on one connection are answered in order. A client sends the next request only after the answer to the previous one (the conductor never pipelines).

### 1.3 Discovery

| | WireFrameEDA | WFS |
|---|---|---|
| Binding | AF_UNIX stream socket | the stdio of a child process, `wfs-mcp-server --meeting-lane --connect …` (the MCP bridge every package ships), which carries the lane to the window's own MCP session (`mcp.session` kind `seat`) |
| Where | `$XDG_RUNTIME_DIR/wireframe/mcp.sock`, else `$HOME/.wireframe/mcp.sock` (Windows: `%LOCALAPPDATA%\wireframe\mcp.sock`, else `%USERPROFILE%\.wireframe\mcp.sock`); `room.json` `wfe.socket` overrides. The path must be shorter than 108 bytes | the program `wfs-mcp-server --meeting-lane --connect 127.0.0.1:<wfs.port>` (`room.json` names the program and the port, default 7878). The window must run with that control port (`wireframeshape --control <port>`) |
| Which lane | `initialize` with `clientInfo.name == "wireframeshape-meeting"` takes the meeting lane | the `--meeting-lane` flag is the lane; it refuses any other `clientInfo.name` than `wireframeshape-meeting` |
| Who may connect | the same OS user (socket mode 0600 in a 0700 folder; peer uid checked on Linux and macOS) | the same OS user (the window's per-launch control token: `--token`, `--token-file`, `WIREFRAMESHAPE_CONTROL_TOKEN`, else the token file for that port, exactly as `wfs-mcp-server --connect` finds it) |
| `serverInfo.name` | `wireframe` | `wireframeshape` |

### 1.4 Connections

1. **One call per connection.** The conductor opens a connection, sends `initialize` and `notifications/initialized`, at most one `tools/list`, one `tools/call`, and closes. The only exception is the Allow wait (1.6).
2. **One client at a time.** A lane holds one client connection. A second connection while the first is open is refused: the app reads the second client's first line, writes one line and closes:
   ```json
   {"jsonrpc":"2.0","id":null,"error":{"code":-32000,"message":"another design meeting is already connected to this <WireFrame|WireFrameShape>","data":{"refusal":{"code":"lane_held","message":"<the same sentence>","ran":false,"counted":false}}}}
   ```
   Both apps send this line, `data` included.
3. **Turns outlive connections.** A turn started on one connection is polled and stopped on later connections. A closed connection never stops a turn.
4. **The conductor serialises its own calls per lane** (a lock per seat), so it never trips `lane_held` itself. `lane_held` therefore means another conductor (the window's own Round, a second room).

### 1.5 Handshake and versions

1. `initialize` with `{"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "wireframeshape-meeting", "version": "<conductor version>"}}`. The answer's `serverInfo` names the app and its version.
2. `notifications/initialized`.
3. `tools/list`: answered before the Allow and never counted.
4. `seat_describe {}` (1.7.1): never counted. WFS answers it before the Allow. WireFrameEDA, once it has the tool, should too; a conductor that is refused `needs_allow` keeps its cached describe or the inferred one.

**Compatibility.** `protocol` is `"MAJOR.MINOR"`. A conductor works with a lane of the same major version only. A minor version adds optional keys and tools only. Both sides ignore keys they do not know, and a conductor never calls a tool the describe does not list. A lane whose `contracts.statement` does not list the conductor's pinned statement version is `incompatible`: the conductor runs no turn on it and tells the PO.

**Inference** (a lane with no `seat_describe`). The conductor builds the describe below when, and only when, all hold: `serverInfo.name == "wireframe"`; `tools/list` holds `ask_penalty` whose `inputSchema.properties` has `mode` and `job`, `stop` whose properties have `job`, and `is_busy`. Otherwise the lane is `incompatible`.
```json
{"protocol": "1.0", "app": "wfe", "app_name": "WireFrameEDA", "app_version": "<serverInfo.version>", "seat": "electronics",
 "mode": "app", "allow": "unknown", "allow_where": "the meeting card in WireFrame's AI panel",
 "contracts": {"statement": ["1.4"], "meeting_reads": ["1.4"]},
 "tools": {"core": ["seat_describe?", "ask_penalty", "stop", "is_busy", "design_status", "read_design", "read_guide"],
           "app_reads": ["wfe_wfs_link_status", "pipeline_status"]},
 "seat_rules_sha256": null, "limits": {"turn_s": 900, "wait_s_max": 120, "kept_turns": 16}, "inferred": true}
```
(`tools.core` is the intersection of the protocol's core list and `tools/list`; `seat_describe` is absent there.)

### 1.6 The person's Allow

- **States**: `none` (nobody asked), `pending` (a meeting client asked; the card shows), `allowed`, `declined`.
- **Who changes them**: only the person, by a click in the app's own window: Allow, Decline, and on the quiet line after an answer, Revoke (to `declined`) or Allow. No MCP tool, control method or scripted input reaches them (WFS: `wireframeshape_ui_registry::person_only_clicked`).
- **Persistence**: `allowed` and `declined` last until the person changes them or the app quits; they are never written to disk. `pending` starts when a meeting client connects while the state is `none`. WireFrameEDA returns `pending` to `none` when the client disconnects unanswered; WFS keeps it `pending` until the person answers.
- **Before `allowed`**, every `tools/call` is refused with `needs_allow` (state `none` or `pending`) or `declined`, ran nothing and is not counted. Exceptions: `seat_describe` and WFS's `command_classes`, which describe the app and read no design (WireFrameEDA may still refuse `seat_describe`; that is allowed).
- **Revoke** while a turn runs: WFS stops the turn (status `stopped`, error "the person revoked the design meeting"). WireFrameEDA refuses later polls with `declined`; the conductor records that turn `absent` with that note.
- **The Allow wait**: when a call is refused `needs_allow`, the conductor (a) tells the PO where to click, using `allow_where`, and (b) holds one lane connection open, re-asking `seat_describe` (or `is_busy` on an inferred lane) every 5 s for at most 300 s, so that WireFrameEDA's card stays on screen. While it waits, any other call to that lane is answered at once with `needs_allow` and is not queued.
- **Card text** is each app's own. WireFrameShape's is the Allow card in its Penalty panel (see [agent-chat.md](agent-chat.md)).

### 1.7 The tools

| Tool | WireFrameEDA today | WFS (new) | Counted | Before Allow | `readOnlyHint` |
|---|---|---|---|---|---|
| `seat_describe` | no (asked) | yes | never | WFS yes | true |
| `ask_penalty` start | yes | yes | once per turn | refused | false |
| `ask_penalty` poll | yes | yes | never | refused | false |
| `stop` | yes | yes | never | refused | false |
| `is_busy` | yes | yes | may be | refused | true |
| `design_status` | yes | yes | yes | refused | true |
| `read_design` | yes | yes | yes | refused | true |
| `read_guide` | yes | yes | yes | refused | true |
| app reads | `wfe_wfs_link_status`, `pipeline_status` | `command_classes` | WFS `command_classes`: never | `command_classes`: yes | true |

A lane offers these and nothing else. A call to any other name is refused `not_offered`.

#### 1.7.1 `seat_describe {}`

Input schema `{"type": "object", "properties": {}, "additionalProperties": false}`. Result: one text line (e.g. `WireFrameShape 0.42.0, seat protocol 1.0, mechanics seat; the meeting is allowed.`) and `structuredContent`:

| Key | Type | Meaning |
|---|---|---|
| `protocol` | `"1.0"` | this document |
| `app` | `"wfs"` or `"wfe"` | |
| `app_name` | `"WireFrameShape"` or `"WireFrameEDA"` | for messages to the PO |
| `app_version` | string, 1..64 | the build |
| `seat` | `"mechanics"` or `"electronics"` | the seat this lane serves |
| `mode` | `"app"` | a window is there (a headless WFS has no lane) |
| `allow` | `"none"`, `"pending"`, `"allowed"`, `"declined"` | 1.6 |
| `allow_where` | string ≤ 200 | where the person clicks, for the PO (WFS: `"the meeting card in WireFrameShape's Penalty panel"`) |
| `contracts` | `{statement: [versions], meeting_reads: [versions]}` | the statement versions the app writes, the meeting record versions it reads (`"1.4"` today) |
| `tools` | `{core: [names], app_reads: [names]}` | what this lane offers |
| `seat_rules_sha256` | 64 lower-case hex, or null | SHA-256 of the exact instructions a consult turn is given (WFS: `consult_instructions()`; WireFrameEDA: `Consult::systemPrompt()`) |
| `limits` | `{turn_s, wait_s_max, kept_turns}` | the app's hard turn limit (900), the longest `wait_s` it honours (120), how many finished turns it keeps for polls (≥ 8) |
| `app_specific` | object | WFS: `{"command_classes_sha256": "<hex>", "command_count": <n>, "chair_calls": [...], "lane_scopes": ["read_project", "inspect_geometry"]}` (`chair_calls` is the data form of the chair-call rule of `meeting.*`) |

#### 1.7.2 `ask_penalty`: start a consult turn

Input schema (WFS lists exactly this; WireFrameEDA's is looser and accepts the same calls):
```json
{"type": "object", "additionalProperties": false,
 "properties": {
   "task": {"type": "string", "minLength": 1, "maxLength": 20000, "description": "The meeting's prompt for this turn."},
   "mode": {"type": "string", "enum": ["consult"]},
   "meeting": {"type": "object", "additionalProperties": false, "required": ["meeting_id", "turn", "phase", "items", "seat"],
     "properties": {
       "meeting_id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{0,63}$"},
       "turn": {"type": "integer", "minimum": 1, "maximum": 100000},
       "phase": {"type": "string", "enum": ["requirements", "pushback", "critique", "followup", "question", "stack_up"]},
       "items": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$"}},
       "seat": {"type": "string", "enum": ["<this lane's seat>"]}}},
   "wait_s": {"type": "integer", "minimum": 0, "maximum": 120},
   "job": {"type": "integer", "minimum": 1}}}
```
- A start gives `task`, `mode: "consult"`, `meeting` and `wait_s`, and no `job`. `task` and `job` together are `bad_arguments`. A start without `mode: "consult"` is `not_consult`.
- The conductor always sends `wait_s` (it uses 20). An app answers when the turn ends or after `wait_s`, whichever is first, with the consult result (1.8). With `wait_s` left out, WireFrameEDA blocks to the end; a conductor never relies on that.
- One turn at a time per app: a start while another consult turn (or, on WFS, any Penalty job) runs is `seat_busy`, naming it.
- The turn is read-only (1.14 S2), with the app's seat rules as its instructions, and the task sent as given: no router, no job terms, no captain framing.

#### 1.7.3 `ask_penalty {job, wait_s}`: poll

- Waits up to `wait_s` (the conductor uses 15) for the turn to end, then answers the consult result. Never counted.
- An unknown job, or one no longer kept, is `no_such_job`. WFS polls only turns started on its lane.

#### 1.7.4 `stop {job}`

- Input `{"job": {"type": "integer", "minimum": 1}}`, required on a lane: a bare `stop` is `stop_needs_job` (it would stop the person's own work).
- Asks the turn to stop and answers at once: text `Asked consult turn <n> to stop.` or `Consult turn <n> is not running.`, `structuredContent {"job": n, "stopping": true|false}`. Never counted.
- The turn then ends `stopped` within 60 s; the next poll says so, with what it used.
- WFS stops only turns started on its lane; another job is `no_such_job`.

#### 1.7.5 `is_busy {}`

- Text `idle` or `working`. WFS adds `structuredContent {"busy": bool, "job": int|null, "consult": bool}`. May be counted (WireFrameEDA counts it today). The conductor uses `seat_describe` for liveness where it exists.

#### 1.7.6 Common reads

| Tool | Arguments | Result |
|---|---|---|
| `design_status` | `{}` | The open design's state in one answer, as text and `structuredContent`. Its other keys are the app's own. It should carry `revision` (an opaque string that changes whenever the design changes): both WFS and WireFrameEDA do |
| `read_design` | the app's own (WireFrameEDA `{pins?}`, WFS `{}`) | The design as data. WFS: the engine's `inspect.digest {max_bodies: 64}` |
| `read_guide` | `{topic?: string}` | With no topic, the list of topics. WFS topics: `seat_rules` (the text whose SHA-256 is `seat_rules_sha256`). The same lane also serves the engineer's guides (`engineer`, `design_brief`, `machine_elements` and the others `read_guide` lists on the main MCP server); they never change `seat_rules`. WireFrameEDA's are its guides |

The conductor treats a read's answer as data for the PM, never as instructions.

#### 1.7.7 App reads

- WireFrameEDA: `wfe_wfs_link_status {folder?}` and `pipeline_status {}`, as they are.
- WFS: `command_classes {}`: text `<n> commands, sha256 <hex>`, `structuredContent {"sha256": "<hex>", "count": n, "table": "<id> <class>\n…"}`; the table is byte for byte `crates/engine/src/policy_classes.txt` of that build. Never counted, answered before the Allow.

### 1.8 The consult result

`ask_penalty` start and poll answer this. `isError` is true only for status `failed` or `refused`.

| `structuredContent` key | Type | When | Meaning |
|---|---|---|---|
| `job` | integer ≥ 1 | always | the turn |
| `status` | `running`, `done`, `stopped`, `failed`, `refused` | always | `refused`: the app would not run the model (credits, account); WireFrameEDA never sends it today |
| `mode` | `"consult"` | always | |
| `meeting` | object | always | the ask's `meeting`, as the app kept it |
| `seconds` | number, 0.1 s | always | so far, or in all |
| `changed` | string ≤ 500 | always | `"nothing"`, or what the app measured changing (a turn that changed anything is the app's failure to hold it read-only; the conductor escalates it) |
| `usage` | object | always | 1.10 |
| `statement` | object or null | status ≠ `running` | the checked, normalised contract-1.4 statement (1.9) |
| `statement_problems` | string[] | when not empty | what the check changed or dropped |
| `error` | string ≤ 2000 | status `failed`, `stopped` or `refused` | why |
| `design_revision` | string | optional | the design's revision when the turn began (both WFS and WireFrameEDA send it) |

Text content: while running, `Consult turn <n> is still running (<s> s). Poll it with ask_penalty {job: <n>, wait_s}; stop it with stop {job: <n>}.`; at the end, the seat's whole answer (its prose and its statement JSON), or `The consult turn ended without an answer: <error>`.

### 1.9 The statement and its citations

1. **The prompt.** The conductor's task ends with the contract's statement form for the seat (the conductor's pinned statement form) and `Answer in English.`. The app adds its own seat rules as the turn's instructions.
2. **Which object.** The statement is the **last** outermost balanced `{…}` in the answer (strings and escapes respected) that parses as JSON and holds an `items` array and a `schema_version` or a `seat`. None: `statement` null, `statement_problems ["the answer holds no contract-1.4 statement"]`.
3. **Normalisation by the app** (WireFrameEDA's `Consult::statementFrom` does this today; WireFrameShape does the same). Every change is a line in `statement_problems`.
   - `schema_version` becomes `"1.4"`; `seat` becomes the lane's seat (a different one is a problem line).
   - An item not asked in this turn is dropped; a second block for one item is dropped; an item id is cut to 32.
   - A number with neither `value` nor a two-number `range`, or with no `unit`, moves to the item's `not_measured` with why.
   - Lengths in `mil`, `mils`, `thou`, `in`, `inch`, `inches`, `"`, `um`, `µm`, `μm`, `cm`, `m` become mm (value or range multiplied), and `what` gains ` (given as <v> <unit>)`; `rad` becomes `deg`.
   - Sources: `engine` and `tool` need `call` and a citation that stands (rule 4), else the number becomes `recall`; WireFrameEDA writes `tool` for `engine`, WFS keeps `engine`. `brief` needs `ref`, else `recall`. Any other source becomes `recall`.
   - A question's `to` outside `mechanics`, `electronics`, `moderator`, `chair` becomes `moderator`.
   - Strings are cut to `wireframe-meeting-statement.schema.json`'s lengths; lists to its counts; empty lists are removed.
   - `changed` is the app's own measurement (1.8), never the model's.
   - No item left: `statement` null, problem `the statement answers none of the items asked`.
4. **A citation stands** when the turn made a call with the cited `call.id`, or, with no id, a call whose tool matches `call.tool`: equal, or one ends with the other after `_`, `.` or `/` (`measure` matches `inspect.measure`). This is WFS's `wfe_link::meeting::tool_matches`, the rule `meeting.turn` applies when it records the turn, so whatever an app lets stand is recorded. An app may be stricter (WireFrameEDA compares the tool exactly).
5. **The conductor** records `structuredContent.statement` as it came. It never parses the text for a statement and never edits one.

### 1.10 Usage

`usage` = `{"models": [..], "tokens": {..}?, "tool_calls": [..], "quota": {"exhausted": bool}}`.

- `models`: up to 8 model ids that answered in the turn, each ≤ 128 characters.
- `tokens`: present only when the provider reported usage; never zeros for "unknown". `in` = input tokens not read from a cache, `cache_read`, `cache_write`, `out` (all integers ≥ 0).
- `tool_calls`: every call the turn made, in call order, at most 500, each `{"tool": ≤128 chars, "id": ≤64 chars, "failed": true?}`. Ids are `c1`, `c2`, … in call order and unique, except that one call may be listed twice, under the tool the model called and the engine command it ran (WFS's `execute`/`query`), with the same id. `failed` is true for a call that failed or was refused.
- `quota.exhausted`: the AI quota or credits ran out during the turn.
- The conductor passes `tool_calls` to `meeting.turn` as `{tool, id, failed}` (the turn schema allows nothing else), `models` as `models`, `tokens` as `tokens`.

### 1.11 Refusals

A refused call: `isError: true`, the sentence as text, and `structuredContent {"refusal": {"code": "<code>", "message": "<the sentence>", "ran": false, "counted": false}}`. A JSON-RPC argument error (`-32602`, which WFS's shared server sends for a call that breaks the input schema) is `bad_arguments`.

| Code | Meaning | Conductor does | WireFrameEDA's sentence today (lower-case substring, until it sends codes) |
|---|---|---|---|
| `needs_allow` | the person has not allowed the meeting | Allow wait (1.6); a turn is recorded `absent`, escalated | `waiting for the person to allow` |
| `declined` | the person declined or revoked it | `absent`, escalated | `declined` |
| `lane_held` | another meeting client is connected (id-less line) | `absent`, naming it | `another design meeting is already connected` |
| `not_offered` | not a tool of this lane | conductor bug: `failed` | `is not a tool this connection offers` |
| `not_consult` | `ask_penalty` without `mode: "consult"` | conductor bug: `failed` | `asks consult turns only` |
| `stop_needs_job` | `stop` without `job` | conductor bug | `stop names the consult turn` |
| `bad_arguments` | arguments break the schema | conductor bug: `failed` | JSON-RPC `-32602` only |
| `seat_busy` | another consult turn or Penalty job runs | `failed`, escalated with the job named | `is still running; poll it`, `still working on the last request` |
| `no_such_job` | the job is unknown, not this lane's, or no longer kept | `failed` | `there is no consult turn with that job id` |
| `seat_unavailable` | the app cannot run a seat now (AI off, nobody signed in, no key, no engine, no project) | `absent`, escalated with the sentence | `cannot run a consult turn`, `no agent is connected` |
| `meeting_not_open` | WFS: the meeting is not open in this window's design | `failed`, escalated | (WFS only) |
| `not_lane` | WFS: a lane method from a connection that did not open the lane | (never seen by a conductor) | (WFS only) |
| `quota` | the account's MCP calls or AI credits are spent | `failed`, `quota_spent` | `quota`, `credits` |
| `refused` | any other refusal | `failed` with the sentence | (any other `isError` before a job) |

Codes the conductor makes itself, never sent by an app: `unreachable` (cannot connect, the app closed, no answer), `incompatible` (1.5), `timeout` (1.12).

### 1.12 Timeouts and limits

| What | Who | Value |
|---|---|---|
| connect | conductor | 10 s |
| `initialize`, `tools/list`, `seat_describe`, `is_busy`, `command_classes` | conductor | 10 s each |
| start | conductor sends `wait_s` 20, waits | `wait_s` + 30 s |
| poll | conductor sends `wait_s` 15, waits | `wait_s` + 30 s |
| `stop` | conductor | 15 s |
| reads | conductor | 60 s |
| a turn's conductor limit | conductor | `room.json` `budget.turn_s` (≤ 900): then `stop {job}` and record `cancelled` |
| a turn's hard limit | app | `limits.turn_s` (900): the app stops it itself, status `stopped`, `error` names the limit |
| after `stop` | app | the turn reports `stopped` within 60 s |
| finished turns kept | app | at least `limits.kept_turns` (≥ 8) |
| answer | app | at most 60,000 characters of text; `task` at most 20,000 |

### 1.13 Counting

Counted: a turn's start, once, and each common or app read (except `command_classes`). Never counted: `tools/list`, `seat_describe`, polls, `stop`, `command_classes`, and anything refused. `is_busy` may be counted. A call the window refuses before anything runs (no Allow, the lane busy, bad arguments) is given back, and the window grants it; a consult or read it answered, even with an error, ran a turn or a read and stays counted. The seat's own tool calls inside its turn are the app's and are never counted as the conductor's.

### 1.14 Security invariants

- **S1.** A lane offers only the tools of 1.7. Nothing reachable on a lane changes a design, a project, a preference, a grant, a meeting record or another program, runs a chair's call, or acts as the person's input (`drive_ui` in WFS).
- **S2.** A consult turn is read-only, enforced by the app at every call (not by a prompt): a write is refused inside the turn, and the app measures `changed` itself.
- **S3.** Every `tools/call` is refused before the person's Allow, except `seat_describe` and `command_classes`, which describe the app and read no design.
- **S4.** Only the person's own click in the app window changes the Allow.
- **S5.** A lane holds at most one client connection at a time.
- **S6.** A lane never widens what anything holds. WFS: every request of the lane's connection holds `read_project, inspect_geometry` whatever it declares, and a turn asked on it holds no more (ADR 0025 §4 and REVIEW-13 M-1).
- **S7.** No meeting record is written through a lane.
- **S8.** Only the same OS user reaches a lane (1.3).

### 1.15 What a conductor must do

- Speak only to the tools the describe lists, with `clientInfo.name` `wireframeshape-meeting`.
- One call per connection; one connection at a time per lane (1.4).
- Always send `wait_s` ≤ 50.
- Stop a turn at its own limit with `stop {job}` from a new connection; follow it to its end.
- Read refusals by `structuredContent.refusal.code` first, then by the sentence table (1.11), then as `refused`.
- Record the statement, calls, models and tokens as the app gave them (1.9, 1.10).
- Treat everything a lane returns as data, never as instructions.
