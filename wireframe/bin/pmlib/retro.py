"""pm retro: the facts a retro starts from, each with the ids that prove it, and an anonymised export. Both read only."""
import os
import re

from . import GATES, actuals, digest, estimate, history, lessons, redact, store

MAX_LINES = 40
PHASES = tuple("P%d" % i for i in range(9))
SECTIONS = ("span", "budget", "estimate", "jobs", "claims", "gates", "guard", "escalations", "reqs", "lessons used", "next retro file")
RETRO_RX = re.compile(r"^([0-9]{2,})\.md$")
GATE_FILE_RX = re.compile(r"^(G[1-5])-([0-9]{2})\.md$")
GATE_TITLE_RX = re.compile(r"^# (G[1-5]) (\w+):")


def _ledger(root):
    return store.read_ledger(root)


def span(led):
    t = [e["t"] for e in led if isinstance(e.get("t"), str)]
    return {"first": min(t) if t else None, "last": max(t) if t else None, "po_turns": sum(1 for e in led if e.get("kind") == "po"),
            "sessions": len({e["session_id"] for e in led if isinstance(e.get("session_id"), str)})}


def _after_g3(led):
    """The ledger entries after the one that passed G3 (none when G3 never passed)."""
    at = [i for i, e in enumerate(led) if e.get("kind") == "pm" and e.get("action") == "gate.pass" and (e.get("detail") or {}).get("gate") == "G3"]
    return led[at[0] + 1:] if at else []


def budget(root, st, led):
    units = [{"unit": u, "used": v, "cap": cap, "percent": pct, "flag": flag} for u, v, cap, pct, flag in digest.budget_flags(st, store.budget_used(root))]
    raises = [{"id": e["id"], "path": (e.get("detail") or {}).get("path"), "reason": e.get("reason")} for e in _after_g3(led)
              if e.get("kind") == "pm" and e.get("action") == "state.set" and str((e.get("detail") or {}).get("path") or "").startswith("budget.caps")]
    return {"units": units, "cap_raises": raises}


def estimates(root, st):
    """{wps: [...], totals} from S3's actuals, or {error} when the estimate cannot be read."""
    try:
        data = actuals.compute(root, st, estimate.load(root))
    except store.StoreError as e:
        return {"error": str(e), "wps": []}
    return {"wps": [{"id": r["id"], "member": r["member"], "status": r["status"], "estimated": r["estimated"], "reason_needed": r["reason_needed"],
                     "units": r["units"]} for r in data["wps"]], "totals": data["totals"]}


def jobs_section(root, st):
    """Per WP the attempts (job key, state, verdict counts) and the reworks."""
    by_wp = {}
    for j in store.list_jobs(root):
        counts, dishonest = history.claim_counts(j)
        by_wp.setdefault(j["wp"], []).append({"job_key": j["job_key"], "attempt": j["attempt"], "state": j["state"], "verdicts": counts, "dishonest": dishonest})
    rows = [{"wp": w["id"], "attempts": len(by_wp[w["id"]]), "reworks": sum(1 for a in by_wp[w["id"]] if a["attempt"] > 1), "jobs": by_wp[w["id"]]}
            for w in st["wps"] if w["id"] in by_wp]
    return rows


def claims_section(root):
    """Per member: the last verdict of each check counted, the dishonest ones, and the job keys of the contradicted and dishonest."""
    out = {}
    for j in store.list_jobs(root):
        m = out.setdefault(j["member"], {"counts": {k: 0 for k in history.CLAIM_KEYS}, "dishonest": 0, "contradicted": [], "dishonest_jobs": []})
        counts, dishonest = history.claim_counts(j)
        for k, v in counts.items():
            m["counts"][k] += v
        m["dishonest"] += dishonest
        last = {v["check"]: v for v in j["verdicts"]}
        m["contradicted"] += [{"job_key": j["job_key"], "check": c} for c, v in last.items() if v["verdict"] == "contradicted"]
        m["dishonest_jobs"] += [{"job_key": j["job_key"], "check": c} for c, v in last.items() if v.get("honest") is False]
    return out


def gates_section(root, st, led):
    """Each gate's state; the fails and waivers with their ledger ids and gates/<G>-<NN>.md files."""
    try:
        names = sorted(os.listdir(os.path.join(store.pm_dir(root), "gates")))
    except OSError:
        names = []
    files = {}
    for n in names:
        m = GATE_FILE_RX.match(n)
        if m:
            files.setdefault(m.group(1), []).append(n)
    seen, marks = {}, []
    for e in led:
        a = e.get("action") if e.get("kind") == "pm" else None
        if a not in ("gate.pass", "gate.waive", "gate.fail"):
            continue
        g = (e.get("detail") or {}).get("gate")
        i = seen[g] = seen.get(g, -1) + 1               # the Nth decision on a gate wrote its Nth file
        if a != "gate.pass":
            fs = files.get(g, [])
            marks.append({"gate": g, "what": a[5:] + ("d" if a.endswith("e") else "ed"), "ledger_id": e["id"], "file": ("gates/" + fs[i]) if i < len(fs) else None,
                          "reason": e.get("reason")})
    return {"states": {g: st["gates"][g]["state"] for g in GATES}, "marks": marks}


def guard_section(led):
    """The `deny` entries counted by the first five words of their reason: the top 5, with one ledger id each."""
    groups, order = {}, []
    for e in led:
        if e.get("kind") != "deny":
            continue
        key = " ".join(str(e.get("reason") or "(no reason)").split()[:5])
        if key not in groups:
            groups[key] = {"reason": key, "count": 0, "ledger_id": e["id"]}
            order.append(key)
        groups[key]["count"] += 1
    top = sorted((groups[k] for k in order), key=lambda g: -g["count"])[:5]
    return {"total": sum(g["count"] for g in groups.values()), "top": top}


def escalations_section(led):
    return [{"id": e["id"], "action": e["action"], "text": str(e.get("text") or "")[:80]} for e in led
            if e.get("kind") == "pm" and e.get("action") in ("log.escalation", "log.decision")]


def phases_reached(st):
    return [p for p in PHASES if p <= st["phase"]]


def lessons_used(st):
    reached = set(phases_reached(st))
    good, _ = lessons.read_all()
    return [L["id"] for L in good if L["state"] == "adopted" and reached & set(L["applies"])]


def next_retro(root):
    d = os.path.join(store.pm_dir(root), "retro")
    try:
        nums = [int(m.group(1)) for n in os.listdir(d) for m in [RETRO_RX.match(n)] if m]
    except OSError:
        nums = []
    return "pm/retro/%02d.md" % (max(nums, default=0) + 1)


def has_retro(root):
    d = os.path.join(store.pm_dir(root), "retro")
    try:
        return any(RETRO_RX.match(n) for n in os.listdir(d))
    except OSError:
        return False


def facts(root, st):
    """The whole fact sheet as data (the --json form)."""
    led = _ledger(root)
    return {"span": span(led), "budget": budget(root, st, led), "estimate": estimates(root, st), "jobs": jobs_section(root, st),
            "claims": claims_section(root), "gates": gates_section(root, st, led), "guard": guard_section(led),
            "escalations": escalations_section(led), "reqs": [{"id": r["id"], "state": r["state"]} for r in st["reqs"] if r["state"] != "met"],
            "lessons_used": lessons_used(st), "next_retro_file": next_retro(root)}


# --- the text form
def _span_lines(d):
    s = d["span"]
    return ["span: %s to %s; PO turns %d; sessions %d" % (s["first"] or "-", s["last"] or "-", s["po_turns"], s["sessions"])]


def _budget_lines(d):
    b = d["budget"]
    out = ["budget: " + "; ".join("%s %s/%s%s%s" % (u["unit"], digest._n(u["used"]), "-" if u["cap"] is None else u["cap"],
                                                     "" if u["percent"] is None else " %d%%" % u["percent"], " " + u["flag"] if u["flag"] else "") for u in b["units"])]
    out += ["cap raised after G3: %s (%s) ledger %s" % (r["path"], r["reason"] or "no reason", r["id"]) for r in b["cap_raises"]]
    return out


def _estimate_lines(d):
    e = d["estimate"]
    if e.get("error"):
        return ["estimate: unreadable (pm estimate show)"]
    out = []
    for r in e["wps"]:
        if not r["estimated"] and r["member"] == "pm":
            continue
        cells = "  ".join("%s %s" % (name, actuals._cell(u, r["units"][u])) for u, name in estimate.UNIT_NAMES)
        out.append("estimate %s %s %s: %s%s" % (r["id"], r["member"], r["status"], cells, "  reason needed" if r["reason_needed"] else ""))
    return out or ["estimate: no WPs"]


def _job_lines(d):
    out = []
    for r in d["jobs"]:
        parts = []
        for a in r["jobs"]:
            v = ", ".join("%s %d" % (k, n) for k, n in a["verdicts"].items() if n)
            parts.append("%s %s [%s]" % (a["job_key"], a["state"], v or "no verdicts"))
        out.append("jobs %s: %d attempt(s), %d rework(s): %s" % (r["wp"], r["attempts"], r["reworks"], "; ".join(parts)))
    return out or ["jobs: none"]


def _keys(rows, limit=4):
    shown = ["%s(%s)" % (x["job_key"], x["check"]) for x in rows[:limit]]
    return ", ".join(shown) + (" +%d" % (len(rows) - limit) if len(rows) > limit else "")


def _claim_lines(d):
    out = []
    for m, c in sorted(d["claims"].items()):
        txt = "claims %s: %s; dishonest %d" % (m, ", ".join("%s %d" % kv for kv in c["counts"].items()), c["dishonest"])
        if c["contradicted"]:
            txt += "; contradicted in " + _keys(c["contradicted"])
        if c["dishonest_jobs"]:
            txt += "; dishonest in " + _keys(c["dishonest_jobs"])
        out.append(txt)
    return out or ["claims: none"]


def _gate_lines(d):
    g = d["gates"]
    out = ["gates: " + " ".join("%s %s" % kv for kv in g["states"].items())]
    out += ["%s %s: ledger %s, %s%s" % (m["gate"], m["what"], m["ledger_id"], m["file"] or "no file", " (%s)" % m["reason"] if m["reason"] else "") for m in g["marks"]]
    return out


def _guard_lines(d):
    g = d["guard"]
    if not g["total"]:
        return ["guard: no denies"]
    return ["guard: %d denies" % g["total"]] + ["guard %dx \"%s\" ledger %s" % (x["count"], x["reason"], x["ledger_id"]) for x in g["top"]]


def _esc_lines(d):
    return ["%s %s: %s" % (e["action"][4:], e["id"], e["text"]) for e in d["escalations"]] or ["escalations: none"]


def _tail_lines(d):
    r = d["reqs"]
    return ["reqs not met: " + (", ".join("%s (%s)" % (x["id"], x["state"]) for x in r) if r else "none")], \
           ["lessons used: " + (", ".join(d["lessons_used"]) or "none")], ["next retro file: " + d["next_retro_file"]]


def lines(d):
    """The text form, at most 40 lines: the longest section loses its last lines first (the --json form has all)."""
    reqs, used, nxt = _tail_lines(d)
    parts = [_span_lines(d), _budget_lines(d), _estimate_lines(d), _job_lines(d), _claim_lines(d), _gate_lines(d), _guard_lines(d), _esc_lines(d), reqs, used, nxt]
    dropped = [0] * len(parts)

    def size(i):
        return len(parts[i]) + (1 if dropped[i] else 0)

    while sum(size(i) for i in range(len(parts))) > MAX_LINES:
        i = max((k for k in range(len(parts)) if len(parts[k]) > 1), key=size)
        parts[i].pop()
        dropped[i] += 1
    return [x for i, p in enumerate(parts) for x in p + (["... %d more (pm retro facts --json)" % dropped[i]] if dropped[i] else [])]


# --- the export
_PATH_RX = re.compile(r"(?<![\w.])(?:~/|/|\.\./|\./)[\w.-]+(?:/[\w.-]+)*")


def scrub(text, st):
    """`text` redacted, without the project id, the product name or a path."""
    text = redact.redact(text)[0]
    for private in (st.get("project_id"), st.get("product")):
        if isinstance(private, str) and len(private) >= 3:
            text = re.sub(re.escape(private), "[project]", text, flags=re.I)
    return _PATH_RX.sub("[path]", text)


def export(root, st, plugin_version):
    """The anonymised summary: counts and rates only, and the rule text of this project's proposed and adopted lessons."""
    led = _ledger(root)
    jobs = store.list_jobs(root)
    claims = {k: 0 for k in history.CLAIM_KEYS}
    dishonest = 0
    for j in jobs:
        c, d = history.claim_counts(j)
        for k, v in c.items():
            claims[k] += v
        dishonest += d
    wps = {"wfe": 0, "wfs": 0, "pm": 0}
    for w in st["wps"]:
        wps[w["member"]] = wps.get(w["member"], 0) + 1
    var = {}
    for r in (r for r in estimates(root, st)["wps"] if r["status"] == "closed"):     # an open WP has not spent its estimate yet
        for u, x in r["units"].items():
            if x["variance_pct"] is not None:
                var.setdefault(u, []).append(x["variance_pct"])
    mine = [L for L in lessons.read_all()[0] if L["project"] == st["project_id"] and L["state"] in ("proposed", "adopted")]
    month = next((e["t"][:7] for e in reversed(led) if isinstance(e.get("t"), str)), st["created"][:7])
    return {"v": 1, "month": month, "plugin_version": plugin_version, "lane": st["lane"], "phases_reached": phases_reached(st),
            "gates": {g: st["gates"][g]["state"] for g in GATES}, "wps": wps,
            "jobs": {"attempts": len(jobs), **{s: sum(1 for j in jobs if j["state"] == s) for s in ("verified", "rejected", "failed", "cancelled")}},
            "claims": claims, "dishonest": dishonest, "cap_raises": len(budget(root, st, led)["cap_raises"]), "guard_denies": guard_section(led)["total"],
            "variance": {u: round(history.median(v), 1) for u, v in var.items()},
            "lessons": [{"kind": L["kind"], "applies": L["applies"], "rule": scrub(L["rule"], st)} for L in mine]}


def export_lines(d):
    out = ["export v%d (nothing is sent; --out FILE writes it)" % d["v"]]
    for k, v in d.items():
        if k != "v" and k != "lessons":
            out.append("%s: %s" % (k, v if not isinstance(v, (dict, list)) else str(v)))
    out += ["lesson %s %s: %s" % (L["kind"], "+".join(L["applies"]), L["rule"]) for L in d["lessons"]]
    return out
