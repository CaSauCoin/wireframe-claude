"""The plugin's hooks: dispatch by event. Every hook does nothing unless <cwd>/room.json exists and
parses (or the folder is a PM project: pmlib/hooks.py). PreToolUse fails closed (a deny with the reason); the others log a failure and let the
session go on."""
import json
import os
import sys
import time

from . import config, guard, jsonio, ledger, state


def _load(ev):
    cwd = ev.get("cwd") if isinstance(ev, dict) else None
    if not isinstance(cwd, str) or not os.path.isfile(os.path.join(cwd, "room.json")):
        return None
    try:
        return config.load(cwd)
    except config.ConfigError:
        return None


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason[:600]}}


def pre_tool_use(ev, cfg):
    decision, reason = guard.decide(ev, cfg, cfg["dir"])
    if decision is None:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason[:600]}}


def _json_text(resp):
    """The result as a PostToolUse hook sees it: content blocks, a JSON string (the structuredContent), or an object."""
    if isinstance(resp, str):
        try:
            return jsonio.loads(resp)
        except jsonio.Hostile:
            return None
    if isinstance(resp, list):
        for b in resp:
            if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
                try:
                    return jsonio.loads(b["text"])
                except jsonio.Hostile:
                    return None
    return resp if isinstance(resp, dict) else None


def _action_of(resp):
    """(action number, source) from a result, or (None, "pending"). A hook is never given the result's `_meta`
    (WFS's real replies carry the action only there), so this finds it only if a reply holds it inside
    its structuredContent; otherwise the conductor resolves it later from the action log."""
    if isinstance(resp, dict) and isinstance(resp.get("_meta"), dict) and isinstance(resp["_meta"].get("action"), int):
        return resp["_meta"]["action"], "_meta"
    body = _json_text(resp)
    if isinstance(body, dict):
        for holder in (body, body.get("_meta") if isinstance(body.get("_meta"), dict) else {}, body.get("structuredContent") if isinstance(body.get("structuredContent"), dict) else {}):
            v = holder.get("action")
            if isinstance(v, int) and not isinstance(v, bool):
                return v, "structuredContent"
    return None, "pending"


def post_tool_use(ev, cfg):
    name = ev.get("tool_name")
    plugin, server, tool = guard.parse_tool(name if isinstance(name, str) else "")
    if plugin != guard.PLUGIN:
        return None
    args = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
    action, source = _action_of(ev.get("tool_response"))
    entry = {"tool": tool, "server": server, "args_sha256": ledger.args_hash(args), "agent_id": ev.get("agent_id"),
             "session_id": ev.get("session_id"), "action": action, "action_source": source}
    if server == "wfs":
        steps = guard.steps_of(tool, args) or []
        if steps:
            cmd, params = steps[0]
            entry["command"] = cmd
            entry["params_sha256"] = ledger.args_hash(params)
            if cmd == "meeting.options":
                entry["item"] = params.get("item")
            if "meeting" in params:
                entry["meeting"] = params.get("meeting")
            if guard.is_chair_call(cmd, params):
                entry["chair"] = True
    ledger.append_ledger(cfg["dir"], entry)
    return None


def user_prompt_submit(ev, cfg):
    text = ev.get("prompt")
    if isinstance(text, str):
        # only what the person typed is kept: harness notifications are not the PO speaking
        ledger.append_po(cfg["dir"], ev.get("session_id"), text)
    return None


def context(ev, cfg, name):
    head = state.head_summary(cfg["dir"])
    lines = ["Room context (%s)." % name]
    if head:
        lines.append(head)
    lines.append("permission mode: %s" % (ev.get("permission_mode") or "unknown"))
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": "\n".join(lines)[:6000]}}


HANDLERS = {"PreToolUse": pre_tool_use, "PostToolUse": post_tool_use, "UserPromptSubmit": user_prompt_submit,
            "SessionStart": lambda ev, cfg: context(ev, cfg, "SessionStart"), "PreCompact": lambda ev, cfg: context(ev, cfg, "PreCompact")}


def run_event(raw, hint=None):
    """The output object (or None) for the hook's stdin bytes; `hint` is the event named on the command
    line. Never raises. Unreadable input to a PreToolUse hook is denied (fail closed)."""
    event = hint
    try:
        ev = jsonio.loads(raw)
        if not isinstance(ev, dict):
            raise jsonio.Hostile("hook input is not an object")
        event = ev.get("hook_event_name") or hint
        handler = HANDLERS.get(event)
        cfg = _load(ev)
        if cfg is None:
            return _project(event, ev)
        if handler is None:
            return None
        return handler(ev, cfg)
    except Exception as e:
        if event == "PreToolUse":
            # in a room folder only: elsewhere the hook does nothing
            if os.path.isfile(os.path.join(os.getcwd(), "room.json")) or _cwd_of(raw):
                return _deny("the room's guard failed (%s): refused" % type(e).__name__)
            return None
        sys.stderr.write("room hook %s failed: %s\n" % (event, type(e).__name__))
        return None


def _project(event, ev):
    """The hook in a project folder (one with pm/state.json, never a room): bin/pmlib/hooks.py. A PreToolUse that fails is denied."""
    try:
        from pmlib import hooks as pm_hooks, paths as pm_paths
        root = pm_paths.find_project(ev.get("cwd"))
    except Exception:
        return None
    if root is None:
        _inbox(event, ev)
        return None
    if event not in pm_hooks.HANDLERS:
        return None
    try:
        return pm_hooks.run(event, ev, root)
    except Exception as e:
        if event == "PreToolUse":
            return _deny("the project guard failed (%s): refused" % type(e).__name__)
        sys.stderr.write("pm hook %s failed: %s\n" % (event, type(e).__name__))
        return None


def _inbox(event, ev):
    """No room and no project: the PO's /wireframe:pm and /wireframe:init words are kept for `pm init` (pmlib/inbox.py). Never raises."""
    cwd = ev.get("cwd")
    if event != "UserPromptSubmit" or not isinstance(cwd, str) or not cwd or os.path.isfile(os.path.join(cwd, "room.json")):
        return
    try:
        from pmlib import inbox
        kept, _ = ledger.person_text(ev.get("prompt"))
        if kept is not None:
            inbox.record(ev, kept)
    except Exception as e:
        sys.stderr.write("pm inbox failed: %s\n" % type(e).__name__)


def _cwd_of(raw):
    try:
        ev = jsonio.loads(raw)
        return isinstance(ev, dict) and os.path.isfile(os.path.join(str(ev.get("cwd")), "room.json"))
    except Exception:
        return False


def main(argv):
    raw = sys.stdin.buffer.read(jsonio.MAX_RAW_BYTES + 1)
    out = run_event(raw, argv[1] if len(argv) > 1 else None)
    if out is not None:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
    return 0
