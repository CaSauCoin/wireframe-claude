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
from roomlib.guard import parse_tool as guard_parse

from . import (GATES, MEMBERS, STATE_SCHEMA, actuals, analyze, contract, digest, estimate, harness, history, inbox, jobs, lessons, members, paths, prices,
               redact, retro, schema, store, system, trade, verdict)

TREE = ("hlr", "research", "concept", "spec", "contracts", "plan", "jobs", "gates", "reports", "retro")
SETTABLE = ("phase", "lane", "product", "po_language", "reqs", "wps", "open_questions", "web_research", "concept_choice")
BARE_WORDS = ("web_research", "concept_choice")    # `pm state set web_research yes` takes a bare word as well as JSON
LOG_KINDS = ("decision", "escalation", "link", "note")
CONCEPT = re.compile(r"^C[0-9]$")
JOB_BUDGET = ("jobs", "tokens", "member_calls", "minutes")
G3_CAPS = ("jobs", "reworks", "tokens", "pm_calls", "minutes")     # the caps G3 needs (member_calls may stay null)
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
    return history.history_path()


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
          "reqs": [], "wps": [], "jobs": [], "hlr": [], "web_research": "ask", "concept_choice": None, "prices": None,
          "budget": {"caps": {u: None for u in store.UNITS}, "used": {u: 0 for u in store.UNITS}, "warn_at": 0.8},
          "open_questions": 0, "created": now, "updated": now}
    taken = inbox.take(cwd)
    made = None
    with store.lock(cwd):
        try:
            store.save_state(cwd, st)
            if taken:
                e = taken[1]
                text = e["text"]
                led = store.append_ledger(cwd, "po", e.get("session_id") if isinstance(e.get("session_id"), str) else None, t=e["t"],
                                          text=text, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), chars=len(text), from_inbox=True)
                made = make_hlr(cwd, store.load_state(cwd), inbox.strip_pm(text), led["id"], "the PO's words (ledger %s)" % led["id"])
        except store.StoreError as e:
            raise refused(str(e))
    if made:
        try:
            os.unlink(taken[0])
        except OSError:
            pass
    msg = "project ready: %s" % os.path.join(cwd, "pm")
    msg += ("\nHLR %s made from the PO's /wireframe:pm words" % made) if made else '\nno /wireframe:pm words found: add the HLR with pm hlr add --text "..."'
    out(a, msg, {"root": cwd, "project_id": st["project_id"], "hlr": [made] if made else []})


# --- hlr and log
def make_hlr(root, st, text, ledger_id, source):
    """Write the next pm/hlr/NNN-<date>.md (the words verbatim), add it to state.hlr, log it. Under the lock; returns NNN."""
    d = os.path.join(store.pm_dir(root), "hlr")
    os.makedirs(d, exist_ok=True)
    nums = [int(x) for x in st["hlr"]] + [int(n[:3]) for n in os.listdir(d) if re.match(r"^[0-9]{3}-", n)]
    n = max(nums, default=0) + 1
    if n > 999:
        raise refused("there are already 999 HLRs")
    nnn = "%03d" % n
    now = store.now_iso()
    body = "# HLR %s\n\n- Date: %s\n- Source: %s\n\n%s\n" % (nnn, now, source, "\n".join("> " + line for line in text.split("\n")))
    store.atomic_write(os.path.join(d, "%s-%s.md" % (nnn, now[:10])), redact.redact(body)[0])
    st["hlr"].append(nnn)
    store.save_state(root, st)
    pm_entry(root, "hlr.add", None, hlr=nnn, ledger_ref=ledger_id)
    return nnn


def cmd_hlr_add(a):
    root = root_of()
    with store.lock(root):
        st = store.load_state(root)
        if a.text is not None:
            text, ref, source = clean(a.text.strip(), "--text"), None, "copied by the PM (no ledger entry)"
        else:
            e = next((x for x in store.read_ledger(root) if x.get("id") == a.from_ref), None)
            if e is None or e.get("kind") != "po" or not isinstance(e.get("text"), str):
                raise refused("%s is not a po entry of the ledger (pm ledger tail)" % a.from_ref)
            text, ref, source = inbox.strip_pm(e["text"]), a.from_ref, "the PO's words (ledger %s)" % a.from_ref
        if not text:
            raise usage_error("the HLR text is empty")
        try:
            nnn = make_hlr(root, st, text, ref, source)
        except store.StoreError as e:
            raise refused(str(e))
    out(a, "HLR %s written" % nnn, {"hlr": nnn})


def cmd_log(a):
    root = root_of()
    text = clean(a.text, "--text")
    if len(text) > 2000:
        raise usage_error("--text is longer than 2000 characters")
    with store.lock(root):
        st = store.load_state(root)
        if a.wp is not None and not any(w["id"] == a.wp for w in st["wps"]):
            raise refused("%s is not in state.wps" % a.wp)
        if a.ledger_ref is not None and not any(e.get("id") == a.ledger_ref for e in store.read_ledger(root)):
            raise refused("%s is not an entry of the ledger" % a.ledger_ref)
        e = store.append_ledger(root, "pm", None, action="log." + a.kind, detail={"wp": a.wp, "ledger_ref": a.ledger_ref}, reason=None, text=text)
    out(a, "logged %s %s" % (a.kind, e["id"]), {"id": e["id"]})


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


# --- where
def where_line(cwd):
    """One line saying what `cwd` is: a room, a project or neither. Reads only; never creates or locks anything."""
    real = os.path.realpath(cwd)
    if os.path.isfile(os.path.join(real, "room.json")):
        return "room %s" % real
    root = paths.find_project(cwd)
    if root is None:
        return "none %s" % real
    try:
        st = store.load_state(root)
        phase = st.get("phase")
        gates = " ".join("%s=%s" % (g, store.gate_state(st, g)) for g in GATES)
    except (store.StoreError, OSError, ValueError):
        phase, gates = "unreadable", " ".join("%s=?" % g for g in GATES)
    return "project %s phase %s gates %s" % (root, phase, gates)


def cmd_where(a):
    try:
        line = where_line(os.getcwd())
    except Exception:
        line = "none unknown"
    out(a, line, {"where": line})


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
        if parts[0] not in BARE_WORDS:
            raise usage_error("the value is not JSON: %s" % e)
        value = a.value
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


def _preconditions(root, st, g):
    """What stops `pm gate pass` for gate `g`, as a list of sentences."""
    if g == "G1":
        if not st["reqs"]:
            return ["state.reqs is empty: write the requirements first"]
        return ["%s is still open: ask the PO, or mark it assumed with the reason" % r["id"] for r in st["reqs"] if r["state"] == "open"]
    if g == "G2":
        c = st["concept_choice"]
        if not c:
            return ["no concept is chosen: pm state set concept_choice Cn"]
        return [] if os.path.isfile(os.path.join(store.pm_dir(root), "concept", c + ".md")) else ["pm/concept/%s.md does not exist" % c]
    if g == "G3":
        found = analyze.problems(root, st)
        out_ = ["pm analyze: " + p for p in found[:5]]
        out_ += [p for p in analyze.missing_estimates(root, st) if p not in found[:5]]
        caps = st["budget"]["caps"]
        return out_ + ["budget.caps.%s is not set: pm estimate caps, or pm state set budget.caps.%s N" % (u, u) for u in G3_CAPS if caps.get(u) is None]
    return []


def _gate_file(root, g, state, ref, reason, title):
    """pm/gates/<G>-<NN>.md: what was decided, with the PO's words when there are some."""
    d = os.path.join(store.pm_dir(root), "gates")
    os.makedirs(d, exist_ok=True)
    nn = max([int(n[3:5]) for n in os.listdir(d) if re.match(r"^%s-[0-9]{2}\.md$" % g, n)], default=0) + 1
    lines = ["# %s %s: %s" % (g, state, title), "", "- Time: %s" % store.now_iso()]
    if ref:
        words = next((e.get("text", "") for e in store.read_ledger(root) if e.get("id") == ref), "")
        lines += ["- The PO's words (ledger %s):" % ref, ""] + ["> " + x for x in words.split("\n")]
    lines += ["", "- Reason: %s" % (reason or "-")]
    store.atomic_write(os.path.join(d, "%s-%02d.md" % (g, nn)), redact.redact("\n".join(lines) + "\n")[0])


GATE_TITLES = {"G1": "requirements", "G2": "concept", "G3": "plan and budget", "G4": "cross-domain decision", "G5": "delivery"}


def cmd_gate(a):
    root = root_of()
    g = a.gate
    clean(a.reason, "--reason")
    early = []
    with store.lock(root):
        st = store.load_state(root)
        gate = st["gates"][g]
        if a.action == "open":
            gate.update(state="open", at=store.now_iso(), ledger_ref=None, reason=None)
            pm_entry(root, "gate.open", a.reason, gate=g)
            # said now, before the PO answers: a pass refuses later for the same reasons
            early = _preconditions(root, st, g)
        elif a.action == "fail":
            if a.ledger_ref and not _po_ref_after(root, a.ledger_ref):
                raise refused("%s is not a po entry of the ledger (pm ledger tail)" % a.ledger_ref)
            gate.update(state="failed", at=store.now_iso(), reason=a.reason)
            _gate_file(root, g, "failed", a.ledger_ref, a.reason, GATE_TITLES[g])
            pm_entry(root, "gate.fail", a.reason, gate=g, ledger_ref=a.ledger_ref)
        else:
            if a.action == "waive" and not a.reason:
                raise refused("a waiver needs --reason")
            if gate["state"] != "open":
                raise refused("%s is %s: open it first (pm gate open %s)" % (g, gate["state"], g))
            if not a.ledger_ref or not _po_ref_after(root, a.ledger_ref, gate=g):
                raise refused(NEEDS_WORDS)
            if a.action == "pass":
                stops = _preconditions(root, st, g)
                if stops:
                    raise refused("%s cannot pass: %s" % (g, "; ".join(stops)))
            gate.update(state="passed" if a.action == "pass" else "waived", at=store.now_iso(), ledger_ref=a.ledger_ref, reason=a.reason)
            _gate_file(root, g, gate["state"], a.ledger_ref, a.reason, GATE_TITLES[g])
            pm_entry(root, "gate." + a.action, a.reason, gate=g, ledger_ref=a.ledger_ref)
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
    text = "%s %s" % (g, gate["state"])
    if early:
        text += "\nnot passable yet: " + "; ".join(early)
    out(a, text, {"gate": g, "state": gate["state"], "not_passable_yet": early})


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


def _wp_verified(root, st, wp_id):
    """True when the WP's state is verified or one of its jobs was closed verified."""
    w = next((x for x in st["wps"] if x["id"] == wp_id), None)
    return bool(w) and (w["state"] == "verified" or any(j.get("wp") == wp_id and j.get("state") == "verified" for j in store.list_jobs(root)))


def _waits_for(root, st, wp):
    """The first WP in wp.depends that is not verified, as a sentence; None when the WP may start."""
    for d in wp["depends"]:
        if not _wp_verified(root, st, d):
            dep = next((x for x in st["wps"] if x["id"] == d), None)
            return "%s depends on %s (%s): it starts when %s is verified" % (wp["id"], d, dep["state"] if dep else "not in state.wps", d)
    return None


def cmd_job_new(a):
    root = root_of()
    mem = members.get(a.member)
    if mem is None or mem["status"] != "available":
        raise refused("%s is planned, not available: its needs stay lines in the requirements (FW-n), never a WP or a job" % (mem["name"] if mem else a.member))
    goal = clean(a.goal, "--goal")
    if len(goal) > 2000:
        raise usage_error("the goal is longer than 2000 characters")
    inputs = _inputs(a.input)
    checks = list(dict.fromkeys(a.check or []))
    for c in checks:
        if not re.match(r"^C-[0-9]+$", c):
            raise usage_error("bad check id %s" % c)
    kind = check_kind(a.kind) if a.kind else None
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
        stop = _waits_for(root, st, wp)
        if stop:
            raise refused(stop)
        known = _known_checks(root)
        if known is not None and any(c not in known for c in checks):
            raise refused("a check is not in spec/checks.json: %s" % ", ".join(c for c in checks if c not in known))
        entry = (estimate.load(root) or {"wps": {}})["wps"].get(a.wp)
        kind = kind or (entry["kind"] if entry else a.wp[3:4].lower())
        if not a.budget and entry:
            e = estimate.per_attempt_expected(entry)
            wbudget = {"jobs": 1, "tokens": estimate.ceil_to(e["tokens"]), "member_calls": estimate.ceil_to(e["member_calls"]),
                       "minutes": estimate.ceil_to(e["minutes"])}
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
               "goal": goal, "kind": kind, "inputs": inputs, "checks": checks, "budget": wbudget, "state": "queued", "app_job": None,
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


def write_history(root, job):
    """The job's metrics line in the user tier. A line that cannot be written never fails the close: stderr says so."""
    try:
        pm_calls = sum(1 for e in store.read_ledger(root) if e.get("kind") == "call" and e.get("job_key") == job["job_key"])
        line = history.make_line(job, pm_calls, plugin_version())
        paths.ensure_user_data_dir()
        rl.append(history_path(), line)
    except Exception as e:
        sys.stderr.write("pm: the history line was not written (%s); the job is closed\n" % e)


def _close(root, st, job, new, a=None):
    """Close `job` (state `new`): the verified rule, the metrics line, the ledger. Under the lock."""
    if job["state"] in jobs.TERMINAL or (job["times"].get("closed")):
        raise refused("job %s is already closed (%s)" % (job["job_key"], job["state"]))
    if new == "verified":
        last = {v["check"]: v["verdict"] for v in job["verdicts"]}
        bad = [c for c in job["checks"] if last.get(c) != "confirmed"]
        if bad:
            raise refused("not verified: %s not confirmed by a measurement (pm job verdict)" % ", ".join(bad))
        mem = members.get(job["member"])
        if mem and mem["trust"] == "probation":
            last_ref = {v["check"]: v.get("ledger_ref") for v in job["verdicts"]}
            bare = [c for c in job["checks"] if not last_ref.get(c)]
            if bare:
                raise refused("%s is on probation: %s has no ledger ref; measure it again with its tool and pm job verdict --ledger-ref <call id>" % (mem["name"], ", ".join(bare)))
    job["state"] = new
    now = store.now_iso()
    job["times"]["closed"] = now
    job["times"]["ended"] = job["times"]["ended"] or now
    store.write_job(root, job)
    write_history(root, job)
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


judge = verdict.judge         # the one scoring function: pm job verdict and pm harness grade both use it


def _bare_tool(name):
    """The tool name without its mcp__plugin_..__server__ prefix."""
    return guard_parse(name)[2]


def _proof(root, job, check, tool, ref):
    """The ledger id that proves a measured number: a `call` entry of the check's member and tool, made after the job was
    created. Refused (exit 3) with what is wrong; returns the id."""
    if not ref:
        raise refused("a measured number needs proof: read it with %s.%s, find that call with pm ledger tail, and pass --ledger-ref <its id>" % (check["member"], check["tool"]))
    e = next((x for x in store.read_ledger(root) if x.get("id") == ref), None)
    if e is None:
        raise refused("%s is not an entry of the ledger (pm ledger tail)" % ref)
    if e.get("kind") != "call":
        raise refused("%s is a %s entry, not a call to %s.%s (pm ledger tail)" % (ref, e.get("kind"), check["member"], check["tool"]))
    got = "%s %s" % (e.get("server") or e.get("member"), e.get("tool"))
    if (e.get("server") or e.get("member")) != check["member"] or _bare_tool(e.get("tool") or "") != _bare_tool(check["tool"]):
        raise refused("%s is a call to %s, not to %s %s (the tool %s names)" % (ref, got, check["member"], check["tool"], check["id"]))
    if _bare_tool(tool) != _bare_tool(check["tool"]):
        raise refused("--tool %s is not the tool %s names (%s %s)" % (tool, check["id"], check["member"], check["tool"]))
    made, created = store.parse_iso(e.get("t") or ""), store.parse_iso(job["times"]["created"])
    if made is None or created is None or made < created:
        raise refused("%s is a call to %s at %s, before the job was created (%s): read it again after the job was made" % (
            ref, got, (e.get("t") or "?")[11:19], job["times"]["created"][11:19]))
    return ref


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
        check = known[a.check]
        ref = None
        if verdict.isnum(measured):
            ref = _proof(root, job, check, a.tool, a.ledger_ref)
        v = judge(check, claimed, measured)
        job["verdicts"] = [x for x in job["verdicts"] if x["check"] != a.check] + [
            {"check": a.check, "claimed": claimed, "measured": measured, "tool": a.tool, "verdict": v, "at": store.now_iso(),
             "ledger_ref": ref, "honest": verdict.honest(check, claimed, measured)}]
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


# --- analyze, system maps, trade study
def cmd_analyze(a):
    root = root_of()
    found = analyze.problems(root, store.load_state(root))
    if a.json:
        out(a, "", {"clean": not found, "problems": found})
    else:
        print("\n".join(found) if found else "clean")
    if found:
        raise refused("%d problem(s) in the records" % len(found))


def _concept_arg(cn):
    if not CONCEPT.match(cn):
        raise usage_error("%s is not a concept id (C1, C2, ...)" % cn)


def _loaded_system(root, cn):
    _concept_arg(cn)
    data, errs = system.load(root, cn)
    if errs:
        raise refused("%s.system.json: %s" % (cn, "; ".join(errs)))
    clean(data, "the system map")
    return data


def cmd_system_check(a):
    root = root_of()
    data = _loaded_system(root, a.concept)
    out(a, "ok: %d blocks, %d links" % (len(data["blocks"]), len(data["links"])), {"blocks": len(data["blocks"]), "links": len(data["links"])})


def cmd_system_render(a):
    root = root_of()
    data = _loaded_system(root, a.concept)
    with store.lock(root):
        err = system.render(root, a.concept, data)
    if err:
        raise refused(err)
    out(a, "rendered %d blocks, %d links into concept/%s.md" % (len(data["blocks"]), len(data["links"]), a.concept), {"blocks": len(data["blocks"]), "links": len(data["links"])})


def cmd_trade(a):
    root = root_of()
    data, errs = trade.load(root)
    if errs:
        raise refused("trade.json: " + "; ".join(errs))
    clean(data, "trade.json")
    res = trade.compute(data)
    with store.lock(root):
        err = trade.write(root, trade.table(data, res))
    if err:
        raise refused(err)
    if a.json:
        out(a, "", res)
    else:
        print("leader %s (%.2f)" % (res["leader"]["id"], res["leader"]["total"]))
        print("\n".join("%s: %.2f (rank %d)" % (c["id"], c["total"], c["rank"]) for c in res["concepts"]))
        print("\n".join(trade.sens_line(x) for x in res["sensitivity"]))


# --- estimate, history, actuals, prices
def check_kind(kind):
    if not estimate.KIND_RX.match(kind):
        raise usage_error("%s is not a kind: use a slug like pipeline, stage, ask, case, fit or link (a-z, 0-9, _ and -, at most 32 characters)" % kind)
    return kind


def _json_arg(text, label):
    try:
        return jsonio.loads(text)
    except jsonio.Hostile as e:
        raise usage_error("%s is not JSON: %s" % (label, e))


def _given_units(text):
    """--per-attempt: an object of {unit: [O, M, P]} for any of the four units."""
    v = _json_arg(text, "--per-attempt")
    if not isinstance(v, dict) or not v or set(v) - set(estimate.UNITS):
        raise usage_error("--per-attempt takes an object with any of %s, each [O, M, P]" % ", ".join(estimate.UNITS))
    errs = [x for u in v for x in estimate.triple_errors(v[u], "per_attempt.%s" % u)]
    if errs:
        raise usage_error("; ".join(errs))
    return v


def _given_attempts(text):
    """--attempts: {"jobs": [O, M, P], "reworks": [O, M, P]}, whole numbers."""
    v = _json_arg(text, "--attempts")
    if not isinstance(v, dict) or set(v) != {"jobs", "reworks"}:
        raise usage_error('--attempts takes {"jobs": [O, M, P], "reworks": [O, M, P]}')
    errs = [x for k in v for x in estimate.triple_errors(v[k], "attempts.%s" % k, integer=True)]
    if errs:
        raise usage_error("; ".join(errs))
    return v


def cmd_estimate_wp(a):
    root = root_of()
    if bool(a.all) == bool(a.wp):
        raise usage_error("name one WP (pm estimate wp WP-E1), or give --all")
    if a.all and (a.attempts or a.per_attempt):
        raise usage_error("--attempts and --per-attempt are for one WP: name it")
    if a.per_attempt and not a.reason:
        raise usage_error("--per-attempt needs --reason: say why the PM knows better than the history or the default")
    kind = check_kind(a.kind) if a.kind else None
    per = _given_units(a.per_attempt) if a.per_attempt else None
    attempts = _given_attempts(a.attempts) if a.attempts else None
    clean([per, a.reason], "the estimate")
    rows, _, _ = history.read()
    with store.lock(root):
        st = store.load_state(root)
        doc = estimate.load(root) or estimate.empty()
        if a.all:
            todo = [w for w in st["wps"] if w["member"] in estimate.estimable() and w["id"] not in doc["wps"]]
        else:
            todo = [w for w in st["wps"] if w["id"] == a.wp]
            if not todo:
                raise refused("%s is not in state.wps (pm state set wps ...)" % a.wp)
        done = []
        for w in todo:
            try:
                doc["wps"][w["id"]] = estimate.make_entry(w["member"], kind or w["id"][3:4].lower(), rows, per, attempts, a.reason)
            except ValueError as e:
                raise usage_error(str(e))
            done.append((w["id"], doc["wps"][w["id"]]))
        if done:
            try:
                estimate.save(root, doc)
            except store.StoreError as e:
                raise refused(str(e))
            pm_entry(root, "estimate.wp", a.reason, wps=[w for w, _ in done], sources=sorted({e["source"] for _, e in done}))
    text = "\n".join("%s: %s %s estimate from the %s" % (w, e["member"], e["kind"], e["source"]) for w, e in done) or "no WP needs an estimate"
    out(a, text, {"wps": {w: e for w, e in done}})


def cmd_estimate_show(a):
    root = root_of()
    st = store.load_state(root)
    doc = estimate.load(root)
    if doc is None:
        out(a, estimate.NO_ESTIMATE, {"estimate": None, "text": estimate.NO_ESTIMATE})
        return
    c = estimate.with_money(estimate.card(st, doc), st.get("prices"))
    out(a, "\n".join(estimate.show_lines(c)), c)


def cmd_estimate_caps(a):
    root = root_of()
    clean(a.reason, "--reason")
    with store.lock(root):
        st = store.load_state(root)
        if st["gates"]["G3"]["state"] in ("passed", "waived"):
            raise refused("G3 has passed: the PO approved other caps; change them with pm state set budget.caps.<unit> N on the PO's words")
        doc = estimate.load(root)
        if doc is None:
            raise refused(estimate.NO_ESTIMATE)
        c = estimate.card(st, doc)
        if c["missing"]:
            raise refused("%s has no estimate: pm estimate wp --all" % ", ".join(c["missing"]))
        st["budget"]["caps"].update(c["caps"])
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "state.set", a.reason, path="budget.caps")
    out(a, "budget.caps set: " + estimate.caps_text(c["caps"]), {"caps": c["caps"]})


def cmd_history(a):
    rows, total, bad = history.read()
    found = history.classes(rows, a.member, a.kind)
    data = {"path": history_path(), "lines": total, "bad": bad, "classes": []}
    text = ["history: %s (%d lines, %d bad)" % (data["path"], total, bad)]
    for m, k, cls in found:
        units = {u: history.stats(history.values(cls, u)) for u in history.UNITS if history.values(cls, u)}
        data["classes"].append({"member": m, "kind": k, "n": len(cls), "units": units})
        text.append("%s %s: n=%d%s" % (m, k, len(cls), "" if len(cls) >= 3 else " (fewer than 3: the estimate uses the defaults)"))
        for u, st_ in units.items():
            text.append("  %s: %s" % (u, "  ".join("%s %s" % (n, estimate.fmt(u, st_[n])) for n in ("min", "p20", "median", "p80", "p90", "max"))))
    if not found:
        text.append("no verified or rejected jobs yet")
    out(a, "\n".join(text), data)


def cmd_actuals(a):
    root = root_of()
    st = store.load_state(root)
    data = actuals.with_money(actuals.compute(root, st, estimate.load(root)), st.get("prices"))
    out(a, "\n".join(actuals.lines(data)), data)


def _po_text(root, ref):
    """The words of the po entry `ref`; refused when it is not one."""
    e = next((x for x in store.read_ledger(root) if x.get("id") == ref), None)
    if e is None or e.get("kind") != "po" or not isinstance(e.get("text"), str):
        raise refused("%s is not a po entry of the ledger (pm ledger tail)" % ref)
    return e["text"]


def cmd_price_set(a):
    root = root_of()
    given = {"tokens_in_usd_per_m": a.tokens_in, "tokens_out_usd_per_m": a.tokens_out, "mcp_pack_usd": a.mcp_pack_usd, "mcp_pack_calls": a.mcp_pack_calls}
    if all(v is None for v in given.values()):
        raise usage_error("give at least one price: --tokens-in, --tokens-out, or --mcp-pack-usd with --mcp-pack-calls")
    if (a.mcp_pack_usd is None) != (a.mcp_pack_calls is None):
        raise usage_error("--mcp-pack-usd and --mcp-pack-calls go together")
    for k, v in given.items():
        if v is not None and not (v == v and 0 <= v < float("inf")):
            raise usage_error("--%s must be a number >= 0" % k.replace("_", "-"))
    if a.mcp_pack_calls is not None and a.mcp_pack_calls < 1:
        raise usage_error("--mcp-pack-calls must be at least 1")
    with store.lock(root):
        st = store.load_state(root)
        text = _po_text(root, a.ledger_ref)
        gone = prices.missing(given, text)
        if gone:
            raise refused("%s is not in the PO's words (%s)" % (prices.shown(gone[0]), a.ledger_ref))
        st["prices"] = dict(given, ledger_ref=a.ledger_ref, set=store.now_iso())
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "price.set", None, ledger_ref=a.ledger_ref, fields=[k for k, v in given.items() if v is not None])
    out(a, "prices set from the PO's words (%s)" % a.ledger_ref, {"prices": st["prices"]})


def cmd_price_show(a):
    st = store.load_state(root_of())
    p = st.get("prices")
    out(a, "no prices set (pm price set, on the PO's words)" if not p else "\n".join(prices.lines(p)), {"prices": p})


def cmd_price_clear(a):
    root = root_of()
    with store.lock(root):
        st = store.load_state(root)
        _po_text(root, a.ledger_ref)
        st["prices"] = None
        try:
            store.save_state(root, st)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "price.clear", None, ledger_ref=a.ledger_ref)
    out(a, "prices cleared", {"prices": None})


# --- members, contract, harness
def member_row(m):
    """One member as data: what `pm members` shows."""
    row = {"id": m["id"], "name": m["name"], "status": m["status"], "trust": m["trust"], "min_app_version": m["min_app_version"],
           "dispatch": m["dispatch"], "clean_jobs": None, "clean_jobs_needed": None}
    if m["trust"] == "probation":
        row["clean_jobs"], row["clean_jobs_needed"] = history.clean_jobs(history_path(), m["id"]), m["probation"]["clean_jobs"]
    return row


def member_line(r):
    tools = ", ".join("%s (%s)" % (d["tool"], d["mode"]) for d in r["dispatch"]) or "none"
    line = "%s  %s  %s  %s  min %s  dispatch: %s" % (r["id"], r["name"], r["status"], r["trust"], r["min_app_version"] or "-", tools)
    if r["clean_jobs"] is not None:
        line += "  clean jobs %d/%d" % (r["clean_jobs"], r["clean_jobs_needed"])
    return line


def cmd_members(a):
    try:
        rows = [member_row(m) for _, m in sorted(members.all_members().items())]
    except members.MemberError as e:
        raise refused("a member manifest is bad: %s" % e)
    out(a, "\n".join(member_line(r) for r in rows), {"members": rows})


def _contract_arg(a, root=None):
    """(path, root): the file named by --file, else the project's installed contract."""
    if a.file:
        return os.path.abspath(a.file)
    return contract.contract_path(root or root_of())


def cmd_contract_check(a):
    doc, errs = contract.read_file(_contract_arg(a))
    errs = errs or contract.problems(doc)
    if errs:
        raise refused("the interface contract has %d problem(s):\n%s" % (len(errs), "\n".join(errs)))
    out(a, "ok: interface contract version %s" % doc["version"], {"ok": True, "version": doc["version"]})


def cmd_contract_set(a):
    root = root_of()
    clean(a.reason, "--reason")
    src = os.path.abspath(a.src)
    doc, errs = contract.read_file(src)
    errs = errs or contract.problems(doc)
    if errs:
        raise refused("the interface contract has %d problem(s):\n%s" % (len(errs), "\n".join(errs)))
    clean(doc, "the interface contract")
    with store.lock(root):
        st = store.load_state(root)
        first = not os.path.exists(os.path.join(store.pm_dir(root), "contracts", "interface.json"))
        if (not first and st["gates"]["G3"]["state"] in ("passed", "waived")
                and (not a.ledger_ref or not _po_ref_after(root, a.ledger_ref))):
            raise refused("G3 has passed: a change to the interface contract is a G4 decision; show the PO the change and pass --ledger-ref <id of a po entry> (pm ledger tail)")
        try:
            version, sha = contract.install(root, doc)
        except store.StoreError as e:
            raise refused(str(e))
        pm_entry(root, "contract.set", a.reason, version=version, sha256=sha, ledger_ref=a.ledger_ref)
    out(a, "interface contract version %d installed" % version, {"version": version, "sha256": sha})


def cmd_contract_show(a):
    root = root_of()
    try:
        doc = contract.installed(root)
    except store.StoreError as e:
        raise refused(str(e))
    if doc is None:
        out(a, "no interface contract yet: pm contract set --from <draft> --reason <why>", {"contract": None})
        return
    sha = contract.sha256_of(contract.contract_path(root))
    out(a, "\n".join(contract.show_lines(doc, sha)), {"contract": doc, "sha256": sha})


def _tasks(a):
    base = os.path.abspath(a.tasks_dir) if a.tasks_dir else None
    return harness.list_tasks(base) + (base or harness.HARNESS_DIR,)


def cmd_harness_list(a):
    tasks, bad, _ = _tasks(a)
    out(a, "\n".join(harness.list_lines(tasks, bad)), {"tasks": tasks, "invalid": bad})


def cmd_harness_plan(a):
    tasks, _, _ = _tasks(a)
    try:
        items = harness.plan(harness.select(tasks, a.target), history.read()[0])
    except harness.HarnessError as e:
        raise refused(str(e))
    out(a, "\n".join(harness.plan_lines(items)), {"plan": items, "note": harness.NO_RUN_LINE})


def cmd_harness_grade(a):
    try:
        results = harness.load_results(a.results)
        member, _, name = results["task"].partition("/")
        task, expected = harness.load_task(_tasks(a)[2], member, name)
    except harness.HarnessError as e:
        raise refused(str(e))
    g = harness.grade(task, expected, results)
    out(a, "\n".join(harness.grade_lines(g)), g)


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


def _loaded_members():
    """The manifests that load, or none when one is bad (doctor reports the bad ones apart)."""
    try:
        return members.all_members()
    except members.MemberError:
        return {}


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
    _, hist_lines, hist_bad = history.read()
    mem_rows = [{"id": m["id"], "status": m["status"], "trust": m["trust"]} for m in _loaded_members().values()]
    mem_bad = members.problems_in()
    les = lessons.counts()
    info = {"members": mem_rows, "member_problems": mem_bad, "plugin_version": plugin_version(), "python": sys.version.split()[0], "project_root": root, "guard": guard_state,
            "user_data_dir": paths.user_data_dir(), "history": {"path": history_path(), "lines": hist_lines, "bad": hist_bad}, "lessons": les, "mcp_servers": servers}
    text = ["plugin %s, python %s" % (info["plugin_version"], info["python"]), "project: %s" % (root or "none (not a PM project)"),
            "guard: %s" % (guard_state or "-"), "user data: %s" % info["user_data_dir"],
            "history: %s (%d lines, %d bad)" % (history_path(), hist_lines, hist_bad),
            "lessons: %d proposed, %d adopted, %d retired, %d unreadable" % (les["proposed"], les["adopted"], les["retired"], les["unreadable"])]
    text += ["member %s: %s, %s" % (m["id"], m["status"], m["trust"]) for m in mem_rows] + ["member problem: %s" % p for p in mem_bad]
    text += ["mcp %s: %s %s" % (s["name"], s["command"], " ".join(s["args"])) for s in servers]
    out(a, "\n".join(text), info)


# --- retro and lessons
def cmd_retro_facts(a):
    root = root_of()
    data = retro.facts(root, store.load_state(root))
    out(a, "\n".join(retro.lines(data)), data)


def cmd_retro_export(a):
    root = root_of()
    data = retro.export(root, store.load_state(root), plugin_version())
    if a.out:
        if os.path.isdir(a.out):
            raise usage_error("--out %s is a folder: give a file name" % a.out)
        store.atomic_write(a.out, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        print("export written to %s (nothing was sent)" % a.out)
    else:
        out(a, "\n".join(retro.export_lines(data)), data)


def _lesson_text(a, name, limit, required=True):
    """A one-line option, redacted-checked and within its limit."""
    v = getattr(a, name)
    if v is None:
        return None
    v = lessons.one_line(v)
    if required and not v:
        raise usage_error("--%s is empty" % name.replace("_", "-"))
    if len(v) > limit:
        raise usage_error("--%s is %d characters; the limit is %d: shorten it" % (name.replace("_", "-"), len(v), limit))
    return clean(v, "--" + name.replace("_", "-"))


def _no_relaxing(rule):
    msg = lessons.relax_message(rule)
    if msg:
        raise refused(msg)


def _lesson_line(L):
    return "%s %s %s %s%s: %s" % (L["id"], L["state"], L["kind"], "+".join(L["applies"]), (" " + "+".join(L["members"])) if L["members"] else "", L["rule"])


def cmd_lesson_propose(a):
    root = root_of()
    rule = _lesson_text(a, "rule", lessons.LIMITS["rule"])
    evidence = _lesson_text(a, "evidence", lessons.LIMITS["evidence"])
    why = _lesson_text(a, "why", lessons.LIMITS["why"])
    _no_relaxing(rule)
    applies = [p for p in lessons.PHASES if p in a.applies]
    with lessons.lock():
        same = lessons.existing(rule)
        if same:
            out(a, "%s already holds this rule (%s)" % (same["id"], same["state"]), {"id": same["id"], "existing": True, "state": same["state"]})
            return
        with store.lock(root):
            st = store.load_state(root)
            L = lessons.create({"rule": rule, "kind": a.kind, "applies": applies, "members": [m for m in MEMBERS if m in (a.member or [])],
                                "evidence": evidence, "why": why, "project": st["project_id"], "proposed": store.now_iso()})
            pm_entry(root, "lesson.propose", None, lesson=L["id"])
    out(a, "proposed %s (waits for the PO's words: pm lesson adopt %s --ledger-ref <po id>)" % (L["id"], L["id"]), {"id": L["id"], "existing": False, "file": L["file"]})


def cmd_lesson_list(a):
    good, bad = lessons.read_all()
    shown = [L for L in good if (a.state is None or L["state"] == a.state) and (a.applies is None or a.applies in L["applies"])
             and (a.member is None or not L["members"] or a.member in L["members"])]
    text = [_lesson_line(L) for L in shown] + ["unreadable %s: %s" % (b["file"], b["error"]) for b in bad]
    data = {"lessons": [{k: v for k, v in L.items() if k != "file"} for L in shown], "unreadable": bad}
    out(a, "\n".join(text) if text else "no lessons", data)


def cmd_lesson_show(a):
    L = lessons.find(a.id)
    with open(L["file"], encoding="utf-8") as f:
        text = f.read()
    out(a, text.rstrip("\n"), {k: v for k, v in L.items() if k != "file"})


def _lesson_move(a, word, to, fields):
    """adopt or retire `a.id` on the PO's words; the file moves, the project's ledger records it."""
    root = root_of()
    _po_text(root, a.ledger_ref)
    with lessons.lock():
        L = lessons.find(a.id)
        if to == "adopted":
            if L["state"] != "proposed":
                raise refused("%s is %s: only a proposed lesson is adopted (a retired one is proposed again)" % (L["id"], L["state"]))
            _no_relaxing(L["rule"])
        elif L["state"] == "retired":
            raise refused("%s is already retired" % L["id"])
        new = lessons.move(L, to, dict(fields, ledger_ref=a.ledger_ref))
        pm_entry(root, "lesson." + word, fields.get("reason"), lesson=L["id"], ledger_ref=a.ledger_ref)
    out(a, "%s %s" % (new["id"], to), {"id": new["id"], "state": to, "file": new["file"]})


def cmd_lesson_adopt(a):
    _lesson_move(a, "adopt", "adopted", {"adopted": store.now_iso()})


def cmd_lesson_retire(a):
    reason = _lesson_text(a, "reason", lessons.LIMITS["reason"])
    _lesson_move(a, "retire", "retired", {"retired": store.now_iso(), "reason": reason})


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
    sub.add_parser("where", parents=[j]).set_defaults(fn=cmd_where)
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
    p = sub.add_parser("hlr").add_subparsers(dest="sub", required=True, parser_class=Parser).add_parser("add", parents=[j])
    g_ = p.add_mutually_exclusive_group(required=True)
    g_.add_argument("--from", dest="from_ref")
    g_.add_argument("--text")
    p.set_defaults(fn=cmd_hlr_add)
    p = sub.add_parser("log", parents=[j])
    p.add_argument("kind", choices=LOG_KINDS)
    p.add_argument("--text", required=True)
    p.add_argument("--wp")
    p.add_argument("--ledger-ref")
    p.set_defaults(fn=cmd_log)
    p = sub.add_parser("analyze", parents=[j])
    p.set_defaults(fn=cmd_analyze)
    sy = sub.add_parser("system").add_subparsers(dest="sub", required=True, parser_class=Parser)
    for name, fn in (("check", cmd_system_check), ("render", cmd_system_render)):
        p = sy.add_parser(name, parents=[j])
        p.add_argument("concept")
        p.set_defaults(fn=fn)
    sub.add_parser("trade", parents=[j]).set_defaults(fn=cmd_trade)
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
    p.add_argument("--kind")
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
    p.add_argument("--ledger-ref")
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
    es = sub.add_parser("estimate").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = es.add_parser("wp", parents=[j])
    p.add_argument("wp", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--kind")
    p.add_argument("--attempts")
    p.add_argument("--per-attempt")
    p.add_argument("--reason")
    p.set_defaults(fn=cmd_estimate_wp)
    es.add_parser("show", parents=[j]).set_defaults(fn=cmd_estimate_show)
    p = es.add_parser("caps", parents=[j])
    p.add_argument("--reason", required=True)
    p.set_defaults(fn=cmd_estimate_caps)
    p = sub.add_parser("history", parents=[j])
    p.add_argument("--member", choices=MEMBERS)
    p.add_argument("--kind")
    p.set_defaults(fn=cmd_history)
    sub.add_parser("actuals", parents=[j]).set_defaults(fn=cmd_actuals)
    pr_ = sub.add_parser("price").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = pr_.add_parser("set", parents=[j])
    p.add_argument("--tokens-in", type=float)
    p.add_argument("--tokens-out", type=float)
    p.add_argument("--mcp-pack-usd", type=float)
    p.add_argument("--mcp-pack-calls", type=int)
    p.add_argument("--ledger-ref", required=True)
    p.set_defaults(fn=cmd_price_set)
    pr_.add_parser("show", parents=[j]).set_defaults(fn=cmd_price_show)
    p = pr_.add_parser("clear", parents=[j])
    p.add_argument("--ledger-ref", required=True)
    p.set_defaults(fn=cmd_price_clear)
    sub.add_parser("members", parents=[j]).set_defaults(fn=cmd_members)
    ct = sub.add_parser("contract").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = ct.add_parser("check", parents=[j])
    p.add_argument("--file")
    p.set_defaults(fn=cmd_contract_check)
    p = ct.add_parser("set", parents=[j])
    p.add_argument("--from", dest="src", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--ledger-ref")
    p.set_defaults(fn=cmd_contract_set)
    ct.add_parser("show", parents=[j]).set_defaults(fn=cmd_contract_show)
    hs = sub.add_parser("harness").add_subparsers(dest="sub", required=True, parser_class=Parser)
    td = argparse.ArgumentParser(add_help=False)
    td.add_argument("--tasks-dir", help="read the tasks from this folder instead of the plugin's harness/ (tests)")
    p = hs.add_parser("list", parents=[j, td])
    p.set_defaults(fn=cmd_harness_list)
    p = hs.add_parser("plan", parents=[j, td])
    p.add_argument("target")
    p.set_defaults(fn=cmd_harness_plan)
    p = hs.add_parser("grade", parents=[j, td])
    p.add_argument("results")
    p.set_defaults(fn=cmd_harness_grade)
    rt = sub.add_parser("retro").add_subparsers(dest="sub", required=True, parser_class=Parser)
    rt.add_parser("facts", parents=[j]).set_defaults(fn=cmd_retro_facts)
    p = rt.add_parser("export", parents=[j])
    p.add_argument("--out")
    p.set_defaults(fn=cmd_retro_export)
    ls = sub.add_parser("lesson").add_subparsers(dest="sub", required=True, parser_class=Parser)
    p = ls.add_parser("propose", parents=[j])
    p.add_argument("--rule", required=True)
    p.add_argument("--kind", required=True, choices=lessons.KINDS)
    p.add_argument("--applies", required=True, action="append", choices=lessons.PHASES)
    p.add_argument("--member", action="append", choices=MEMBERS)
    p.add_argument("--evidence", required=True)
    p.add_argument("--why", required=True)
    p.set_defaults(fn=cmd_lesson_propose)
    p = ls.add_parser("list", parents=[j])
    p.add_argument("--state", choices=lessons.STATES)
    p.add_argument("--applies", choices=lessons.PHASES)
    p.add_argument("--member", choices=MEMBERS)
    p.set_defaults(fn=cmd_lesson_list)
    p = ls.add_parser("show", parents=[j])
    p.add_argument("id")
    p.set_defaults(fn=cmd_lesson_show)
    p = ls.add_parser("adopt", parents=[j])
    p.add_argument("id")
    p.add_argument("--ledger-ref", required=True)
    p.set_defaults(fn=cmd_lesson_adopt)
    p = ls.add_parser("retire", parents=[j])
    p.add_argument("id")
    p.add_argument("--ledger-ref", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(fn=cmd_lesson_retire)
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
    except (store.StoreError, members.MemberError, lessons.LessonError) as e:
        sys.stderr.write("pm: %s\n" % e)
        return 3
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
