"""The trade study: pm/concept/trade.json, the weighted totals, the sensitivity and the table in trade-study.md."""
import os

from roomlib import jsonio

from . import schema, store
from .system import splice as _splice

BEGIN, END = "<!-- trade:begin -->", "<!-- trade:end -->"
STEPS = 60       # f = i / 20 for i in 0..60: 0.00 .. 3.00


def load(root):
    """(data, problems)."""
    p = os.path.join(store.pm_dir(root), "concept", "trade.json")
    try:
        with open(p, "rb") as f:
            data = jsonio.loads(f.read())
    except OSError:
        return None, ["pm/concept/trade.json does not exist"]
    except jsonio.Hostile as e:
        return None, ["pm/concept/trade.json cannot be read: %s" % e]
    errs = schema.validate(data, store.schema_of("trade"))
    if errs:
        return None, errs[:8]
    out = []
    kids = [k["id"] for k in data["criteria"]]
    cids = [c["id"] for c in data["concepts"]]
    out += ["criterion id %s is used more than once" % i for i in sorted({i for i in kids if kids.count(i) > 1})]
    out += ["concept id %s is used more than once" % i for i in sorted({i for i in cids if cids.count(i) > 1})]
    for c in data["concepts"]:
        for k in kids:
            if k not in c["scores"]:
                out.append("%s has no score for %s" % (c["id"], k))
        for k in c["scores"]:
            if k not in kids:
                out.append("%s scores %s, which is not a criterion" % (c["id"], k))
    return (None if out else data), out


def _totals(data, weights):
    s = sum(weights)
    return [sum(w / s * c["scores"][k["id"]]["score"] for w, k in zip(weights, data["criteria"])) for c in data["concepts"]]


def _leader(totals):
    r = [round(t, 9) for t in totals]
    return r.index(max(r))


def compute(data):
    weights = [float(k["weight"]) for k in data["criteria"]]
    total = sum(weights)
    totals = _totals(data, weights)
    lead = _leader(totals)
    ranks = [1 + sum(1 for o in totals if round(o, 9) > round(t, 9)) for t in totals]
    sens = []
    for j, k in enumerate(data["criteria"]):
        best = None
        for i in range(STEPS + 1):
            f = i / 20.0
            w = list(weights)
            w[j] *= f
            lj = _leader(_totals(data, w))
            if lj != lead and (best is None or abs(f - 1.0) < abs(best[0] - 1.0) - 1e-12):
                best = (f, lj)
        sens.append({"criterion": k["id"], "f": best[0] if best else None, "leader": data["concepts"][best[1]]["id"] if best else None})
    return {"criteria": [{"id": k["id"], "name": k["name"], "req": k["req"], "weight": k["weight"], "weight_pct": round(w / total * 100, 1)}
                         for k, w in zip(data["criteria"], weights)],
            "concepts": [{"id": c["id"], "name": c["name"], "total": round(t, 2), "rank": r} for c, t, r in zip(data["concepts"], totals, ranks)],
            "leader": {"id": data["concepts"][lead]["id"], "total": round(totals[lead], 2)}, "sensitivity": sens}


def sens_line(s):
    if s["f"] is None:
        return "%s holds" % s["criterion"]
    return "%s x%.2f → %s leads" % (s["criterion"], s["f"], s["leader"])


def _cell(text, cut=None):
    text = " ".join(str(text).split())
    if cut:
        text = text[:cut]
    return text.replace("|", "\\|")


def table(data, res):
    head = ["Criterion", "Weight %", "REQ"] + ["%s: %s" % (c["id"], _cell(c["name"])) for c in data["concepts"]]
    rows = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for k, rc in zip(data["criteria"], res["criteria"]):
        cells = ["%s: %s" % (k["id"], _cell(k["name"])), "%g" % rc["weight_pct"], k["req"] or "-"]
        for c in data["concepts"]:
            sc = c["scores"][k["id"]]
            cells.append("%d: %s" % (sc["score"], _cell(sc["why"], 80)))
        rows.append("| " + " | ".join(cells) + " |")
    rows.append("| **Total** | 100 | | " + " | ".join("%.2f" % c["total"] for c in res["concepts"]) + " |")
    rows.append("| **Rank** | | | " + " | ".join(str(c["rank"]) for c in res["concepts"]) + " |")
    lines = rows + ["", "Leader: %s (%.2f)" % (res["leader"]["id"], res["leader"]["total"]), "", "Sensitivity (one weight scaled, the rest renormalised):"]
    return "\n".join(lines + ["- " + sens_line(s) for s in res["sensitivity"]])


def write(root, body):
    """Put `body` between the markers of trade-study.md. Returns None, or what is wrong."""
    p = os.path.join(store.pm_dir(root), "concept", "trade-study.md")
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return "pm/concept/trade-study.md does not exist: write it from the template first"
    new = _splice(text, BEGIN, END, body)
    if new is None:
        return "pm/concept/trade-study.md lacks the lines %s and %s (once each, in that order)" % (BEGIN, END)
    store.atomic_write(p, new)
    return None

