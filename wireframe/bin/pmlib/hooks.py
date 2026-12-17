"""The hooks of a project folder (one with pm/state.json): the ledger is written here, never by the model."""
import hashlib
import os
import re
import time

from roomlib import guard, ledger as rl

from . import digest, jobs, pguard, redact, store, usage

SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
DISPATCH_WFE = ("ask_penalty", "run_command")
CLAIM_MAX = 4000


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason[:600]}}


MARK_MAX_AGE = 86400.0


def _mark(root, tool_use_id):
    if isinstance(tool_use_id, str) and SAFE_ID.match(tool_use_id):
        return os.path.join(store.pm_dir(root), ".pending", tool_use_id)
    return None


def _member_tool(name):
    """True for a WireFrameEDA or WireFrameShape tool: the only calls whose PostToolUse (hooks.json's matcher) takes the mark back."""
    plugin, server, _ = guard.parse_tool(name if isinstance(name, str) else "")
    return plugin == guard.PLUGIN and server in ("wfe", "wfs")


def _sweep_marks(root, now):
    """Remove marks older than a day: a call the person declined never reaches PostToolUse."""
    d = os.path.join(store.pm_dir(root), ".pending")
    try:
        names = os.listdir(d)
    except OSError:
        return
    for n in names:
        p = os.path.join(d, n)
        try:
            if now - os.path.getmtime(p) > MARK_MAX_AGE:
                os.unlink(p)
        except OSError:
            pass


def pre_tool_use(ev, root):
    st = store.load_state(root)
    mark = _mark(root, ev.get("tool_use_id")) if _member_tool(ev.get("tool_name")) else None
    if mark:
        now = time.time()
        _sweep_marks(root, now)
        store.atomic_write(mark, "%.3f\n" % now)
    decision, reason = pguard.decide(ev, root, st)
    if decision is None:
        return None
    if mark and os.path.exists(mark):
        os.unlink(mark)
    return _deny(reason)


def _take_mark(root, tool_use_id):
    """Seconds since the PreToolUse mark (and the mark is removed); None when there is none."""
    mark = _mark(root, tool_use_id)
    if not mark or not os.path.isfile(mark):
        return None
    try:
        with open(mark) as f:
            t0 = float(f.read().strip())
        return round(max(0.0, time.time() - t0), 3)
    except (OSError, ValueError):
        return None
    finally:
        try:
            os.unlink(mark)
        except OSError:
            pass


def _find_job(root, server, dispatch, poll, args, u):
    mine = [j for j in store.list_jobs(root) if j.get("member") == server]
    if dispatch:
        queued = [j for j in mine if j.get("state") == "queued"]
        return queued[0] if queued else None
    if poll:
        want = args.get("job") if args.get("job") is not None else u["app_job"]
        if want is not None:
            for j in mine:
                if j.get("app_job") is not None and str(j["app_job"]) == str(want) and j["state"] not in jobs.TERMINAL:
                    return j
            return None
        working = [j for j in mine if j.get("state") == "working"]
        return working[0] if len(working) == 1 else None
    return None


def _apply(job, u, seconds):
    """Move `job` by what the app's reply says, add its usage; True when the job changed."""
    now = store.now_iso()
    if job.get("app_job") is None and u["app_job"] is not None:
        job["app_job"] = u["app_job"]
    new = None
    if u["final"]:
        new = "failed" if usage.failed(u["status"]) else "completed"
    elif (u["status"] or "").lower() == "input_required":
        new = "input_required"
    elif job["state"] == "queued":
        new = "working"
    if new and jobs.can_move(job["state"], new):
        if job["times"]["started"] is None:
            job["times"]["started"] = now
        job["state"] = new
        if new in ("completed", "failed"):
            job["times"]["ended"] = now
            if u["text"]:
                job["claim"] = redact.redact(u["text"])[0][:CLAIM_MAX]
    jobs.add_usage(job, u["tokens_in"], u["tokens_out"], u["cache_read"], u["member_calls"], seconds)
    return True


def post_tool_use(ev, root):
    plugin, server, tool = guard.parse_tool(ev.get("tool_name") if isinstance(ev.get("tool_name"), str) else "")
    if plugin != guard.PLUGIN or server not in ("wfe", "wfs"):
        return None
    args = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else {}
    u = usage.extract(ev.get("tool_response"))
    seconds = _take_mark(root, ev.get("tool_use_id"))
    if seconds is None:
        seconds = u["app_seconds"]
    has_job = args.get("job") is not None
    dispatch = (tool in DISPATCH_WFE if server == "wfe" else tool == "ask_penalty") and not has_job
    poll = tool in pguard.POLLS or (tool == "ask_penalty" and has_job)
    with store.lock(root):
        job_key = None
        try:
            job = _find_job(root, server, dispatch, poll, args, u)
            if job:
                _apply(job, u, seconds)
                store.write_job(root, job)
                job_key = job["job_key"]
        except store.StoreError:
            job_key = None
        store.append_ledger(
            root, "call", ev.get("session_id"), server=server, tool=tool, member=server, args_sha256=rl.args_hash(args),
            tool_use_id=ev.get("tool_use_id") if isinstance(ev.get("tool_use_id"), str) else None, seconds=seconds,
            usage={k: u[k] for k in ("tokens_in", "tokens_out", "cache_read", "member_calls", "app_seconds")},
            app_job=u["app_job"] if u["app_job"] is not None else (args.get("job") if has_job else None), status=u["status"], job_key=job_key)
    return None


def user_prompt_submit(ev, root):
    text = ev.get("prompt")
    kept, removed = rl.person_text(text)
    if kept is None:
        return None
    extra = {"blocks_removed": removed} if removed else {}
    with store.lock(root):
        store.append_ledger(root, "po", ev.get("session_id"), text=kept, sha256=hashlib.sha256(kept.encode("utf-8")).hexdigest(),
                            chars=len(kept), **extra)
    return None


def context(ev, root, name):
    lines = ["PM project (%s)." % name] + digest.lines(root)[:9]
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": "\n".join(lines)[:3000]}}


HANDLERS = {"PreToolUse": pre_tool_use, "PostToolUse": post_tool_use, "UserPromptSubmit": user_prompt_submit,
            "SessionStart": lambda ev, root: context(ev, root, "SessionStart"), "PreCompact": lambda ev, root: context(ev, root, "PreCompact")}


def run(event, ev, root):
    """The hook's output object (or None) for a project folder. Raises on failure: the caller denies a PreToolUse."""
    handler = HANDLERS.get(event)
    return handler(ev, root) if handler else None
