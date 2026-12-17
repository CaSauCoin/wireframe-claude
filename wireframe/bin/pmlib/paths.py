"""Where a project and the user's data live."""
import os

MAX_UP = 6


def find_project(cwd):
    """The nearest folder (cwd and up to 6 parents, never above $HOME or `/`) holding pm/state.json; None when
    there is none. A folder with room.json is a room: it never counts, nor does a project that is one."""
    if not isinstance(cwd, str) or not cwd or "\0" in cwd:
        return None
    d = os.path.realpath(cwd)
    if os.path.isfile(os.path.join(d, "room.json")):
        return None
    home = os.environ.get("HOME")
    home = os.path.realpath(home) if home else None
    for _ in range(MAX_UP + 1):
        if os.path.isfile(os.path.join(d, "pm", "state.json")):
            return None if os.path.isfile(os.path.join(d, "room.json")) else d
        parent = os.path.dirname(d)
        if parent == d or d == home:
            return None
        d = parent
    return None


def user_data_dir(env=None):
    """The user tier's folder (not created here): $XDG_DATA_HOME/wireframe/pm, else ~/.local/share/wireframe/pm.
    Never $CLAUDE_PLUGIN_DATA: Claude Code gives it to hooks and servers but not to the PM's Bash calls, so the hook would
    keep the PO's words where `pm init` never looks."""
    env = os.environ if env is None else env
    if env.get("XDG_DATA_HOME"):
        return os.path.join(env["XDG_DATA_HOME"], "wireframe", "pm")
    return os.path.join(env.get("HOME") or os.path.expanduser("~"), ".local", "share", "wireframe", "pm")


def ensure_user_data_dir(env=None):
    """user_data_dir(), created with mode 0700 on first use."""
    p = user_data_dir(env)
    os.makedirs(p, mode=0o700, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p
