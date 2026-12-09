"""What each of the plugin's MCP servers is, decided by the folder Claude works in.

In a meeting room (a folder with room.json):
  wfs   WireFrameShape at the PM's scope (read_project,inspect_geometry,meeting_records), argv from config.wfs_argv
  wfe   the bridge to WireFrameEDA's socket; the room's guard lets the PM call only its read tools
  room  the conductor
Anywhere else, the person's own work:
  wfs   `wfs-mcp-server` (with --connect when a port is set) at the person's own grant
  wfe   the bridge to WireFrameEDA's socket, at the app's own grant
  room  a server whose only tool says this folder is not a meeting room and how to make one

plan() returns what to run and never runs it, so a test can hold every argv to the rules: no server is started
with the chair's flag or drive_ui (config.check_argv)."""
import os
import shutil
import socket

from . import config, userconfig

KINDS = ("wfs", "wfe", "room")
SETUP = "Run /wireframe-setup in Claude, or `<plugin>/bin/wireframe setup --wfs-server <path>` in a terminal."
NO_ROOM = ("This folder is not a design meeting room (it has no room.json), so the room's tools are off here. "
           "WireFrameShape (`wfs`) and WireFrameEDA (`wfe`) work as your own tools. To hold a meeting, make a room "
           "folder with `<plugin>/bin/room init <folder> --exchange <exchange folder> ...` and open Claude there.")


def room_dir(argv, env):
    if "--room" in argv:
        i = argv.index("--room")
        if i + 1 < len(argv):
            return argv[i + 1]
    for var in ("WIREFRAME_ROOM_DIR", "CLAUDE_PROJECT_DIR"):
        if env.get(var):
            return env[var]
    return os.getcwd()


def in_room(folder):
    return os.path.isfile(os.path.join(folder, "room.json"))


def _notice(name, text, tools=None):
    return ("notice", name, text, tools or {})


def _wfe(sock, bridge, env, windows):
    """The bridge to WireFrameEDA: the person's own wf-mcp-server when they named one; else this plugin's
    bridge (it waits for the app); on Windows, where it cannot run, the wf-mcp-server on PATH."""
    if bridge:
        if not (os.path.isfile(bridge) and os.access(bridge, os.X_OK)):
            return _notice("wfe", "The WireFrameEDA bridge set in your settings, %s, is not a program. %s" % (bridge, SETUP))
        return ("exec", [bridge])
    if not windows and hasattr(socket, "AF_UNIX"):
        return ("bridge", sock)
    found = shutil.which("wf-mcp-server", path=env.get("PATH"))
    if found:
        return ("exec", [found])
    return _notice("wfe", "WireFrameEDA's MCP bridge (wf-mcp-server, installed with WireFrameEDA) was not found on PATH. "
                          "Add WireFrameEDA's folder to PATH, or set the bridge: %s" % SETUP)


def _port(env, user):
    raw = env.get("WIREFRAME_WFS_PORT")
    if raw:
        try:
            port = int(raw)
        except ValueError:
            raise userconfig.UserConfigError("WIREFRAME_WFS_PORT must be a port number")
        if not 1 <= port <= 65535:
            raise userconfig.UserConfigError("WIREFRAME_WFS_PORT must be a port number")
        return port
    return user["wfs"]["port"]


def wfs_work_argv(server, port):
    argv = [server]
    if port:
        argv += ["--connect", "127.0.0.1:%d" % port]
    config.check_argv(argv)
    return argv


def room_state_outside(folder):
    def handler(_args):
        return {"room": False, "folder": folder, "why": NO_ROOM}
    return {"room_state": {"description": "Whether this folder is a design meeting room. Here it is not: the answer says how to make one. Reads only.",
                           "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                           "annotations": {"readOnlyHint": True}, "handler": handler}}


def plan(kind, argv, env=None, windows=None):
    """("exec", argv) | ("bridge", socket path) | ("conductor",) | ("notice", name, instructions, tools)."""
    env = os.environ if env is None else env
    windows = (os.name == "nt") if windows is None else windows
    if kind not in KINDS:
        raise ValueError("unknown server %r" % kind)
    folder = room_dir(argv, env)
    if in_room(folder):
        if kind == "room":
            return ("conductor",)      # it states a broken room.json itself, on room_state
        try:
            cfg = config.load(folder)
        except config.ConfigError as e:
            return _notice(kind, "This meeting room's room.json is not usable, so %s is off: %s" % (kind, e))
        if kind == "wfs":
            return ("exec", config.wfs_argv(cfg, "pm"))
        return _wfe(config.wfe_socket(cfg, env), None, env, windows)
    if kind == "room":
        from .worksetup import work_tools
        return _notice("room", NO_ROOM, work_tools(os.path.realpath(folder)))
    try:
        user = userconfig.load(env)
        port = _port(env, user)
    except userconfig.UserConfigError as e:
        return _notice(kind, "Your WireFrame settings are not usable, so %s is off: %s. %s" % (kind, e, SETUP))
    if kind == "wfe":
        sock = env.get("WIREFRAME_WFE_SOCKET") or user["wfe"]["socket"] or config.default_wfe_socket(env, windows)
        return _wfe(sock, env.get("WIREFRAME_WFE_BRIDGE") or user["wfe"]["bridge"], env, windows)
    server = env.get("WIREFRAME_WFS_SERVER") or user["wfs"]["server"]
    if server:
        if not (os.path.isfile(server) and os.access(server, os.X_OK)):
            return _notice("wfs", "WireFrameShape's MCP bridge set in your settings, %s, is not a program. %s" % (server, SETUP))
    else:
        server = shutil.which(config.DEFAULT_SERVER, path=env.get("PATH"))
        if not server:
            return _notice("wfs", "WireFrameShape's MCP bridge (wfs-mcp-server, installed with WireFrameShape) was not found on PATH, "
                                  "so its tools are off. %s" % SETUP)
    return ("exec", wfs_work_argv(server, port))


def plugin_version():
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    try:
        import json
        with open(os.path.join(here, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            v = json.load(f).get("version")
        return v if isinstance(v, str) else "0"
    except (OSError, ValueError):
        return "0"
