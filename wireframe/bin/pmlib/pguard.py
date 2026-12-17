"""The project guard (PreToolUse in a folder with pm/state.json). decide() gives (\"deny\", reason) or (None, None); None leaves
the choice to Claude's own permission prompts. Fails closed: the hook denies when this raises."""
import os
import re

from roomlib import guard, policy

from . import members, redact, store

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
NOT_THE_PM = "the PM does not edit designs; send a work order (pm job new, then ask_penalty or run_command)"
_WRITEISH = re.compile(r">|(?<![\w./-])(?:tee|cp|mv|rm|truncate|dd|ln|install|touch|python[0-9.]*|perl|ruby|node|awk)(?![\w-])|(?<![\w-])sed\b[^|;&\n]*\s-[A-Za-z]*i")
_NAMES = re.compile(r"(?<![\w-])(?:state\.json|ledger\.jsonl|estimate\.json|\.pending|jobs|pm/hlr|pm/gates|contracts/interface(?:\.v[0-9]+)?\.json)(?![\w-])")
_CONTRACT = re.compile(r"^interface(?:\.v[0-9]+)?\.json$")


def _abs(path, cwd, root):
    base = cwd if isinstance(cwd, str) and cwd else root
    return os.path.realpath(path if os.path.isabs(path) else os.path.join(base, path))


def _protected(real, root):
    pm = os.path.join(os.path.realpath(root), "pm")
    if real in (os.path.join(pm, "state.json"), os.path.join(pm, "ledger.jsonl"), os.path.join(pm, "plan", "estimate.json")):
        return True
    if os.path.dirname(real) == os.path.join(pm, "contracts") and _CONTRACT.match(os.path.basename(real)):
        return True
    return any(real == os.path.join(pm, d) or real.startswith(os.path.join(pm, d) + os.sep) for d in ("jobs", ".pending", "hlr", "gates"))


def _inside_pm(real, root):
    pm = os.path.join(os.path.realpath(root), "pm")
    return real == pm or real.startswith(pm + os.sep)


def _texts(tool, args):
    """The text a write tool would put in a file."""
    if tool == "Write":
        return [args.get("content")]
    if tool == "Edit":
        return [args.get("new_string")]
    if tool == "MultiEdit":
        return [e.get("new_string") for e in args.get("edits") or [] if isinstance(e, dict)]
    return [args.get("new_source")]


def _deny(root, ev, reason, session=None):
    reason = reason[:600]
    try:
        store.append_ledger(root, "deny", ev.get("session_id"), tool=str(ev.get("tool_name"))[:200], reason=reason)
    except Exception:
        pass
    return "deny", reason


def _queued_job(root, member):
    """The job a dispatch to `member` would link to: the oldest queued one (the hook links the same)."""
    return next((j for j in store.list_jobs(root) if j.get("member") == member and j.get("state") == "queued"), None)


def _running_jobs(root, member):
    """The member's jobs that are working or waiting for input."""
    return [j for j in store.list_jobs(root) if j.get("member") == member and j.get("state") in ("working", "input_required")]


def _passes_cap(job, caps, used):
    """The refusal for the first of tokens, member_calls, minutes where used + this job's expected would pass a set cap."""
    for u in ("tokens", "member_calls", "minutes"):
        cap, e = caps.get(u), (job.get("budget") or {}).get(u)
        if cap is not None and e is not None and used.get(u, 0) + e > cap:
            n = used.get(u, 0)
            return ("%s: used %s + this job's expected %s would pass the cap %s; ask the PO (raise the cap by a named number, cut scope, or stop)"
                    % (u, ("%g" % round(n, 1)) if isinstance(n, float) else n, e, cap))
    return None


def decide(ev, root, st):
    """(\"deny\", reason) or (None, None) for a PreToolUse event in project `root` whose state is `st`."""
    name = ev.get("tool_name")
    args = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
    if not isinstance(name, str):
        return _deny(root, ev, "the hook input names no tool")
    cwd = ev.get("cwd")
    # 1: the PM's records, even with the guard off
    if name in WRITE_TOOLS:
        p = args.get("file_path") if name != "NotebookEdit" else args.get("notebook_path")
        if not isinstance(p, str) or not p or "\0" in p:
            return _deny(root, ev, "%s names no usable path" % name)
        real = _abs(p, cwd, root)
        if _protected(real, root):
            return _deny(root, ev, "only bin/pm and the hooks write %s" % os.path.relpath(real, os.path.realpath(root)))
    if name == "Bash":
        cmd = args.get("command")
        if isinstance(cmd, str) and _NAMES.search(cmd) and _WRITEISH.search(cmd):
            return _deny(root, ev, "only bin/pm and the hooks write pm/state.json, pm/ledger.jsonl, pm/plan/estimate.json, pm/jobs, pm/hlr, pm/gates, pm/.pending and the contract pm/contracts/interface*.json; use the pm command")
    # 2
    if st.get("guard") == "off":
        return None, None
    # 3
    if name in WRITE_TOOLS:
        if not _inside_pm(real, root):
            return _deny(root, ev, "the PM writes only under pm/; a member does the design")
        if any(isinstance(t, str) and redact.has_secret(t) for t in _texts(name, args)):
            return _deny(root, ev, "remove the secret first: a key, token or password never goes to disk")
        return None, None
    plugin, server, tool = guard.parse_tool(name)
    if plugin != guard.PLUGIN:
        return None, None
    g3 = (st.get("gates", {}).get("G3") or {}).get("state") in ("passed", "waived")
    # 7
    if server == "room":
        if tool == "wireframe_setup":
            return _deny(root, ev, "setup is the PO's")
        return None, None
    mem = members.by_server(server)
    if mem is None:
        return None, None
    if mem["status"] == "planned":
        return _deny(root, ev, "%s is planned, not available; firmware needs stay FW lines" % mem["name"])
    server = mem["id"]
    poll = members.is_poll(server, tool, args)
    dispatch = False
    if server == "wfe":
        # 4
        if members.is_read(server, tool):
            pass
        elif members.is_dispatch(server, tool):
            dispatch = not poll
        elif members.after_g3(server, tool):
            if not g3:
                return _deny(root, ev, "the plan and budget are not approved (G3); %s waits for it" % tool)
        else:
            return _deny(root, ev, NOT_THE_PM)
    else:
        # 5
        if members.is_dispatch(server, tool):
            dispatch = not poll
        elif members.after_g3(server, tool):
            if not g3:
                return _deny(root, ev, "the plan and budget are not approved (G3); %s waits for it" % tool)
        elif members.is_read(server, tool):
            pass
        elif tool in guard.WRITING_TOOLS:
            return _deny(root, ev, NOT_THE_PM)
        elif tool in ("execute", "batch", "query"):
            steps = guard.steps_of(tool, args)
            if steps is None:
                return _deny(root, ev, "the PM cannot read what this %s would run; send plain steps, never a batch path" % tool)
            for cmd, _ in steps:
                if cmd.startswith(guard.NEVER_PREFIXES):
                    return _deny(root, ev, "%s is never the PM's; %s" % (cmd[:60], NOT_THE_PM))
                if tool != "query" and policy.class_of(cmd) != "read":
                    return _deny(root, ev, "%s is not a read in WFS's table; %s" % (cmd[:60], NOT_THE_PM))
    # 6
    if dispatch:
        if not g3:
            return _deny(root, ev, "the plan and budget are not approved (G3); get the PO's words, then pm gate pass G3")
        job = _queued_job(root, server)
        if job is None:
            return _deny(root, ev, "create the job first: pm job new --member %s --wp WP-.. --goal ..." % server)
        busy = _running_jobs(root, server)
        if len(busy) >= members.jobs_at_once(server):
            return _deny(root, ev, "%s already runs job %s (%s); one job at a time per member; if that job is dead: pm job update %s --state failed"
                         % (server, busy[0]["job_key"], busy[0]["wp"], busy[0]["job_key"]))
        used = store.budget_used(root)
        over = store.over_cap(st["budget"]["caps"], used)
        if over:
            u, v, cap = over[0]
            return _deny(root, ev, "%s cap reached: %s/%s; ask the PO" % (u, v, cap))
        why = _passes_cap(job, st["budget"]["caps"], used)
        if why:
            return _deny(root, ev, why)
    return None, None
