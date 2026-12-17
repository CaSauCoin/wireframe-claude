"""pm actuals: the estimate against what was spent, per WP, with the variance. Read-only."""
from . import estimate, prices as pr, store

UNITS = estimate.UNITS
FLAG_PCT = 25.0
CLOSED_WP = ("verified", "dropped")
MAX_ROWS = 20


def _tokens(u):
    return store.num(u.get("tokens_in")) + store.num(u.get("tokens_out"))


def _variance(actual, e):
    if actual is None or not e or e <= 0:
        return None
    return round((actual - e) / e * 100.0, 1)


def compute(root, st, doc):
    """{wps: [...], unassigned: {...}, totals: {...}, money}: every unit as {actual, expected, variance_pct}."""
    c = estimate.card(st, doc)
    exp = {w["id"]: w["units"] for w in c["wps"]}
    jobs = store.list_jobs(root)
    by_job = {j["job_key"]: j["wp"] for j in jobs}
    calls = {w["id"]: 0 for w in st["wps"]}
    un = {"pm_calls": 0, "tokens": 0, "member_calls": 0, "seconds": 0.0, "tokens_in": 0, "tokens_out": 0}
    for e in store.read_ledger(root):
        if e.get("kind") != "call":
            continue
        wp = by_job.get(e.get("job_key"))
        if wp in calls:
            calls[wp] += 1
        elif wp is None:
            u = e.get("usage") if isinstance(e.get("usage"), dict) else {}
            un["pm_calls"] += 1
            un["tokens_in"] += store.num(u.get("tokens_in"))
            un["tokens_out"] += store.num(u.get("tokens_out"))
            un["member_calls"] += store.num(u.get("member_calls"))
            un["seconds"] += store.num(e.get("seconds"))
    rows, tin, tout = [], un["tokens_in"], un["tokens_out"]
    for w in st["wps"]:
        mine = [j for j in jobs if j["wp"] == w["id"]]
        for j in mine:
            tin += store.num(j["usage"].get("tokens_in"))
            tout += store.num(j["usage"].get("tokens_out"))
        act = {"tokens": sum(_tokens(j["usage"]) for j in mine), "member_calls": sum(store.num(j["usage"].get("member_calls")) for j in mine),
               "pm_calls": calls[w["id"]], "minutes": round(sum(store.num(j["usage"].get("seconds")) for j in mine) / 60.0, 3)}
        closed = w["state"] in CLOSED_WP
        own = w["member"] == "pm"          # a PM work package has no jobs: its calls are the unassigned row
        units = {}
        for u in UNITS:
            e = exp[w["id"]][u]["e"] if w["id"] in exp else None
            a = None if own else act[u]
            units[u] = {"actual": a, "expected": e, "variance_pct": _variance(a, e)}
        flagged = closed and any(x["variance_pct"] is not None and abs(x["variance_pct"]) > FLAG_PCT for x in units.values())
        rows.append({"id": w["id"], "member": w["member"], "state": w["state"], "status": "closed" if closed else "open",
                     "jobs": sum(1 for j in mine if j["attempt"] == 1), "reworks": sum(1 for j in mine if j["attempt"] > 1),
                     "estimated": w["id"] in exp, "units": units, "reason_needed": flagged})
    unassigned = {"pm_calls": un["pm_calls"], "tokens": un["tokens_in"] + un["tokens_out"], "member_calls": un["member_calls"],
                  "minutes": round(un["seconds"] / 60.0, 3)}
    totals = {}
    for u in UNITS:
        a = sum(r["units"][u]["actual"] or 0 for r in rows) + unassigned[u]
        totals[u] = {"actual": a, "expected": c["expected"][u], "variance_pct": _variance(a, c["expected"][u])}
    return {"wps": rows, "unassigned": unassigned, "totals": totals, "missing": c["missing"],
            "tokens_split": {"tokens_in": tin, "tokens_out": tout}}


def with_money(data, prices):
    """Add the actual USD when prices are set."""
    if not prices:
        data["money"] = None
        return data
    t = data["totals"]
    usd, left = pr.money(prices, data["tokens_split"]["tokens_in"], data["tokens_split"]["tokens_out"], t["pm_calls"]["actual"])
    data["money"] = {"actual_usd": round(usd, 2), "not_priced": left, "ledger_ref": prices.get("ledger_ref")}
    return data


def _cell(unit, x):
    if x["actual"] is None:
        return "-"
    s = "%s/%s" % (estimate.fmt(unit, x["actual"]), "-" if x["expected"] is None else estimate.fmt(unit, x["expected"]))
    return s + ("" if x["variance_pct"] is None else " (%+d%%)" % round(x["variance_pct"]))


def lines(data):
    """The text form: at most 30 lines. Cells are actual/expected (variance)."""
    out = ["actuals against the estimate (actual/expected, variance):"]
    rows = []
    for r in data["wps"]:
        txt = "%s %s %s  jobs %d reworks %d" % (r["id"], r["member"], r["status"], r["jobs"], r["reworks"])
        if not r["estimated"]:
            txt += "  no estimate"
        for u, name in estimate.UNIT_NAMES:
            txt += "  %s %s" % (name, _cell(u, r["units"][u]))
        rows.append(txt + ("  reason needed" if r["reason_needed"] else ""))
    out += rows[:MAX_ROWS]
    if len(rows) > MAX_ROWS:
        out.append("... %d more WPs (pm actuals --json)" % (len(rows) - MAX_ROWS))
    un = data["unassigned"]
    out.append("unassigned (the PM's reads, no job): PM calls %d, tokens %s, minutes %s" % (
        un["pm_calls"], estimate.tok(un["tokens"]), estimate.count(un["minutes"])))
    out.append("total: " + "  ".join("%s %s" % (name, _cell(u, data["totals"][u])) for u, name in estimate.UNIT_NAMES))
    m = data.get("money")
    if m is None:
        out.append(estimate.NO_PRICES)
    else:
        out.append("money: spent $%.2f (ledger %s)" % (m["actual_usd"], m["ledger_ref"]) + "".join("; %s: no price" % n for n in m["not_priced"]))
    out.append(estimate.USAGE_NOTE)
    return out
