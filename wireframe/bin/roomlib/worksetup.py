"""The person's own setup outside a meeting room: what each server would run here, whether the apps answer,
and writing the settings file (userconfig). Used by `bin/wireframe` and by the `room` server's work-mode tools.
Reads change nothing; only apply() writes, and only the settings file."""
import os
import socket

from . import config, servers, userconfig


def _reach_unix(path):
    if not path or not hasattr(socket, "AF_UNIX"):
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(1.0)
        s.connect(path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def _reach_tcp(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


def _describe(action):
    if action[0] == "exec":
        return {"runs": action[1]}
    if action[0] == "bridge":
        return {"runs": "the plugin's bridge to WireFrameEDA", "socket": action[1]}
    if action[0] == "conductor":
        return {"runs": "the meeting room's conductor"}
    if action[3]:
        return {"tools": sorted(action[3]), "note": action[2]}
    return {"off": action[2]}


def check(folder=None, env=None, windows=None):
    """What the plugin does in `folder` and what is missing. Connects to nothing but WireFrameEDA's socket and
    WireFrameShape's control port, and only to see whether they answer."""
    env = dict(os.environ if env is None else env)
    folder = os.path.realpath(folder or servers.room_dir([], env))
    env["WIREFRAME_ROOM_DIR"] = folder
    room = servers.in_room(folder)
    out = {"folder": folder, "mode": "meeting room" if room else "work", "settings_file": userconfig.path(env),
           "servers": {}, "todo": []}
    try:
        out["settings"] = userconfig.load(env)
    except userconfig.UserConfigError as e:
        out["settings"] = None
        out["todo"].append("fix the settings file: %s" % e)
    for kind in servers.KINDS:
        action = servers.plan(kind, ["--room", folder], env, windows)
        out["servers"][kind] = _describe(action)
        if action[0] == "notice" and not (kind == "room" and not room):
            out["todo"].append("%s: %s" % (kind, action[2]))
    wfe = servers.plan("wfe", ["--room", folder], env, windows)
    if wfe[0] == "bridge":
        up = _reach_unix(wfe[1])
        out["servers"]["wfe"]["app_running"] = up
        if not up:
            out["todo"].append("start WireFrameEDA and open a project (its tools appear in Claude when it is up)")
    port = None
    if room:
        try:
            port = config.load(folder)["wfs"]["port"]
        except config.ConfigError:
            port = None
    elif out["settings"]:
        try:
            port = servers._port(env, out["settings"])
        except userconfig.UserConfigError:
            port = None
    if port:
        up = _reach_tcp(port)
        out["servers"]["wfs"]["window_port"] = port
        out["servers"]["wfs"]["window_answers"] = up
        if not up:
            out["todo"].append("start WireFrameShape's window with --control %d (or clear the port to let the bridge find the app itself)" % port)
    if room:
        out["todo"].append("this is a meeting room: run /wireframe:pm check for the room's own checks")
    out["ready"] = not [t for t in out["todo"] if not t.startswith("this is a meeting room")]
    return out


NAMES = {"wfs_server": ("wfs", "server", "wfs-mcp-server"), "wfe_bridge": ("wfe", "bridge", "wf-mcp-server"),
         "wfs_port": ("wfs", "port", None), "wfe_socket": ("wfe", "socket", None)}


def apply(changes, env=None, strict_names=False):
    """Set or clear (None) settings: keys wfs_server, wfs_port, wfe_socket, wfe_bridge. A program must exist and
    run; with strict_names (an agent's call) its file name must also start with the program's own name."""
    env = os.environ if env is None else env
    cfg = userconfig.load(env)
    for key, value in changes.items():
        if key not in NAMES:
            raise userconfig.UserConfigError("unknown setting %s (known: %s)" % (key, ", ".join(sorted(NAMES))))
        section, field, program = NAMES[key]
        if value is not None and program:
            if not (isinstance(value, str) and os.path.isabs(value) and os.path.isfile(value) and os.access(value, os.X_OK)):
                raise userconfig.UserConfigError("%s must be an absolute path to a program that exists: %r" % (key, value))
            if strict_names and not os.path.basename(value).lower().startswith(program):
                raise userconfig.UserConfigError("%s must be %s itself (its file name starts with %s)" % (key, program, program))
        cfg[section][field] = value
    path = userconfig.save(cfg, env)
    return {"saved": path, "settings": userconfig.load(env),
            "next": "Reconnect the plugin's servers (/mcp, then reconnect wfs and wfe) or restart Claude so they read it."}


def work_tools(folder):
    """The `room` server's tools outside a meeting room: whether this is a room, the check, and the settings."""
    tools = servers.room_state_outside(folder)
    tools["wireframe_check"] = {
        "description": "What the WireFrame plugin runs in this folder (work mode or meeting room), whether WireFrameEDA and "
                       "WireFrameShape answer, the settings file and what is still to do. Reads only.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
        "handler": lambda _a: check(folder)}
    tools["wireframe_setup"] = {
        "description": "Save the person's WireFrame settings (outside meeting rooms): wfs_server, the absolute path of "
                       "wfs-mcp-server (WireFrameShape's MCP bridge); wfs_port, the control port of WireFrameShape's window (omit to let the bridge find "
                       "the app); wfe_socket, WireFrameEDA's MCP socket when it is not the default; wfe_bridge, WireFrameEDA's "
                       "own wf-mcp-server to use instead of the plugin's bridge. null clears a setting. Ask the person for "
                       "each path; never guess one.",
        "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
            "wfs_server": {"type": "string", "maxLength": 4096}, "wfs_port": {"type": "integer", "minimum": 1, "maximum": 65535},
            "wfe_socket": {"type": "string", "maxLength": 4096}, "wfe_bridge": {"type": "string", "maxLength": 4096},
            "clear": {"type": "array", "maxItems": 4, "items": {"type": "string", "enum": sorted(NAMES)}}}},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        "handler": _setup_handler}
    return tools


def _setup_handler(args):
    from .mcp_server import ToolError
    changes = {k: v for k, v in args.items() if k != "clear"}
    for k in args.get("clear", []):
        changes[k] = None
    if not changes:
        raise ToolError("name at least one setting to save or clear")
    try:
        return apply(changes, strict_names=True)
    except userconfig.UserConfigError as e:
        raise ToolError(str(e))
