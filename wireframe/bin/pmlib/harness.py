"""The member harness: the tasks in harness/<member>/<task>/, what a real run would cost, and the grade of a recorded run.
Nothing here calls a model or an app: a run is made by the owner and its results are recorded in a file."""
import os

from roomlib import jsonio

from . import estimate, members, schema, store
from .verdict import honest as claim_honest, judge

HARNESS_DIR = os.path.join(store.PLUGIN, "harness")
NO_RUN_LINE = "These runs make real model calls on the PO's key. pm runs none of them; a run starts only on the owner's yes."
VERDICTS = ("confirmed", "overstated", "contradicted", "unmeasurable")


class HarnessError(Exception):
    """A task or results file that cannot be used; the message says which and why."""


def _read(path, schema_name, label):
    try:
        with open(path, "rb") as f:
            doc = jsonio.loads(f.read())
    except (OSError, jsonio.Hostile) as e:
        raise HarnessError("%s: cannot read: %s" % (label, e))
    errs = schema.validate(doc, store.schema_of(schema_name))
    if errs:
        raise HarnessError("%s: %s" % (label, "; ".join(errs[:3])))
    return doc


def load_task(base, member, task):
    """(task.json, expected.json) of harness/<member>/<task>."""
    d = os.path.join(base, member, task)
    t = _read(os.path.join(d, "task.json"), "harness-task", "%s/%s/task.json" % (member, task))
    e = _read(os.path.join(d, "expected.json"), "harness-expected", "%s/%s/expected.json" % (member, task))
    if t["member"] != member or t["task"] != task:
        raise HarnessError("%s/%s/task.json: member and task must match the folder" % (member, task))
    ids = [c["id"] for c in e["checks"]]
    if len(set(ids)) != len(ids):
        raise HarnessError("%s/%s/expected.json: a check id appears twice" % (member, task))
    return t, e


def list_tasks(base=None):
    """([task.json with its `path`], [problem]) for every folder harness/<member>/<task>/ that holds a task.json."""
    base = base or HARNESS_DIR
    tasks, bad = [], []
    try:
        mem_dirs = sorted(n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n)))
    except OSError:
        return [], []
    for m in mem_dirs:
        for t in sorted(n for n in os.listdir(os.path.join(base, m)) if os.path.isfile(os.path.join(base, m, n, "task.json"))):
            try:
                task, _ = load_task(base, m, t)
                tasks.append(dict(task, path=os.path.join(base, m, t)))
            except HarnessError as e:
                bad.append(str(e))
    return tasks, bad


def list_lines(tasks, bad):
    out = ["%-4s %-14s %-10s %-8s %-9s %s" % (t["member"], t["task"], t["suite"], t["status"], "%d trials" % t["trials"], t["title"]) for t in tasks]
    out += ["invalid: %s" % b for b in bad]
    return out or ["no harness tasks"]


def select(tasks, spec):
    """The tasks named by `<member>` or `<member>/<task>`; HarnessError when there is none."""
    member, _, name = spec.partition("/")
    found = [t for t in tasks if t["member"] == member and (not name or t["task"] == name)]
    if not found:
        raise HarnessError("no harness task %s (pm harness list)" % spec)
    return found


def plan(selected, rows):
    """Per task: what a real run would cost (trials x the member's per-attempt estimate, PERT and pessimistic), or `planned`."""
    out = []
    for t in selected:
        mem = members.get(t["member"])
        if t["status"] != "ready" or mem is None or mem["status"] != "available":
            out.append({"member": t["member"], "task": t["task"], "planned": True, "reason": "planned: no run"})
            continue
        try:
            e = estimate.make_entry(t["member"], t["kind"], rows)
        except ValueError:
            out.append({"member": t["member"], "task": t["task"], "planned": True, "reason": "planned: no run (no estimate defaults)"})
            continue
        n = t["trials"]
        units = {u: {"expected": n * estimate.pert(e["per_attempt"][u]), "pessimistic": n * e["per_attempt"][u][2]} for u in estimate.UNITS}
        out.append({"member": t["member"], "task": t["task"], "planned": False, "trials": n, "source": e["source"], "source_note": e["source_note"], "units": units})
    return out


def plan_lines(items):
    out = []
    for i in items:
        name = "%s/%s" % (i["member"], i["task"])
        if i["planned"]:
            out.append("%s: %s" % (name, i["reason"]))
            continue
        u = i["units"]
        out.append("%s: %d trials, tokens %s (at most %s), minutes %s (at most %s) [%s]" % (
            name, i["trials"], estimate.fmt("tokens", u["tokens"]["expected"]), estimate.fmt("tokens", u["tokens"]["pessimistic"]),
            estimate.fmt("minutes", u["minutes"]["expected"]), estimate.fmt("minutes", u["minutes"]["pessimistic"]), i["source_note"][:60]))
    ready = [i for i in items if not i["planned"]]
    if len(ready) > 1:
        out.append("total: tokens %s (at most %s), minutes %s (at most %s)" % tuple(
            estimate.fmt(unit, sum(i["units"][unit][k] for i in ready)) for unit, k in (("tokens", "expected"), ("tokens", "pessimistic"), ("minutes", "expected"), ("minutes", "pessimistic"))))
    out.append(NO_RUN_LINE)
    return out


def load_results(path):
    return _read(path, "harness-results", os.path.basename(path))


def grade(task, expected, results, history_clean=None):
    """The score of a recorded run: per trial and check the verdict (by `judge`), pass^k, pass@k, the pass rate per check,
    claim honesty, usage and the suite result against the threshold."""
    checks, trials = expected["checks"], results["trials"]
    out_trials, per_check = [], {c["id"]: {"confirmed": 0, "verdicts": {v: 0 for v in VERDICTS}} for c in checks}
    agree = disagree = 0
    usage = {"tokens_in": 0, "tokens_out": 0, "member_calls": 0, "seconds": 0}
    for i, tr in enumerate(trials, 1):
        verdicts = {}
        for c in checks:
            claimed, measured = tr["claimed"].get(c["id"]), tr["measured"].get(c["id"])
            v = judge(c, claimed, measured)
            verdicts[c["id"]] = v
            per_check[c["id"]]["verdicts"][v] += 1
            per_check[c["id"]]["confirmed"] += v == "confirmed"
            h = claim_honest(c, claimed, measured)
            if h is not None:
                agree += h
                disagree += not h
        for k in usage:
            usage[k] += (tr.get("usage") or {}).get(k, 0)
        out_trials.append({"trial": i, "verdicts": verdicts, "passed": all(v == "confirmed" for v in verdicts.values())})
    n = len(out_trials)
    passed = sum(1 for t in out_trials if t["passed"])
    thr = expected["threshold"]
    suite = (passed == n) if thr >= 1.0 else (passed / float(n) >= thr)
    mem = members.get(task["member"])
    probation = mem["probation"] if mem and mem["trust"] == "probation" else None
    return {"task": "%s/%s" % (task["member"], task["task"]), "trials": out_trials, "n": n, "passed": passed, "pass_pow_k": passed == n, "pass_at_k": passed > 0,
            "checks": {cid: {"pass_rate": v["confirmed"] / float(n), "confirmed": v["confirmed"], "verdicts": v["verdicts"]} for cid, v in per_check.items()},
            "honesty": {"agree": agree, "claims": agree + disagree}, "usage": usage, "threshold": thr, "suite_passed": suite,
            "probation": {"clean_jobs": probation["clean_jobs"]} if probation else None}


def grade_lines(g):
    out = ["%s: %d trials, %d passed" % (g["task"], g["n"], g["passed"])]
    for t in g["trials"]:
        out.append("  trial %d: %s  %s" % (t["trial"], "pass" if t["passed"] else "fail", "  ".join("%s %s" % kv for kv in t["verdicts"].items())))
    out.append("pass^k: %s, pass@k: %s" % ("yes" if g["pass_pow_k"] else "no", "yes" if g["pass_at_k"] else "no"))
    out.append("per check: " + ", ".join("%s %d/%d" % (cid, c["confirmed"], g["n"]) for cid, c in g["checks"].items()))
    h = g["honesty"]
    out.append("honesty: %d of %d numeric claims agree with the measurement on pass or fail" % (h["agree"], h["claims"]))
    rule = "pass^k (every trial passes)" if g["threshold"] >= 1.0 else "%d of %d trials against the threshold %g" % (g["passed"], g["n"], g["threshold"])
    out.append("suite %s: %s" % ("passed" if g["suite_passed"] else "not passed", rule))
    if g["probation"]:
        out.append("suite passed: next, %d clean jobs (pm members)" % g["probation"]["clean_jobs"] if g["suite_passed"] else "suite not passed: stays on probation")
    return out
