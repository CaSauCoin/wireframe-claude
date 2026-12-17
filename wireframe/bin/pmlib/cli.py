"""pm: the project PM's own tool. The only writer of pm/state.json and pm/jobs/*.json (with the hooks for a job's usage).
Exit codes: 0 ok, 2 bad usage, 3 refused by a rule, 4 a secret, 5 not a project."""
import argparse
import hashlib
import json
import os
import re
import sys
import uuid

from roomlib import jsonio, ledger as rl

from . import GATES, MEMBERS, STATE_SCHEMA, digest, jobs, paths, redact, schema, store

TREE = ("hlr", "research", "concept", "spec", "contracts", "plan", "jobs", "gates", "reports", "retro")
SETTABLE = ("phase", "lane", "product", "po_language", "reqs", "wps", "open_questions")
JOB_BUDGET = ("jobs", "tokens", "member_calls", "minutes")
SHA = re.compile(r"^[0-9a-f]{64}$")


class Exit(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def refused(msg):
    return Exit(3, msg)


def usage_error(msg):
    return Exit(2, msg)


def root_of():
    r = paths.find_project(os.getcwd())
    if r is None:
        raise Exit(5, "not a PM project: no pm/state.json here or above (run pm init)")
    return r


def plugin_version():
    try:
        with open(os.path.join(store.PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return str(json.load(f).get("version"))
    except (OSError, ValueError):
        return "unknown"


def clean(value, label):
    """`value` as given by the person or the model; a secret in it is refused (exit 4), never stored."""
    v, kinds = redact.redact_value(value)
    if kinds:
        raise Exit(4, "%s holds a secret (%s): not stored; remove it" % (label, ", ".join(sorted(set(kinds)))))
    return value


def out(args, text, data=None):
    if getattr(args, "json", False):
        print(json.dumps(data if data is not None else {"text": text}, ensure_ascii=False, indent=2))
    else:
        print(text)


def pm_entry(root, action, reason=None, **detail):
    return store.append_ledger(root, "pm", None, action=action, detail=detail, reason=reason)


def history_path():
    return os.path.join(paths.user_data_dir(), "history.jsonl")


# --- init
def cmd_init(a):
    cwd = os.getcwd()
    if os.path.isfile(os.path.join(cwd, "room.json")):
        raise refused("this folder is a meeting room (room.json): a room is never a project")
    if os.path.exists(store.state_path(cwd)):
        raise refused("pm/state.json already exists: this folder is a project")
    for d in TREE:
        os.makedirs(os.path.join(store.pm_dir(cwd), d), exist_ok=True)
    open(store.ledger_path(cwd), "a").close()
    tpl = os.path.join(store.PLUGIN, "skills", "project-pm", "templates", "constitution.md")
    dest = os.path.join(store.pm_dir(cwd), "constitution.md")
    if not os.path.exists(dest):
        with open(tpl, encoding="utf-8") as f:
            store.atomic_write(dest, f.read())
    now = store.now_iso()
    st = {"schema": STATE_SCHEMA, "project_id": uuid.uuid4().hex, "product": clean(a.product, "--product"), "lane": a.lane,
          "po_language": a.po_language, "phase": "P0", "guard": "on",
          "gates": {g: {"state": "pending", "at": None, "ledger_ref": None, "reason": None} for g in GATES},
          "reqs": [], "wps": [], "jobs": [],
          "budget": {"caps": {u: None for u in store.UNITS}, "used": {u: 0 for u in store.UNITS}, "warn_at": 0.8},
          "open_questions": 0, "created": now, "updated": now}
    with store.lock(cwd):
        try:
            store.save_state(cwd, st)
        except store.StoreError as e:
            raise refused(str(e))
    out(a, "project ready: %s" % os.path.join(cwd, "pm"), {"root": cwd, "project_id": st["project_id"]})


# --- status
def cmd_status(a):
    root = root_of()
    st = store.load_state(root)
    lines = digest.lines(root, st)
    if a.json:
        st["budget"]["used"] = store.budget_used(root)
        out(a, "", {"lines": lines, "state": st, "jobs_open": [j for j in store.list_jobs(root) if not digest.is_closed(j)]})
    else:
        print("\n".join(lines))


# --- state
def _walk(st, parts):
    cur = st
    for p in parts:
        if isinstance(cur, list):
            try:
                cur = cur[int(p)]
            except (ValueError, IndexError):
                raise usage_error("no item %s" % p)
        elif isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            raise usage_error("no such path: %s" % ".".join(parts))
    return cur


def cmd_state_get(a):
    root = root_of()
    st = store.load_state(root)
    st["budget"]["used"] = store.budget_used(root)
    v = _walk(st, a.path.split(".")) if a.path else st
    print(json.dumps(v, ensure_ascii=False, indent=2))


def cmd_state_set(a):
    root = root_of()
    parts = a.path.split(".")
    if not (parts[0] in SETTABLE or parts[:2] == ["budget", "caps"]):
        raise refused("%s is not settable: gates go through pm gate, guard through pm guard, jobs through pm job, budget.used is computed" % a.path)
    try:
        value = jsonio.loads(a.value)
    except jsonio.Hostile as e:
        raise usage_error("the value is not JSON: %s" % e)
    clean(value, "the value")
    clean(a.reason, "--reason")
    with store.lock(root):
        st = store.load_state(root)
        parent = _walk(st, parts[:-1])
        last = parts[-1]
        if isinstance(parent, list):
            try:
                parent[int(last)] = value
            except (ValueError, IndexError):
                raise usage_error("no item %s" % last)
        elif isinstance(parent, dict):
            parent[last] = value
        else:
            raise usage_error("no such path: %s" % a.path)
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "state.set", a.reason, path=a.path)
    out(a, "%s set" % a.path, {"path": a.path})


# --- gates and guard
def _po_ref_after(root, ref, gate=None):
    """True when `ref` is a po entry of the ledger, and (with `gate`) written after that gate was opened."""
    led = store.read_ledger(root)
    ids = [e.get("id") for e in led]
    if ref not in ids:
        return False
    i = ids.index(ref)
    if led[i].get("kind") != "po":
        return False
    if gate is None:
        return True
    opened = [k for k, e in enumerate(led) if e.get("kind") == "pm" and e.get("action") == "gate.open" and (e.get("detail") or {}).get("gate") == gate]
    return bool(opened) and i > opened[-1]


NEEDS_WORDS = "the PO's own words must be in the ledger: pass --ledger-ref <id of a po entry written after the gate was opened> (pm ledger tail)"


def cmd_gate(a):
    root = root_of()
    g = a.gate
    clean(a.reason, "--reason")
    with store.lock(root):
        st = store.load_state(root)
        gate = st["gates"][g]
        if a.action == "open":
            gate.update(state="open", at=store.now_iso(), ledger_ref=None, reason=None)
            pm_entry(root, "gate.open", a.reason, gate=g)
        elif a.action == "fail":
            gate.update(state="failed", at=store.now_iso(), reason=a.reason)
            pm_entry(root, "gate.fail", a.reason, gate=g)
        else:
            if a.action == "waive" and not a.reason:
                raise refused("a waiver needs --reason")
            if gate["state"] != "open":
                raise refused("%s is %s: open it first (pm gate open %s)" % (g, gate["state"], g))
            if not a.ledger_ref or not _po_ref_after(root, a.ledger_ref, gate=g):
                raise refused(NEEDS_WORDS)
            gate.update(state="passed" if a.action == "pass" else "waived", at=store.now_iso(), ledger_ref=a.ledger_ref, reason=a.reason)
            pm_entry(root, "gate." + a.action, a.reason, gate=g, ledger_ref=a.ledger_ref)
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
    out(a, "%s %s" % (g, gate["state"]), {"gate": g, "state": gate["state"]})


def cmd_guard(a):
    root = root_of()
    with store.lock(root):
        st = store.load_state(root)
        if a.mode == "off" and (not a.ledger_ref or not _po_ref_after(root, a.ledger_ref)):
            raise refused("the PO's own words must be in the ledger: pass --ledger-ref <id of a po entry> (pm ledger tail)")
        st["guard"] = a.mode
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "guard." + a.mode, None, ledger_ref=a.ledger_ref)
    out(a, "guard %s" % a.mode, {"guard": a.mode})


# --- jobs
def job_base(project_id, wp, goal, inputs):
    refs = sorted([i["ref"], i["sha256"] or ""] for i in inputs)
    blob = jsonio.dumps([project_id, wp, goal, refs])
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _inputs(items):
    out_ = []
    for it in items or []:
        ref, sha = it, None
        if "=" in it and SHA.match(it.rsplit("=", 1)[1]):
            ref, sha = it.rsplit("=", 1)
        out_.append({"ref": clean(ref, "an input ref"), "sha256": sha})
    return out_


def _known_checks(root):
    try:
        with open(os.path.join(store.pm_dir(root), "spec", "checks.json"), "rb") as f:
            data = jsonio.loads(f.read())
    except (OSError, jsonio.Hostile):
        return None
    errs = schema.validate(data, store.schema_of("checks"))
    if errs:
        raise refused("spec/checks.json is invalid: " + "; ".join(errs[:3]))
    return {c["id"]: c for c in data}


def cmd_job_new(a):
    root = root_of()
    goal = clean(a.goal, "--goal")
    if len(goal) > 2000:
        raise usage_error("the goal is longer than 2000 characters")
    inputs = _inputs(a.input)
    checks = list(dict.fromkeys(a.check or []))
    for c in checks:
        if not re.match(r"^C-[0-9]+$", c):
            raise usage_error("bad check id %s" % c)
    wbudget = {k: None for k in JOB_BUDGET}
    if a.budget:
        try:
            b = jsonio.loads(a.budget)
        except jsonio.Hostile as e:
            raise usage_error("--budget is not JSON: %s" % e)
        if not isinstance(b, dict) or set(b) - set(JOB_BUDGET):
            raise usage_error("--budget takes an object with %s" % ", ".join(JOB_BUDGET))
        wbudget.update(b)
    with store.lock(root):
        st = store.load_state(root)
        if st["gates"]["G3"]["state"] not in ("passed", "waived"):
            raise refused("G3 (plan and budget) is %s: the PO must approve it before any job" % st["gates"]["G3"]["state"])
        wp = next((w for w in st["wps"] if w["id"] == a.wp), None)
        if wp is None:
            raise refused("%s is not in state.wps (pm state set wps ...)" % a.wp)
        if wp["member"] != a.member:
            raise refused("%s belongs to %s, not %s: send it to its own member or change the plan" % (wp["id"], wp["member"], a.member))
        known = _known_checks(root)
        if known is not None and any(c not in known for c in checks):
            raise refused("a check is not in spec/checks.json: %s" % ", ".join(c for c in checks if c not in known))
        base = job_base(st["project_id"], a.wp, goal, inputs)
        chain = [j for j in store.list_jobs(root) if j["job_key"] == base or j["job_key"].startswith(base + "-a")]
        latest = max(chain, key=lambda j: j["attempt"]) if chain else None
        if latest and latest["state"] in jobs.LIVE:
            out(a, "job %s %s (existing)" % (latest["job_key"], latest["state"]), dict(latest, existing=True))
            return
        attempt = latest["attempt"] + 1 if latest else 1
        used = store.budget_used(root)
        caps = st["budget"]["caps"]
        for unit in (("jobs",) if attempt == 1 else ("reworks",)) + ("tokens", "member_calls", "minutes"):
            if caps.get(unit) is not None and used[unit] >= caps[unit]:
                raise refused("%s cap reached: %s/%s; ask the PO" % (unit, used[unit], caps[unit]))
        if wp["attempts"] + 1 > wp["cap"]["jobs"] + wp["cap"]["reworks"]:
            raise refused("%s has used its %d jobs and %d reworks; ask the PO" % (wp["id"], wp["cap"]["jobs"], wp["cap"]["reworks"]))
        key = base if attempt == 1 else "%s-a%d" % (base, attempt)
        job = {"job_key": key, "member": a.member, "wp": a.wp, "attempt": attempt, "supersedes": latest["job_key"] if latest else None,
               "goal": goal, "inputs": inputs, "checks": checks, "budget": wbudget, "state": "queued", "app_job": None,
               "usage": {k: 0 for k in ("tokens_in", "tokens_out", "cache_read", "member_calls", "seconds")}, "verdicts": [],
               "claim": None, "times": {"created": store.now_iso(), "started": None, "ended": None}}
        try:
            store.write_job(root, job)
            wp["attempts"] += 1
            wp["state"] = "sent"
            st["jobs"].append(key)
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "job.new", None, job_key=key, wp=a.wp, member=a.member, attempt=attempt)
    out(a, "job %s queued (attempt %d)" % (key, attempt), dict(job, existing=False))


def _close(root, st, job, new, a=None):
    """Close `job` (state `new`): the verified rule, the metrics line, the ledger. Under the lock."""
    if job["state"] in jobs.TERMINAL or (job["times"].get("closed")):
        raise refused("job %s is already closed (%s)" % (job["job_key"], job["state"]))
    if new == "verified":
        last = {v["check"]: v["verdict"] for v in job["verdicts"]}
        bad = [c for c in job["checks"] if last.get(c) != "confirmed"]
        if bad:
            raise refused("not verified: %s not confirmed by a measurement (pm job verdict)" % ", ".join(bad))
    job["state"] = new
    now = store.now_iso()
    job["times"]["closed"] = now
    job["times"]["ended"] = job["times"]["ended"] or now
    store.write_job(root, job)
    line = {"member": job["member"], "kind": job["wp"][3:4], "attempt": job["attempt"], "usage": job["usage"],
            "seconds": job["usage"]["seconds"], "outcome": new, "plugin_version": plugin_version()}
    paths.ensure_user_data_dir()
    rl.append(history_path(), line)
    pm_entry(root, "job.close", None, job_key=job["job_key"], state=new)


def cmd_job_update(a):
    root = root_of()
    claim = redact.redact(a.claim)[0][:4000] if a.claim is not None else None
    with store.lock(root):
        st = store.load_state(root)
        try:
            job = store.read_job(root, a.key)
        except store.StoreError as e:
            raise refused(str(e))
        if a.state in ("verified", "rejected", "cancelled"):
            _close(root, st, job, a.state)
        elif a.state and a.state != job["state"]:
            if not jobs.can_move(job["state"], a.state):
                raise refused("job %s is %s: %s is not a step forward" % (a.key, job["state"], a.state))
            job["state"] = a.state
        if a.app_job is not None and job["state"] not in jobs.TERMINAL:
            job["app_job"] = int(a.app_job) if a.app_job.isdigit() else clean(a.app_job, "--app-job")
        if claim is not None and job["state"] not in jobs.TERMINAL:
            job["claim"] = claim
        try:
            store.write_job(root, job)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "job.update", None, job_key=a.key, state=job["state"])
    out(a, "job %s %s" % (a.key, job["state"]), job)


def _meets(cmp_, value, m):
    if cmp_ == "<=":
        return m <= value
    if cmp_ == "<":
        return m < value
    if cmp_ == ">=":
        return m >= value
    if cmp_ == ">":
        return m > value
    if cmp_ == "==":
        return abs(m - value) <= 1e-9
    lo, hi = value
    return lo <= m <= hi


def _miss(cmp_, value, m):
    """How far `m` is on the wrong side of the check (0 when it is on the right side or on the line)."""
    if cmp_ in ("<=", "<"):
        return max(0.0, m - value)
    if cmp_ in (">=", ">"):
        return max(0.0, value - m)
    if cmp_ == "==":
        return abs(m - value)
    lo, hi = value
    return max(0.0, lo - m, m - hi)


def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def judge(check, claimed, measured):
    """confirmed | overstated | contradicted | unmeasurable, for a check from spec/checks.json."""
    if not _isnum(measured):
        return "unmeasurable"
    cmp_, value, tol = check["comparator"], check["value"], check.get("tolerance", 0)
    if _meets(cmp_, value, measured):
        return "confirmed"
    miss = _miss(cmp_, value, measured) or 1e-12      # on the line of a strict comparator is still a miss
    if _isnum(claimed) and _meets(cmp_, value, claimed) and miss <= tol:
        return "overstated"
    return "contradicted"


def cmd_job_verdict(a):
    root = root_of()
    try:
        claimed, measured = jsonio.loads(a.claimed), jsonio.loads(a.measured)
    except jsonio.Hostile as e:
        raise usage_error("--claimed and --measured take JSON: %s" % e)
    clean([claimed, measured, a.tool], "a verdict field")
    with store.lock(root):
        try:
            job = store.read_job(root, a.key)
        except store.StoreError as e:
            raise refused(str(e))
        known = _known_checks(root)
        if known is None or a.check not in known:
            raise refused("%s is not in spec/checks.json" % a.check)
        if a.check not in job["checks"]:
            raise refused("job %s does not carry %s" % (a.key, a.check))
        v = judge(known[a.check], claimed, measured)
        job["verdicts"] = [x for x in job["verdicts"] if x["check"] != a.check] + [
            {"check": a.check, "claimed": claimed, "measured": measured, "tool": a.tool, "verdict": v, "at": store.now_iso()}]
        try:
            store.write_job(root, job)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "job.verdict", None, job_key=a.key, check=a.check, verdict=v)
    out(a, "%s %s: %s" % (a.key, a.check, v), {"job_key": a.key, "check": a.check, "verdict": v})


def cmd_job_close(a):
    root = root_of()
    with store.lock(root):
        st = store.load_state(root)
        try:
            job = store.read_job(root, a.key)
            _close(root, st, job, a.state)
        except store.StoreError as e:
            raise refused(str(e))
    out(a, "job %s %s" % (a.key, a.state), {"job_key": a.key, "state": a.state})


# --- ledger, doctor, redact
def cmd_ledger_tail(a):
    root = root_of()
    rows = store.read_ledger(root)[-max(1, a.n):]
    shown = []
    for e in rows:
        e = dict(e)
        if not a.text:
            e.pop("text", None)
        shown.append(e)
    if a.json:
        out(a, "", shown)
    else:
        for e in shown:
            print("%s %s %s" % (e.get("id"), e.get("kind"), e.get("t")) + (("  " + e["text"]) if a.text and "text" in e else ""))


def cmd_doctor(a):
    root = paths.find_project(os.getcwd())
    servers = []
    try:
        with open(os.path.join(store.PLUGIN, ".mcp.json"), encoding="utf-8") as f:
            for n, s in (json.load(f).get("mcpServers") or {}).items():
                servers.append({"name": n, "command": s.get("command"), "args": s.get("args", [])})
    except (OSError, ValueError):
        pass
    guard_state = None
    if root:
        try:
            guard_state = store.load_state(root)["guard"]
        except store.StoreError:
            guard_state = "unreadable"
    info = {"plugin_version": plugin_version(), "python": sys.version.split()[0], "project_root": root, "guard": guard_state,
            "user_data_dir": paths.user_data_dir(), "mcp_servers": servers}
    text = ["plugin %s, python %s" % (info["plugin_version"], info["python"]), "project: %s" % (root or "none (not a PM project)"),
            "guard: %s" % (guard_state or "-"), "user data: %s" % info["user_data_dir"]]
    text += ["mcp %s: %s %s" % (s["name"], s["command"], " ".join(s["args"])) for s in servers]
    out(a, "\n".join(text), info)


def cmd_redact(a):
    clean_text, kinds = redact.redact(sys.stdin.read())
    sys.stdout.write(clean_text)
    if kinds:
        sys.stderr.write("redacted: %s\n" % ", ".join(kinds))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        raise Exit(2, "%s: %s" % (self.prog, message))


def build():
    ap = Parser(prog="pm")
    j = argparse.ArgumentParser(add_help=False)
    j.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    p = sub.add_parser("init", parents=[j])
    p.add_argument("--product", default="")
    p.add_argument("--lane", choices=("full", "fast"), default="full")
    p.add_argument("--po-language", default="vi")
    p.set_defaults(fn=cmd_init)
    sub.add_parser("status", parents=[j]).set_defaults(fn=cmd_status)
    st = sub.add_parser("state").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = st.add_parser("get", parents=[j])
    p.add_argument("path", nargs="?")
    p.set_defaults(fn=cmd_state_get)
    p = st.add_parser("set", parents=[j])
    p.add_argument("path")
    p.add_argument("value")
    p.add_argument("--reason", required=True)
    p.set_defaults(fn=cmd_state_set)
    p = sub.add_parser("gate", parents=[j])
    p.add_argument("action", choices=("open", "pass", "waive", "fail"))
    p.add_argument("gate", choices=GATES)
    p.add_argument("--ledger-ref")
    p.add_argument("--reason")
    p.set_defaults(fn=cmd_gate)
    p = sub.add_parser("guard", parents=[j])
    p.add_argument("mode", choices=("on", "off"))
    p.add_argument("--ledger-ref")
    p.set_defaults(fn=cmd_guard)
    jb = sub.add_parser("job").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = jb.add_parser("new", parents=[j])
    p.add_argument("--member", required=True, choices=MEMBERS)
    p.add_argument("--wp", required=True)
    p.add_argument("--goal", required=True)
    p.add_argument("--input", action="append")
    p.add_argument("--check", action="append")
    p.add_argument("--budget")
    p.set_defaults(fn=cmd_job_new)
    p = jb.add_parser("update", parents=[j])
    p.add_argument("key")
    p.add_argument("--state", choices=tuple(jobs.RANK))
    p.add_argument("--app-job")
    p.add_argument("--claim")
    p.set_defaults(fn=cmd_job_update)
    p = jb.add_parser("verdict", parents=[j])
    p.add_argument("key")
    p.add_argument("--check", required=True)
    p.add_argument("--claimed", required=True)
    p.add_argument("--measured", required=True)
    p.add_argument("--tool", required=True)
    p.set_defaults(fn=cmd_job_verdict)
    p = jb.add_parser("close", parents=[j])
    p.add_argument("key")
    p.add_argument("--state", required=True, choices=("verified", "rejected", "failed", "cancelled"))
    p.set_defaults(fn=cmd_job_close)
    lg = sub.add_parser("ledger").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = lg.add_parser("tail", parents=[j])
    p.add_argument("-n", type=int, default=10)
    p.add_argument("--text", action="store_true")
    p.set_defaults(fn=cmd_ledger_tail)
    sub.add_parser("doctor", parents=[j]).set_defaults(fn=cmd_doctor)
    sub.add_parser("redact").set_defaults(fn=cmd_redact)
    return ap


def main(argv):
    try:
        a = build().parse_args(argv[1:])
        a.fn(a)
        return 0
    except Exit as e:
        if e.code == 2 and not str(e):
            return 2
        sys.stderr.write("pm: %s\n" % e)
        return e.code
    except store.StoreError as e:
        sys.stderr.write("pm: %s\n" % e)
        return 3
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
