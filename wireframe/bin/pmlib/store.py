"""pm/: state.json, ledger.jsonl and jobs/*.json. Every write is atomic, redacted and checked against its schema."""
import contextlib
import fcntl
import json
import os
import re
import time
import uuid

from roomlib import jsonio, ledger as rl

from . import GATES, redact, schema

PLUGIN = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", ".."))
SCHEMAS = os.path.join(PLUGIN, "schemas")
UNITS = ("jobs", "reworks", "tokens", "member_calls", "pm_calls", "minutes")
KEY_RX = re.compile(r"^[0-9a-f]{16}(-a[0-9]+)?$")
STATE_DEFAULTS = (("hlr", []), ("web_research", "ask"), ("concept_choice", None), ("prices", None))   # what an S1 or S2 state lacks
_schemas = {}


class StoreError(Exception):
    """A file that cannot be read, or a write that does not fit its schema."""


def now_iso(t=None):
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % int((t % 1) * 1000)


def parse_iso(s):
    """Seconds since the epoch of an ISO string made by now_iso; None when it is not one."""
    try:
        m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?Z$", s)
        import calendar
        return calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")) + float("0." + (m.group(2) or "0"))
    except (AttributeError, TypeError, ValueError):
        return None


def pm_dir(root):
    return os.path.join(root, "pm")


def state_path(root):
    return os.path.join(pm_dir(root), "state.json")


def ledger_path(root):
    return os.path.join(pm_dir(root), "ledger.jsonl")


def jobs_dir(root):
    return os.path.join(pm_dir(root), "jobs")


def schema_of(name):
    if name not in _schemas:
        with open(os.path.join(SCHEMAS, name + ".schema.json"), encoding="utf-8") as f:
            _schemas[name] = json.load(f)
    return _schemas[name]


@contextlib.contextmanager
def lock(root):
    """The project's write lock (pm/.lock)."""
    os.makedirs(pm_dir(root), exist_ok=True)
    with open(os.path.join(pm_dir(root), ".lock"), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def atomic_write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _read_json(path):
    try:
        with open(path, "rb") as f:
            return jsonio.loads(f.read())
    except (OSError, jsonio.Hostile) as e:
        raise StoreError("cannot read %s: %s" % (os.path.basename(path), e))


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def load_state(root):
    st = _read_json(state_path(root))
    if not isinstance(st, dict):
        raise StoreError("state.json is not an object")
    for k, v in STATE_DEFAULTS:
        st.setdefault(k, list(v) if isinstance(v, list) else v)
    return st


def save_state(root, st):
    """Recompute budget.used, stamp `updated`, check the schema, redact, write. StoreError when it does not fit."""
    st = dict(st)
    st["updated"] = now_iso()
    st["budget"] = dict(st["budget"], used=budget_used(root))
    st, _ = redact.redact_value(st)
    errs = schema.validate(st, schema_of("state"))
    if errs:
        raise StoreError("state.json would be invalid: " + "; ".join(errs[:5]))
    atomic_write(state_path(root), _dump(st))
    return st


def new_id():
    return "%013d-%s" % (int(time.time() * 1000), uuid.uuid4().hex[:6])


def append_ledger(root, kind, session_id=None, **fields):
    """One ledger entry (redacted, at most 200 kB); returns it."""
    entry = {"id": new_id(), "t": now_iso(), "kind": kind, "session_id": session_id}
    entry.update(fields)
    entry, _ = redact.redact_value(entry)
    rl.append(ledger_path(root), entry)
    return entry


def read_ledger(root, limit=100_000):
    return rl.read(ledger_path(root), limit)


def job_path(root, key):
    if not isinstance(key, str) or not KEY_RX.match(key):
        raise StoreError("bad job key")
    return os.path.join(jobs_dir(root), key + ".json")


def read_job(root, key):
    return _read_json(job_path(root, key))


def write_job(root, job):
    job, _ = redact.redact_value(job)
    errs = schema.validate(job, schema_of("job"))
    if errs:
        raise StoreError("job would be invalid: " + "; ".join(errs[:5]))
    atomic_write(job_path(root, job["job_key"]), _dump(job))
    return job


def list_jobs(root):
    """Every readable job file, oldest first."""
    out = []
    try:
        names = sorted(os.listdir(jobs_dir(root)))
    except OSError:
        return out
    for n in names:
        if n.endswith(".json") and KEY_RX.match(n[:-5]):
            try:
                out.append(_read_json(os.path.join(jobs_dir(root), n)))
            except StoreError:
                continue
    out.sort(key=lambda j: (j.get("times", {}).get("created") or "", j.get("job_key", "")))
    return out


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def budget_used(root):
    """What has been spent, from the jobs and the ledger (never set by hand)."""
    jobs = list_jobs(root)
    used = {"jobs": sum(1 for j in jobs if j.get("attempt") == 1 and j.get("state") != "cancelled"),
            "reworks": sum(1 for j in jobs if isinstance(j.get("attempt"), int) and j["attempt"] > 1),
            "tokens": 0, "member_calls": 0, "pm_calls": 0, "minutes": 0.0}
    seconds = 0.0
    for e in read_ledger(root):
        if e.get("kind") != "call":
            continue
        u = e.get("usage") if isinstance(e.get("usage"), dict) else {}
        used["pm_calls"] += 1
        used["tokens"] += num(u.get("tokens_in")) + num(u.get("tokens_out"))
        used["member_calls"] += num(u.get("member_calls"))
        seconds += num(e.get("seconds"))
    used["minutes"] = round(seconds / 60.0, 3)
    return used


def over_cap(caps, used, strict_units=("jobs", "reworks")):
    """[(unit, used, cap)] for each unit at or past its cap. jobs and reworks count only when past it: a job already made
    is counted in `used` and must still be sent."""
    out = []
    for u in UNITS:
        cap = caps.get(u)
        if cap is None:
            continue
        v = used.get(u, 0)
        if (v > cap) if u in strict_units else (v >= cap):
            out.append((u, v, cap))
    return out


def gate_state(st, g):
    gates = st.get("gates") if isinstance(st.get("gates"), dict) else {}
    return (gates.get(g) or {}).get("state") if g in GATES else None
