"""The user tier's history (history.jsonl in the user's data folder): one metrics line per closed job, and the reference
class the estimate is drawn from. Metrics only: no project id, path, WP id, goal, claim or text. Reading never writes."""
import collections
import json
import math
import os
import re
import time

from . import MEMBERS, paths

MAX_READ = 5000                     # the last lines read
CLASS_MAX = 200                     # the newest rows of one class
OUTCOMES = ("verified", "rejected")
UNITS = ("tokens", "member_calls", "pm_calls", "minutes")
KIND_RX = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
LINE_KEYS = ("v", "t", "member", "kind", "wp_type", "attempt", "tokens_in", "tokens_out", "cache_read", "member_calls",
             "pm_calls", "seconds", "outcome", "plugin_version", "claims", "dishonest")
CLAIM_KEYS = ("confirmed", "overstated", "contradicted", "unmeasurable")


def history_path(env=None):
    return os.path.join(paths.user_data_dir(env), "history.jsonl")


def claim_counts(job):
    """({verdict: n} over the last verdict of each check, how many of those verdicts were not honest)."""
    last = {v["check"]: v for v in job["verdicts"]}
    counts = {k: 0 for k in CLAIM_KEYS}
    for v in last.values():
        counts[v["verdict"]] += 1
    return counts, sum(1 for v in last.values() if v.get("honest") is False)


def make_line(job, pm_calls, plugin_version):
    """The v2 metrics line for a closed job (outcome is the job's state)."""
    u = job["usage"]
    claims, dishonest = claim_counts(job)
    return {"v": 2, "t": time.strftime("%Y-%m", time.gmtime()), "member": job["member"],
            "kind": job.get("kind") or job["wp"][3:4].lower(), "wp_type": job["wp"][3:4], "attempt": job["attempt"],
            "tokens_in": u["tokens_in"], "tokens_out": u["tokens_out"], "cache_read": u["cache_read"],
            "member_calls": u["member_calls"], "pm_calls": pm_calls, "seconds": u["seconds"],
            "outcome": job["state"], "plugin_version": plugin_version, "claims": claims, "dishonest": dishonest}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf) or v < 0:
        raise ValueError("not a number >= 0")
    return v


def normal(v):
    """One history line as {member, kind, outcome, tokens, member_calls, pm_calls, minutes} (a value is None when the
    line does not know it); ValueError when the line is not one. S1 lines (usage nested, kind = the WP letter) are read too."""
    if not isinstance(v, dict) or v.get("member") not in MEMBERS or not isinstance(v.get("outcome"), str) or not isinstance(v.get("kind"), str):
        raise ValueError("not a history line")
    kind = v["kind"].lower()
    if not KIND_RX.match(kind):
        raise ValueError("bad kind")
    if isinstance(v.get("usage"), dict):                 # S1
        u, pm = v["usage"], None
        seconds = u.get("seconds", v.get("seconds"))
    else:
        u, pm, seconds = v, _num(v.get("pm_calls")), v.get("seconds")
    return {"member": v["member"], "kind": kind, "outcome": v["outcome"], "tokens": _num(u.get("tokens_in")) + _num(u.get("tokens_out")),
            "member_calls": _num(u.get("member_calls")), "pm_calls": pm, "minutes": _num(seconds) / 60.0}


def clean_jobs(path, member):
    """How many of `member`'s lines in the history are clean jobs: verified, no dishonest claim, no contradicted one. A line
    that does not carry its claims (written before they were counted) is not clean: nothing proves it."""
    n = 0
    try:
        with open(path or history_path(), "r", encoding="utf-8", errors="replace") as f:
            tail = collections.deque(f, maxlen=MAX_READ)
    except OSError:
        return 0
    for line in tail:
        try:
            v = json.loads(line)
            claims = v["claims"]
            ok = (v["member"] == member and v["outcome"] == "verified" and v["dishonest"] == 0 and claims["contradicted"] == 0)
        except (ValueError, TypeError, KeyError, RecursionError):
            continue
        n += bool(ok)
    return n


def read(path=None):
    """(rows, lines, bad): the normalised rows of the last 5,000 lines, the lines in the file, and the bad lines skipped
    (counted, never fatal). A missing file is no history."""
    path = path or history_path()
    tail, total, rows, bad = collections.deque(maxlen=MAX_READ), 0, [], 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip():
                    total += 1
                    tail.append(line)
    except OSError:
        return [], 0, 0
    for line in tail:
        try:
            rows.append(normal(json.loads(line)))
        except (ValueError, TypeError, RecursionError):
            bad += 1
    return rows, total, bad


def reference(rows, member, kind):
    """The reference class: the newest 200 verified or rejected rows of this member and kind."""
    return [r for r in rows if r["member"] == member and r["kind"] == kind and r["outcome"] in OUTCOMES][-CLASS_MAX:]


def percentile(vals, p):
    """Nearest rank on the values (sorted here)."""
    s = sorted(vals)
    return s[max(1, math.ceil(p / 100.0 * len(s) - 1e-9)) - 1]


def median(vals):
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def stats(vals):
    return {"min": min(vals), "p20": percentile(vals, 20), "median": median(vals), "p80": percentile(vals, 80),
            "p90": percentile(vals, 90), "max": max(vals)}


def values(cls, unit):
    return [r[unit] for r in cls if r[unit] is not None]


def classes(rows, member=None, kind=None):
    """[(member, kind, [rows])] of the reference classes present, in a fixed order."""
    keys = sorted({(r["member"], r["kind"]) for r in rows if r["outcome"] in OUTCOMES
                   and (member is None or r["member"] == member) and (kind is None or r["kind"] == kind)})
    return [(m, k, reference(rows, m, k)) for m, k in keys]
