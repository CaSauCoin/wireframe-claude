"""pm status: a digest of at most 40 lines, from state.json, the jobs and the ledger."""
from . import GATES, estimate, prices as pr, store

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


def _tokens_by_wp(root):
    """{WP id: tokens used}, from the jobs' usage."""
    out = {}
    for j in store.list_jobs(root):
        u = j.get("usage") or {}
        out[j["wp"]] = out.get(j["wp"], 0) + store.num(u.get("tokens_in")) + store.num(u.get("tokens_out"))
    return out


def estimate_lines(root, st, doc, err=None):
    """[estimate line, money line or nothing]: what the plan expects, and what has been spent when prices are set."""
    if err:
        return ["estimate: unreadable (pm estimate show)"]
    members = [w for w in st["wps"] if w["member"] in estimate.estimable()]
    if doc is None or not doc.get("wps"):
        return ["estimate: none"]
    c = estimate.card(st, doc)
    src = estimate.sources(doc, st)
    out = ["estimate: expected tokens %s, minutes %s; %d/%d WPs; source %s" % (
        estimate.tok(c["expected"]["tokens"]), estimate.count(c["expected"]["minutes"]), len(c["wps"]), len(members),
        ", ".join("%s %d" % kv for kv in sorted(src.items())) or "-")]
    prices = st.get("prices")
    if prices:
        calls = [e.get("usage") if isinstance(e.get("usage"), dict) else {} for e in store.read_ledger(root) if e.get("kind") == "call"]
        spent, _ = pr.money(prices, sum(store.num(u.get("tokens_in")) for u in calls), sum(store.num(u.get("tokens_out")) for u in calls), len(calls))
        exp = estimate.with_money(c, prices)["money"]
        out.append("money: spent %s of expected %s" % (pr.usd(spent), pr.usd(exp["expected_usd"])))
    return out


def lines(root, st=None):
    st = st or store.load_state(root)
    used = store.budget_used(root)
    try:
        doc, err = estimate.load(root), None
    except store.StoreError as e:
        doc, err = None, e
    exp = {w["id"]: w["units"]["tokens"]["e"] for w in estimate.card(st, doc)["wps"] if w["units"]["tokens"]["e"] > 0} if doc else {}
    toks = _tokens_by_wp(root) if exp else {}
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
    out += estimate_lines(root, st, doc, err)
    wps = st["wps"]
    for w in wps[:10]:
        row = "%s %s %s %d/%d" % (w["id"], w["member"], w["state"], w["attempts"], w["cap"]["jobs"] + w["cap"]["reworks"])
        if w["id"] in exp:
            row += " tok %s/%s" % (estimate.tok(toks.get(w["id"], 0)), estimate.tok(exp[w["id"]]))
        out.append(row)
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
