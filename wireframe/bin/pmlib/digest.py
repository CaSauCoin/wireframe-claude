"""pm status: a digest of at most 40 lines, from state.json, the jobs and the ledger."""
from . import GATES, store

MAX_LINES = 40
CLOSED = ("verified", "rejected", "cancelled")


def is_closed(job):
    return job.get("state") in CLOSED or bool((job.get("times") or {}).get("closed"))


def budget_flags(st, used):
    """[(unit, used, cap, percent or None, flag)] for each unit; flag is "", WARN (at warn_at) or OVER (at 100 %)."""
    caps = st["budget"]["caps"]
    warn = st["budget"].get("warn_at", 0.8)
    out = []
    for u in store.UNITS:
        cap, v = caps.get(u), used.get(u, 0)
        if cap is None:
            out.append((u, v, None, None, ""))
            continue
        ratio = (v / cap) if cap else (1.0 if v >= 0 else 0.0)
        flag = "OVER" if ratio >= 1.0 else ("WARN" if ratio >= warn else "")
        out.append((u, v, cap, round(ratio * 100), flag))
    return out


def _n(v):
    return ("%g" % round(v, 1)) if isinstance(v, float) else str(v)


def lines(root, st=None):
    st = st or store.load_state(root)
    used = store.budget_used(root)
    out = ["%s | lane %s | phase %s | guard %s" % (st.get("product") or "-", st["lane"], st["phase"], st["guard"])]
    out.append("gates: " + " ".join("%s %s" % (g, st["gates"][g]["state"]) for g in GATES))
    out.append("hlr: %s | web research: %s | concept: %s" % (", ".join(st["hlr"]) or "-", st["web_research"], st["concept_choice"] or "-"))
    counts = {}
    for r in st["reqs"]:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    out.append("reqs: %d" % len(st["reqs"]) + ("; " + ", ".join("%s %d" % kv for kv in sorted(counts.items())) if counts else ""))
    parts = []
    for u, v, cap, pct, flag in budget_flags(st, used):
        parts.append("%s %s/%s%s%s" % (u, _n(v), "-" if cap is None else cap, "" if pct is None else " %d%%" % pct, " " + flag if flag else ""))
    out.append("budget: " + "; ".join(parts))
    out.append("open questions: %d" % st["open_questions"])
    wps = st["wps"]
    for w in wps[:10]:
        out.append("%s %s %s %d/%d" % (w["id"], w["member"], w["state"], w["attempts"], w["cap"]["jobs"] + w["cap"]["reworks"]))
    if len(wps) > 10:
        out.append("... %d more WPs" % (len(wps) - 10))
    open_jobs = [j for j in store.list_jobs(root) if not is_closed(j)]
    for j in open_jobs[:8]:
        out.append("job %s %s %s %s" % (j["job_key"], j["member"], j["wp"], j["state"]))
    if len(open_jobs) > 8:
        out.append("... %d more open jobs" % (len(open_jobs) - 8))
    for e in store.read_ledger(root)[-3:]:
        out.append("last: %s %s" % (e.get("kind"), e.get("t")))
    return out[:MAX_LINES]
