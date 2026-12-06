"""The PreToolUse rules of SPEC 1.4, in order; the first that matches wins. A decision is
(\"deny\" | \"allow\" | None, reason). The guard fails closed: any error denies."""
import os
import re

from . import ledger, policy

PLUGIN = "wireframe"
_NAME = re.compile(r"^mcp__(?:plugin_(?P<plugin>[A-Za-z0-9-]+?)_)?(?P<server>[A-Za-z0-9-]+)__(?P<tool>.+)$")

# execute and batch carry only commands WFS's pinned table (policy.py) classes `read`, the PM's records
# commands and the chair's calls; reads can also go through `query`, which the engine holds to reads.
# Never reachable by the room, whatever the scope (ADR 11).
NEVER_PREFIXES = ("ui.", "app.", "prefs.", "plugin.", "diagnostics.", "agent.")
WRITING_TOOLS = ("set_parameter", "save", "undo", "redo", "open", "new_design", "export", "quit_app", "preferences", "documents",
                 "agent_cursor", "cancel", "design_switch", "checkpoint", "configuration_apply", "insert_component", "link_lock",
                 "link_unlock", "wfs_sync_to_wfe", "wfs_import_wfe_snapshot", "wfs_generate_models", "wfs_plan_enclosure")
# WireFrameEDA's tools that only read (its own readOnlyHint list, WF_Mcp_Tools.cpp). In a room the plugin's
# `wfe` server is the PM's window on the electronics: these and nothing else. The seat answers through the
# conductor's lane (room_turns); call_tool, the agent and every write stay the person's.
WFE_READS = ("design_status", "read_design", "read_guide", "is_busy", "job_status", "list_design_tools", "list_projects",
             "list_commands", "read_transcript", "read_skill", "pipeline_status", "wfe_wfs_link_status",
             "wfe_read_mechanical_result")
CHAIR_PLAIN = ("meeting.decide", "meeting.defer", "meeting.require", "meeting.stop")
ANCHOR_FOR = {"meeting.decide": "item", "meeting.defer": "item", "meeting.require": "item"}
MAX_STEPS = 1000


def parse_tool(name):
    """(plugin, server, tool) of an MCP tool name, or (None, None, name)."""
    m = _NAME.match(name or "")
    if not m:
        return None, None, name
    return m.group("plugin"), m.group("server"), m.group("tool")


def is_room_server(plugin, server, want=None):
    return plugin == PLUGIN and (want is None or server == want)


def is_chair_call(command, params):
    """wireframeshape_engine::cmd::is_chair_call, as the guard reads it."""
    p = params if isinstance(params, dict) else {}

    def setv(k):
        v = p.get(k)
        return v is not None and v is not False

    if command in CHAIR_PLAIN:
        return True
    if command in ("meeting.minutes", "meeting.revise"):
        return p.get("approve") is True
    if command == "meeting.agenda":
        return p.get("approve") is True or p.get("repin") is True or setv("extend") or setv("one_sided")
    return False


def steps_of(tool, args):
    """The engine commands a wfs call would run, as [(command, params)]; None when it cannot be read
    (a batch with a path, a malformed batch). Wrapper steps (execute, query) are unwrapped."""
    def unwrap(cmd, params, depth=0):
        for _ in range(4):
            if cmd in ("execute", "query") and isinstance(params, dict) and isinstance(params.get("command"), str):
                cmd, params = params["command"], params.get("params") if isinstance(params.get("params"), dict) else {}
            else:
                break
        # the engine finds a command whatever its case: rules read it lower-cased and trimmed
        return cmd.strip().lower(), params if isinstance(params, dict) else {}

    if tool in ("execute", "query"):
        c = args.get("command")
        if not isinstance(c, str):
            return None
        return [unwrap(c, args.get("params") if isinstance(args.get("params"), dict) else {})]
    if tool == "batch":
        if "path" in args:
            return None
        cmds = args.get("commands")
        if not isinstance(cmds, list) or len(cmds) > MAX_STEPS:
            return None
        out = []
        for s in cmds:
            if not isinstance(s, dict):
                return None
            c = s.get("command", s.get("id"))
            if not isinstance(c, str):
                return None
            out.append(unwrap(c, s.get("params") if isinstance(s.get("params"), dict) else {}))
        return out
    return []


def decide(ev, cfg, room):
    """The guard's decision for a PreToolUse event: (decision, reason)."""
    tool_name = ev.get("tool_name")
    args = ev.get("tool_input")
    if not isinstance(tool_name, str):
        return "deny", "the hook input names no tool"
    if not isinstance(args, dict):
        args = {}
    mode = ev.get("permission_mode")
    plugin, server, tool = parse_tool(tool_name)
    room_tool = is_room_server(plugin, server)
    # 1
    if mode == "bypassPermissions" and (room_tool or tool_name in ("Write", "Edit")):
        return "deny", "the room runs with prompts on; leave bypass mode"
    # 2
    if tool_name in ("Bash", "Agent", "Task", "NotebookEdit"):
        return "deny", "the room's session has no shell, no subagents and no notebooks in stage 1"
    # 3
    if tool_name in ("Write", "Edit"):
        return writable_decision(args.get("file_path"), room)
    # 4
    if server is not None and not room_tool and server in cfg["deny_servers"]:
        return "deny", "use the room's servers: %s is the person's own, with a full grant" % server
    # 5
    if is_room_server(plugin, server, "room"):
        return "allow", "the conductor does its own checks"
    if is_room_server(plugin, server, "wfe"):               # 12
        if tool in WFE_READS:
            return None, None
        if tool == "ask_penalty":
            return "deny", "the conductor asks WireFrameEDA's Penalty: use room_turns"
        return "deny", "in a meeting room the PM only reads WireFrameEDA (%s is not a read); the electronics seat works through room_turns" % tool
    if not is_room_server(plugin, server, "wfs"):
        return None, None
    # --- on wfs
    if tool == "ask_penalty":                               # 6
        return "deny", "the conductor asks Penalty: use room_turns"
    if tool in WRITING_TOOLS:                               # 10 (tools)
        return "deny", "the room's WFS grant never writes a design (%s)" % tool
    steps = steps_of(tool, args)
    if steps is None:
        return "deny", "the room cannot read what this %s would run; send plain steps, never a batch path" % tool
    for cmd, params in steps:
        if cmd == "meeting.turn":                           # 7
            return "deny", "the conductor records turns: use room_turns, room_wait and room_check"
        if cmd == "meeting.ask":                            # 8
            return "deny", "stage 1: put the PO's question in the next prompt"
    for cmd, params in steps:
        if cmd.startswith(NEVER_PREFIXES):                  # 10 (never granted)
            return "deny", "%s is never the room's: no scope grants it" % cmd
    for cmd, params in steps:
        if is_chair_call(cmd, params):                      # 9
            if tool == "batch" and len(steps) > 1:
                return "deny", "send a chair's call on its own, never in a batch"
            return chair_decision(cmd, params, room)
    if tool in ("execute", "batch"):                        # 10 (commands)
        for cmd, params in steps:
            ok, why = policy.execute_allowed(cmd)
            if not ok:
                return "deny", why + "; use query for reads"
    return None, None                                       # 11


_NAME_OK = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
WRITE_REFUSED = "the room's records are the hooks' and the conductor's: the PM writes prompts and summaries only"


def writable_path(path, room):
    """True when `path` (resolved, symlinks included) is one of the few files the PM may write in the room
    folder: meetings/<id>/prompts/<name>.md, meetings/<id>/summary.md or <room>/summary.md."""
    from .paths import PathRefused, inside
    try:
        real = inside(path, room)
    except PathRefused:
        return False
    rel = os.path.relpath(real, os.path.realpath(room)).split(os.sep)
    try:
        if rel == ["summary.md"]:
            return True
        if len(rel) == 3 and rel[0] == "meetings" and rel[2] == "summary.md":
            ledger._meeting_dir(room, rel[1])
            return True
        if len(rel) == 4 and rel[0] == "meetings" and rel[2] == "prompts" and rel[3].endswith(".md"):
            ledger._meeting_dir(room, rel[1])
            return bool(_NAME_OK.match(rel[3][:-3]))
    except ValueError:
        return False
    return False


def writable_decision(path, room):
    from .paths import PathRefused, inside
    try:
        inside(path, room)
    except PathRefused:
        return "deny", "Write and Edit are allowed only inside the room folder"
    if not writable_path(path, room):
        return "deny", WRITE_REFUSED
    return None, None


def chair_decision(cmd, params, room):
    said = params.get("said")
    if not isinstance(said, str) or not said.strip():
        return "deny", "a chair's call needs `said`: the PO's own words, copied from what the PO typed"
    anchor = anchor_time(cmd, params, room)
    if anchor is None:
        return "deny", "no anchor for this chair's call yet (%s): the PM has not put it to the PO" % anchor_name(cmd)
    if not ledger.said_found(room, said, anchor):
        return "deny", "`said` is not, word for word, in a message the PO typed after %s" % anchor_name(cmd)
    return None, None


def anchor_name(cmd):
    return {"meeting.decide": "the item's meeting.options", "meeting.defer": "the item's meeting.options",
            "meeting.require": "the item's meeting.options", "meeting.minutes": "meeting.minutes"}.get(cmd, "meeting.start")


def anchor_time(cmd, params, room):
    """The time after which the PO's words count: for an item's decide, defer or require the latest
    meeting.options for that item; for minutes the latest meeting.minutes; for the agenda and stop meeting.start."""
    def last(pred):
        ts = [e.get("t", 0) for e in ledger.ledger_since(room, 0.0, pred)]
        return max(ts) if ts else None

    mid = params.get("meeting")
    if cmd in ("meeting.decide", "meeting.defer", "meeting.require"):
        item = params.get("item")
        return last(lambda e: e.get("command") == "meeting.options" and e.get("item") == item and (mid is None or e.get("meeting") in (None, mid)))
    if cmd == "meeting.minutes":
        return last(lambda e: e.get("command") == "meeting.minutes" and not e.get("chair"))
    return last(lambda e: e.get("command") == "meeting.start")
