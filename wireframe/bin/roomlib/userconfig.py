"""The person's own settings for the plugin outside a meeting room: where WireFrameShape's MCP bridge (wfs-mcp-server) is and which
port its window listens on, and, when the default does not fit, WireFrameEDA's socket or its own bridge.

Kept in <config home>/wireframe/claude.json (XDG_CONFIG_HOME or ~/.config; %APPDATA% on Windows), written by
`wireframe setup`, read by `room-server` when the folder Claude works in is not a meeting room. A room folder
keeps its own settings in room.json; this file never widens what a room allows."""
import json
import os

from . import jsonio

KNOWN = {"wfs", "wfe"}


class UserConfigError(ValueError):
    pass


def path(env=None):
    env = os.environ if env is None else env
    if os.name == "nt" and env.get("APPDATA"):
        base = env["APPDATA"]
    else:
        base = env.get("XDG_CONFIG_HOME") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".config")
    return os.path.join(base, "wireframe", "claude.json")


def _need(cond, why):
    if not cond:
        raise UserConfigError(why)


def validate(raw):
    """The settings with defaults; UserConfigError when they are not acceptable."""
    _need(isinstance(raw, dict), "claude.json must be an object")
    extra = set(raw) - KNOWN
    _need(not extra, "unknown keys in claude.json: %s" % ", ".join(sorted(extra)))
    wfs = raw.get("wfs", {})
    _need(isinstance(wfs, dict) and set(wfs) <= {"server", "cli", "port"}, "wfs takes server and port")
    # wfs.cli (the development CLI, which no package ships) is still read so an old file loads; nothing starts it here
    for key in ("server", "cli"):
        v = wfs.get(key)
        _need(v is None or (isinstance(v, str) and os.path.isabs(v) and "\0" not in v), "wfs.%s must be an absolute path" % key)
    port = wfs.get("port")
    _need(port is None or (isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535),
          "wfs.port must be a port number")
    wfe = raw.get("wfe", {})
    _need(isinstance(wfe, dict) and set(wfe) <= {"socket", "bridge"}, "wfe takes socket and bridge")
    for key in ("socket", "bridge"):
        v = wfe.get(key)
        _need(v is None or (isinstance(v, str) and os.path.isabs(v) and "\0" not in v), "wfe.%s must be an absolute path" % key)
    return {"wfs": {"server": wfs.get("server"), "cli": wfs.get("cli"), "port": port}, "wfe": {"socket": wfe.get("socket"), "bridge": wfe.get("bridge")}}


def load(env=None):
    """The person's settings, or the defaults when there is no file. A file that does not parse is an error:
    a server started on half a configuration would reach the wrong app."""
    p = path(env)
    if not os.path.isfile(p):
        return validate({})
    try:
        with open(p, "rb") as f:
            data = f.read(100_001)
    except OSError as e:
        raise UserConfigError("cannot read %s: %s" % (p, e))
    _need(len(data) <= 100_000, "%s is too large" % p)
    try:
        raw = jsonio.loads(data)
    except jsonio.Hostile as e:
        raise UserConfigError("%s: %s" % (p, e))
    return validate(raw)


def save(cfg, env=None):
    """Write the settings (validated first) atomically; returns the path."""
    clean = validate(cfg)
    out = {"wfs": {k: v for k, v in clean["wfs"].items() if v is not None},
           "wfe": {k: v for k, v in clean["wfe"].items() if v is not None}}
    out = {k: v for k, v in out.items() if v}
    p = path(env)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=2) + "\n")
    os.replace(tmp, p)
    return p
