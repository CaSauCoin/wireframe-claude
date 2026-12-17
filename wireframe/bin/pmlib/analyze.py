"""pm analyze: cross-checks the PM's records (requirements, checks, WPs). problems() lists them in a fixed order."""
import os
import re

from roomlib import jsonio

from . import estimate, retro, schema, store

REQ_ROW = re.compile(r"^\s*\|\s*(REQ-[0-9]+)\b")


def _num(rid):
    m = re.search(r"([0-9]+)$", rid)
    return int(m.group(1)) if m else 0


def _show(ids):
    return ", ".join(sorted(ids, key=_num)) or "(none)"


def _checks(root, reqs):
    """(list of checks or None, problems): None when the file is missing or invalid."""
    path = os.path.join(store.pm_dir(root), "spec", "checks.json")
    must = [r["id"] for r in reqs if r["state"] == "must"]
    if not os.path.isfile(path):
        if must:
            return None, ["spec/checks.json is missing while %s is must" % ", ".join(must)]
        return [], []
    try:
        with open(path, "rb") as f:
            data = jsonio.loads(f.read())
    except (OSError, jsonio.Hostile) as e:
        return None, ["spec/checks.json cannot be read: %s" % e]
    errs = schema.validate(data, store.schema_of("checks"))
    if errs:
        return None, ["spec/checks.json is invalid: " + "; ".join(errs[:3])]
    return data, []


def _in_cycle(wid, deps):
    seen, stack = set(), list(deps.get(wid, ()))
    while stack:
        n = stack.pop()
        if n == wid:
            return True
        if n in seen:
            continue
        seen.add(n)
        stack.extend(deps.get(n, ()))
    return False


def missing_estimates(root, st):
    """One problem per wfe or wfs WP with no entry in plan/estimate.json (or one when the file is not sound)."""
    try:
        doc = estimate.load(root)
    except store.StoreError as e:
        return [str(e)]
    have = (doc or {}).get("wps", {})
    return ["%s has no estimate (pm estimate wp %s)" % (w["id"], w["id"]) for w in st["wps"] if w["member"] in ("wfe", "wfs") and w["id"] not in have]


def problems(root, st):
    out = []
    reqs, wps = st["reqs"], st["wps"]
    ids = {r["id"] for r in reqs}
    checks, errs = _checks(root, reqs)
    out += errs
    if checks is not None:
        by_req = {c["req"] for c in checks}
        for r in reqs:
            if r["state"] == "must" and r["id"] not in by_req:
                out.append("%s is must but has no check in spec/checks.json" % r["id"])
        for c in checks:
            if c["req"] not in ids:
                out.append("check %s names %s, which is not in state.reqs" % (c["id"], c["req"]))
        for c in checks:
            if not any(c["req"] in (w.get("reqs") or []) and w["member"] == c["member"] for w in wps):
                out.append("check %s (%s, %s) is served by no WP: a WP with that member must list %s in its reqs" % (c["id"], c["req"], c["member"], c["req"]))
    wids = {w["id"] for w in wps}
    deps = {w["id"]: list(w["depends"]) for w in wps}
    for w in wps:
        if w["member"] == "pm":
            continue
        if not w.get("reqs"):
            out.append("%s has no reqs: say which REQs it serves" % w["id"])
        for d in w["depends"]:
            if d not in wids:
                out.append("%s depends on %s, which is not a WP" % (w["id"], d))
        if _in_cycle(w["id"], deps):
            out.append("%s is part of a dependency cycle" % w["id"])
    if st["phase"] >= "P4":
        out += missing_estimates(root, st)
    if st["phase"] == "P8" and not retro.has_retro(root):
        out.append("no retro yet: write pm/retro/NN.md (pm retro facts)")
    in_file = set()
    path = os.path.join(store.pm_dir(root), "spec", "requirements.md")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = REQ_ROW.match(line)
                if m:
                    in_file.add(m.group(1))
    except OSError:
        pass
    if in_file != ids:
        out.append("the REQ ids differ: state.reqs has %s; spec/requirements.md has %s (only in state: %s; only in the file: %s)" % (
            _show(ids), _show(in_file), _show(ids - in_file), _show(in_file - ids)))
    return out
