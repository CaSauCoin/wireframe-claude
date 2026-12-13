"""room.json: load, validate, defaults. It never carries --meeting-chair or drive_ui, and the argv
of every WFS server the room starts is built here, from constants, so a test can inspect it."""
import json
import os
import shutil
import sys

from . import jsonio

# ADR 0019 section 4: a budget above these is refused. Only the chair extends a meeting.
BUDGET_MAX = {"rounds": 3, "pushbacks": 2, "wall_s": 5400, "input_tokens": 20_000_000, "turn_s": 900}
DEFAULT_DENY_SERVERS = ["wireframeshape", "wireframeshape-live", "wireframe"]

# What each WFS server of the room holds (ADR section 3). No scope here is drive_ui, and no
# argument is --meeting-chair; tests/test_config.py holds the whole list to that.
SCOPE_PM = "read_project,inspect_geometry,meeting_records"
SCOPE_RECORD = "read_project,meeting_records"    # the recording child
FORBIDDEN_WORDS = ("--meeting-chair", "meeting_chair", "drive_ui", "WIREFRAMESHAPE_MEETING_CHAIR")
DEFAULT_SERVER = "wfs-mcp-server"
MAC_APP_BRIDGE = os.path.join("WireFrameShape.app", "Contents", "MacOS", DEFAULT_SERVER)    # where the .dmg's app keeps the bridge
DEV_CLI = "wireframeshape-cli"    # the development CLI: only the dry run (--headless) starts it, and no package ships it
MISSING_SERVER = ("wfs.server is missing: room.json has wfs.cli, but WireFrameShape no longer ships a command-line tool and "
                  "the room does not start it. Put the path of WireFrameShape's MCP bridge in wfs.server "
                  "(\"wfs\": {\"server\": \"/path/to/wfs-mcp-server\"}, or run room init --update --wfs-server PATH); "
                  "wfs.cli is kept only for a dry run")
CLIENT_NAMES = {"record": "wireframe-room-recorder", "pm": "wireframe-room-pm"}


class ConfigError(ValueError):
    pass


def _walk_strings(value, depth=0):
    if depth > 64:
        raise ConfigError("room.json is nested too deeply")
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk_strings(k, depth + 1)
            yield from _walk_strings(v, depth + 1)
    elif isinstance(value, list):
        for v in value:
            yield from _walk_strings(v, depth + 1)


def _need(cond, why):
    if not cond:
        raise ConfigError(why)


def validate(raw):
    """The room's configuration with defaults filled; ConfigError when it is not acceptable."""
    _need(isinstance(raw, dict), "room.json must be an object")
    for s in _walk_strings(raw):
        for bad in FORBIDDEN_WORDS:
            _need(bad not in s, "room.json must never mention %s: the chair is a person's click, never an agent's" % bad)
    known = {"room", "product", "exchange", "boards", "wfs", "wfe", "po_language", "deny_servers", "budget", "dryrun"}
    extra = set(raw) - known
    _need(not extra, "unknown room.json keys: %s" % ", ".join(sorted(extra)))
    _need(raw.get("room") == 1, "room.json needs \"room\": 1")
    cfg = {"room": 1}
    cfg["product"] = raw.get("product", "")
    _need(isinstance(cfg["product"], str) and len(cfg["product"]) <= 200, "product must be text")
    ex = raw.get("exchange")
    _need(isinstance(ex, str) and os.path.isabs(ex), "exchange must be an absolute path")
    cfg["exchange"] = ex
    boards = raw.get("boards", [])
    _need(isinstance(boards, list) and len(boards) <= 32 and all(isinstance(b, str) and b and len(b) <= 64 for b in boards), "boards must be a short list of ids")
    cfg["boards"] = boards
    wfs = raw.get("wfs", {})
    _need(isinstance(wfs, dict) and set(wfs) <= {"server", "cli", "port", "orchestrate"}, "wfs takes server, cli, port, orchestrate")
    port = wfs.get("port", 7878)
    _need(isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535, "wfs.port must be a port number")
    for key in ("server", "cli"):
        v = wfs.get(key, "x")
        _need(isinstance(v, str) and v and "\0" not in v, "wfs.%s must be a path" % key)
    _need(isinstance(wfs.get("orchestrate", False), bool), "wfs.orchestrate must be true or false")
    dry = raw.get("dryrun", False)
    _need(isinstance(dry, bool), "dryrun must be true or false")
    server = wfs.get("server")
    if server is None and not dry:
        # wfs.cli (the development CLI) is never started for the PM, the recorder or the lane: say so instead of falling back
        _need("cli" not in wfs, MISSING_SERVER)
        server = DEFAULT_SERVER
    cfg["wfs"] = {"port": port}
    if server:
        cfg["wfs"]["server"] = server
    if "cli" in wfs:
        cfg["wfs"]["cli"] = wfs["cli"]
    # wfs.orchestrate is still accepted so an old room.json loads, but nothing reads it
    cfg["notes"] = ["wfs.orchestrate is no longer used: the mechanics seat answers on WFS's seat lane"] if "orchestrate" in wfs else []
    wfe = raw.get("wfe", {})
    _need(isinstance(wfe, dict) and set(wfe) <= {"socket"}, "wfe takes socket")
    sock = wfe.get("socket")
    _need(sock is None or (isinstance(sock, str) and os.path.isabs(sock)), "wfe.socket must be null or an absolute path")
    cfg["wfe"] = {"socket": sock}
    lang = raw.get("po_language", "en")
    _need(isinstance(lang, str) and 2 <= len(lang) <= 10, "po_language must be a language code")
    cfg["po_language"] = lang
    deny = raw.get("deny_servers", DEFAULT_DENY_SERVERS)
    _need(isinstance(deny, list) and all(isinstance(d, str) and d for d in deny), "deny_servers must be a list of names")
    cfg["deny_servers"] = sorted(set(deny) | set(DEFAULT_DENY_SERVERS))
    budget = dict(BUDGET_MAX)
    b = raw.get("budget", {})
    _need(isinstance(b, dict) and set(b) <= set(BUDGET_MAX), "budget takes %s" % ", ".join(BUDGET_MAX))
    for k, v in b.items():
        _need(isinstance(v, int) and not isinstance(v, bool) and v >= 1, "budget.%s must be a positive whole number" % k)
        _need(v <= BUDGET_MAX[k], "budget.%s is above ADR 0019's %d: only the chair extends a budget" % (k, BUDGET_MAX[k]))
        budget[k] = v
    cfg["budget"] = budget
    cfg["dryrun"] = dry
    return cfg


def load(room_dir):
    path = os.path.join(room_dir, "room.json")
    try:
        with open(path, "rb") as f:
            data = f.read(1_000_001)
    except OSError as e:
        raise ConfigError("cannot read %s: %s" % (path, e))
    _need(len(data) <= 1_000_000, "room.json is too large")
    try:
        raw = jsonio.loads(data)
    except jsonio.Hostile as e:
        raise ConfigError("room.json: %s" % e)
    cfg = validate(raw)
    cfg["dir"] = os.path.realpath(room_dir)
    return cfg


def wfs_argv(cfg, kind, env=None, platform=None, app_dirs=None):
    """The argv of a WFS server: kind is pm or record. Built from constants only. (The mechanics seat's lane is seat_lane's.)"""
    _need(kind in ("pm", "record"), "unknown server kind")
    scope = {"pm": SCOPE_PM, "record": SCOPE_RECORD}[kind]
    if cfg.get("dryrun"):
        argv = [cfg["wfs"].get("cli") or DEV_CLI, "mcp", "--headless"]     # the one use of the development CLI
    else:
        argv = [_server(cfg, env, platform, app_dirs), "--connect", "127.0.0.1:%d" % cfg["wfs"]["port"]]
    argv += ["--scope", scope, "--allow-path", cfg["exchange"]]
    check_argv(argv)
    return argv


def _is_program(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def mac_app_dirs(env=None):
    """Where a Mac keeps apps: /Applications, then ~/Applications (HOME from env)."""
    env = os.environ if env is None else env
    home = env.get("HOME") or os.path.expanduser("~")
    return ["/Applications", os.path.join(home, "Applications")]


def find_wfs_server(env=None, platform=None, app_dirs=None):
    """Where WireFrameShape's MCP bridge is, when nothing names it: PATH first, then, on macOS only, inside
    WireFrameShape.app in /Applications and ~/Applications (Claude from the Dock has only the system's short PATH, and
    the .dmg's app is never on it). A candidate counts only when it is an executable file. None when not found.
    platform and app_dirs are injectable for tests; the person's own settings are the caller's business."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    found = shutil.which(DEFAULT_SERVER, path=env.get("PATH"))
    if found:
        return found
    if platform == "darwin":
        for d in (mac_app_dirs(env) if app_dirs is None else app_dirs):
            cand = os.path.join(d, MAC_APP_BRIDGE)
            if _is_program(cand):
                return cand
    return None


def missing_wfs_notice(setup_hint, platform=None, app_dirs=None, env=None):
    """The words for a miss. On macOS they name the Applications folders that were looked in."""
    platform = sys.platform if platform is None else platform
    base = "WireFrameShape's MCP bridge (wfs-mcp-server, installed with WireFrameShape) was not found on PATH"
    if platform == "darwin":
        looked = " or ".join(os.path.join(d, MAC_APP_BRIDGE) for d in (mac_app_dirs(env) if app_dirs is None else app_dirs))
        return "%s, nor at %s, so its tools are off. If WireFrameShape is installed somewhere else, %s" % (base, looked, setup_hint[0].lower() + setup_hint[1:])
    return "%s, so its tools are off. %s" % (base, setup_hint)


def _server(cfg, env=None, platform=None, app_dirs=None):
    _need(cfg["wfs"].get("server"), MISSING_SERVER)
    server = cfg["wfs"]["server"]
    if server == DEFAULT_SERVER:        # the bare default name: resolve it now; room.json stays as written
        return find_wfs_server(env, platform, app_dirs) or server
    return server


def check_argv(argv):
    for a in argv:
        for bad in FORBIDDEN_WORDS:
            _need(bad not in str(a), "refusing to start a program with %s" % bad)


def default_wfe_socket(env=None, windows=None):
    """Where WireFrameEDA listens (WfMcp::socketPath): $XDG_RUNTIME_DIR/wireframe/mcp.sock, else
    $HOME/.wireframe/mcp.sock; on Windows %LOCALAPPDATA% stands in for the runtime directory and
    %USERPROFILE% for HOME. None when there is nowhere to look."""
    env = os.environ if env is None else env
    windows = (os.name == "nt") if windows is None else windows
    run, home = env.get("XDG_RUNTIME_DIR") or "", env.get("HOME") or ""
    if windows:
        run = run or env.get("LOCALAPPDATA") or ""
        home = home or env.get("USERPROFILE") or ""
    if run:
        return os.path.join(run, "wireframe", "mcp.sock")
    if home:
        return os.path.join(home, ".wireframe", "mcp.sock")
    return None


def wfe_socket(cfg, env=None):
    """WireFrameEDA's socket: room.json's wfe.socket, else where the app listens."""
    if cfg["wfe"]["socket"]:
        return cfg["wfe"]["socket"]
    return default_wfe_socket(env)


def seat_lane(cfg, seat, env=None, platform=None, app_dirs=None):
    """The lane of a seat (seat protocol 1.0): WFS's MCP bridge in its meeting-lane mode for mechanics, WireFrameEDA's
    socket for electronics; None in a dry run (the seats are stand-ins). The argv is exactly [server, "--meeting-lane", "--connect", "127.0.0.1:<port>"]:
    no scope, no token, no chair."""
    from .seat_client import ProcessLane, SocketLane
    _need(seat in ("mechanics", "electronics"), "unknown seat")
    if cfg.get("dryrun"):
        return None
    if seat == "mechanics":
        argv = [_server(cfg, env, platform, app_dirs), "--meeting-lane", "--connect", "127.0.0.1:%d" % cfg["wfs"]["port"]]
        check_argv(argv)
        return ProcessLane(argv)
    return SocketLane(wfe_socket(cfg))
