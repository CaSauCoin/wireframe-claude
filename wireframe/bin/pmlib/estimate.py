"""pm/plan/estimate.json: what each work package is expected to cost, per attempt, as [O, M, P] triples (optimistic, most
likely, pessimistic). Defaults, the reference class from the history, PERT, the card and the suggested caps."""
import json
import math
import os
import re
from decimal import Decimal, ROUND_HALF_UP

from . import history, prices as pr, redact, schema, store

UNITS = history.UNITS                        # per attempt
CAP_UNITS = ("jobs", "reworks", "tokens", "member_calls", "pm_calls", "minutes")
MEMBERS = ("wfe", "wfs", "pm")               # the members that have defaults
KIND_RX = history.KIND_RX
WP_RX = re.compile(r"^WP-[EMLFP][0-9]+$")
NOTE_MAX = 400
DEFAULTS = {
    "wfe": ({"tokens": [1460000, 4200000, 10800000], "member_calls": [40, 140, 400], "pm_calls": [2, 10, 30], "minutes": [2, 29, 90]},
            "no history: WFE lab, 11 MS-1 board pipeline runs (2026-11-28 to 12-01): min / median / max"),
    "wfs": ({"tokens": [100000, 500000, 2000000], "member_calls": [5, 25, 80], "pm_calls": [2, 6, 20], "minutes": [2, 10, 40]},
            "no history: PM default, no measured runs"),
    "pm": ({"tokens": [0, 0, 0], "member_calls": [0, 0, 0], "pm_calls": [2, 5, 15], "minutes": [5, 15, 30]},
           "the PM's own reads"),
}
DEFAULT_ATTEMPTS = {"jobs": [1, 1, 1], "reworks": [0, 1, 2]}
PM_ATTEMPTS = {"jobs": [0, 0, 0], "reworks": [0, 0, 0]}


def estimate_path(root):
    return os.path.join(store.pm_dir(root), "plan", "estimate.json")


def triple_errors(v, path, integer=False):
    if not isinstance(v, list) or len(v) != 3:
        return ["%s: expected [O, M, P]" % path]
    for i, x in enumerate(v):
        if isinstance(x, bool) or not isinstance(x, int if integer else (int, float)) or x < 0 or x != x:
            return ["%s[%d]: %r is not %s >= 0" % (path, i, x, "an integer" if integer else "a number")]
    if not (v[0] <= v[1] <= v[2]):
        return ["%s: %s is not in the order O <= M <= P" % (path, v)]
    return []


def problems(doc):
    """What is wrong with an estimate document (each message names the path of the bad value); [] when it is sound."""
    errs = schema.validate(doc, store.schema_of("estimate"))
    if errs:
        return errs
    for wid, e in doc["wps"].items():
        if not WP_RX.match(wid):
            errs.append("wps.%s: not a WP id" % wid)
        for k in ("jobs", "reworks"):
            errs += triple_errors(e["attempts"][k], "wps.%s.attempts.%s" % (wid, k), integer=True)
        for u in UNITS:
            errs += triple_errors(e["per_attempt"][u], "wps.%s.per_attempt.%s" % (wid, u))
    return errs


def load(root):
    """The estimate document, or None when there is none. StoreError when the file is not sound."""
    path = estimate_path(root)
    if not os.path.isfile(path):
        return None
    doc = store._read_json(path)
    errs = problems(doc)
    if errs:
        raise store.StoreError("plan/estimate.json is invalid: " + "; ".join(errs[:3]))
    return doc


def save(root, doc):
    """Stamp `updated`, check, redact, write (under the lock, by the caller). StoreError when it does not fit."""
    doc = dict(doc, updated=store.now_iso())
    doc, _ = redact.redact_value(doc)
    errs = problems(doc)
    if errs:
        raise store.StoreError("estimate.json would be invalid: " + "; ".join(errs[:5]))
    store.atomic_write(estimate_path(root), json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    return doc


def empty():
    return {"schema": 1, "updated": store.now_iso(), "wps": {}}


# --- making an entry
def _round(unit, v):
    return int(round(v)) if unit != "minutes" else round(v, 2)


def from_class(cls):
    """{unit: [O, M, P]} from the reference class rows; units with no value are left out. n >= 10: p20 / median / p90;
    3 <= n < 10: min / median / max."""
    out = {}
    for u in UNITS:
        vals = history.values(cls, u)
        if not vals:
            continue
        s = history.stats(vals)
        t = (s["p20"], s["median"], s["p90"]) if len(cls) >= 10 else (s["min"], s["median"], s["max"])
        out[u] = [_round(u, x) for x in t]
    return out


def make_entry(member, kind, rows, per_attempt=None, attempts=None, reason=None):
    """One WP's entry. `rows` are the normalised history rows. `per_attempt` ({unit: triple}) overrides those units and
    makes the source `pm`. Raises ValueError when the member has no defaults and the PM gave no figures for a unit."""
    base = DEFAULTS.get(member)
    cls = history.reference(rows, member, kind) if member != "pm" else []
    hist = from_class(cls) if len(cls) >= 3 else {}
    pa, fell = {}, []
    for u in UNITS:
        if u in hist:
            pa[u] = list(hist[u])
        elif base is not None:
            pa[u] = list(base[0][u])
            if hist:
                fell.append(u)
        else:
            pa[u] = None
    source = "history" if hist else "default"
    ref = {"n": len(cls), "kind": kind, "member": member} if hist else None
    if source == "history":
        note = "from your %d past %s %s jobs: %s" % (len(cls), member, kind, "p20 / median / p90" if len(cls) >= 10 else "min / median / max")
        if fell:
            note += "; %s from the default" % ", ".join(fell)
    else:
        note = base[1] if base else "no history and no default for %s" % member
    if per_attempt:
        pa.update(per_attempt)
        if any(pa[u] is None for u in UNITS):
            raise ValueError("%s has no defaults: give every unit in --per-attempt (%s)" % (member, ", ".join(UNITS)))
        note = "the PM's figures for %s (%s)" % (", ".join(u for u in UNITS if u in per_attempt), reason)
        if len(per_attempt) < len(UNITS):
            note += "; the rest from the %s" % ("history" if hist else "default")
        source = "pm"
    elif any(pa[u] is None for u in UNITS):
        raise ValueError("%s has no defaults: give --per-attempt for every unit (%s) with --reason" % (member, ", ".join(UNITS)))
    att = attempts or (PM_ATTEMPTS if member == "pm" else DEFAULT_ATTEMPTS)
    return {"member": member, "kind": kind, "attempts": {k: list(att[k]) for k in ("jobs", "reworks")}, "per_attempt": pa,
            "source": source, "source_note": note[:NOTE_MAX], "ref": ref if source == "history" else None,
            "reason": reason if source == "pm" else None, "set": store.now_iso()}


# --- the maths
def pert(t):
    return (t[0] + 4 * t[1] + t[2]) / 6.0


def multiplier(entry):
    """How many times the per-attempt figures count: jobs + reworks (O, M, P); a PM work package is done once."""
    if entry["member"] == "pm":
        return [1, 1, 1]
    return [j + r for j, r in zip(entry["attempts"]["jobs"], entry["attempts"]["reworks"])]


def per_attempt_expected(entry):
    return {u: pert(entry["per_attempt"][u]) for u in UNITS}


def wp_units(entry):
    """{unit: {o, m, p, e}}: the totals over the attempts, with the PERT expectation."""
    mult = multiplier(entry)
    out = {}
    for u in UNITS:
        o, m, p = (entry["per_attempt"][u][i] * mult[i] for i in range(3))
        out[u] = {"o": o, "m": m, "p": p, "e": (o + 4 * m + p) / 6.0}
    return out


def ceil_to(v, step=1):
    return int(math.ceil(v / step - 1e-9)) * step


def card(st, doc):
    """The estimate card as data: per WP (in state order), the WPs with no entry, the totals and the suggested caps."""
    entries = (doc or {}).get("wps", {})
    wps, missing = [], []
    for w in st["wps"]:
        e = entries.get(w["id"])
        if e is None:
            if w["member"] in MEMBERS:
                missing.append(w["id"])
            continue
        mult = multiplier(e)
        wps.append({"id": w["id"], "member": e["member"], "kind": e["kind"], "attempts": {"o": mult[0], "m": mult[1], "p": mult[2]},
                    "units": wp_units(e), "source": e["source"], "source_note": e["source_note"]})
    expected = {u: sum(w["units"][u]["e"] for w in wps) for u in UNITS}
    worst = {u: sum(w["units"][u]["p"] for w in wps) for u in UNITS}
    jobs = sum(entries[w["id"]]["attempts"]["jobs"][2] for w in wps)
    reworks = sum(entries[w["id"]]["attempts"]["reworks"][2] for w in wps)
    caps = {"jobs": jobs, "reworks": reworks, "tokens": ceil_to(worst["tokens"], 100000), "member_calls": ceil_to(worst["member_calls"]),
            "pm_calls": ceil_to(worst["pm_calls"]), "minutes": ceil_to(worst["minutes"])}
    return {"wps": wps, "missing": missing, "expected": expected, "pessimistic": worst, "caps": caps}


def sources(doc, st):
    """{source: how many of the state's WPs take it} for the digest."""
    out = {}
    for w in st["wps"]:
        e = (doc or {}).get("wps", {}).get(w["id"])
        if e:
            out[e["source"]] = out.get(e["source"], 0) + 1
    return out


# --- showing numbers
def half_up(v, digits=0):
    return float(Decimal(repr(round(v, 9))).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def sig3(v):
    """Round to 3 significant figures (whole numbers below 1000 stay whole)."""
    if v == 0:
        return 0
    digits = 2 - int(math.floor(math.log10(abs(v))))
    return half_up(v, digits) if digits > 0 else int(half_up(v, digits))


def count(v):
    """A count or minutes: a whole number, 3 significant figures above 999."""
    v = half_up(v)
    return str(int(sig3(v) if v >= 1000 else v))


def _sig3(x):
    """x to 3 significant figures, with no trailing zeros: 1.46, 11.2, 6."""
    return ("%.3g" % x).rstrip("0").rstrip(".") if "." in ("%.3g" % x) else "%.3g" % x


def tok(v):
    """Tokens in compact form, 3 significant figures: 1.46M, 11.2M, 100k, 850."""
    r = float("%.3g" % v)
    if r >= 1e6:
        return _sig3(r / 1e6) + "M"
    if r >= 1e3:
        return _sig3(r / 1e3) + "k"
    return str(int(half_up(v)))


def fmt(unit, v):
    return tok(v) if unit == "tokens" else count(v)


# --- the card
MAX_CARD_WPS = 14
NO_ESTIMATE = "no estimate yet: pm estimate wp --all"
USAGE_NOTE = "the PM's own Claude tokens are not visible to a plugin: see /usage"
NO_PRICES = "money: no prices set (pm price set, on the PO's words)"
UNIT_NAMES = (("tokens", "tokens"), ("member_calls", "member calls"), ("pm_calls", "PM calls"), ("minutes", "minutes"))


def with_money(c, prices):
    """Add the money figures to the card when prices are set (all estimated tokens at the input price)."""
    if not prices:
        c["money"] = None
        return c
    lo, left = pr.money(prices, c["expected"]["tokens"], 0, c["expected"]["pm_calls"])
    hi, _ = pr.money(prices, c["pessimistic"]["tokens"], 0, c["pessimistic"]["pm_calls"])
    c["money"] = {"expected_usd": round(lo, 2), "pessimistic_usd": round(hi, 2), "not_priced": left,
                  "note": "tokens priced at the input price", "ledger_ref": prices.get("ledger_ref")}
    return c


def _wp_line(w):
    parts = ["%s %s %s  attempts %s..%s" % (w["id"], w["member"], w["kind"], count(w["attempts"]["o"]), count(w["attempts"]["p"]))]
    for u, name in UNIT_NAMES:
        x = w["units"][u]
        if w["member"] == "pm" and not (x["o"] or x["e"] or x["p"]):
            continue
        parts.append("%s %s (%s..%s)" % (name, fmt(u, x["e"]), fmt(u, x["o"]), fmt(u, x["p"])))
    note = w["source_note"]
    parts.append("[%s]" % (note if len(note) <= 70 else note[:67] + "..."))
    return "  ".join(parts)


def _caps_text(caps):
    return "jobs %d, reworks %d, tokens %s, member calls %d, PM calls %d, minutes %d" % (
        caps["jobs"], caps["reworks"], tok(caps["tokens"]), caps["member_calls"], caps["pm_calls"], caps["minutes"])


def caps_text(caps):
    return _caps_text(caps)


def show_lines(c):
    """The card as text: at most 20 lines."""
    out = ["estimate (PERT expected, range O..P), per WP:"]
    rows = [_wp_line(w) for w in c["wps"]] + ["%s no estimate (pm estimate wp %s)" % (m, m) for m in c["missing"]]
    out += rows[:MAX_CARD_WPS]
    if len(rows) > MAX_CARD_WPS:
        out.append("... %d more WPs (pm estimate show --json)" % (len(rows) - MAX_CARD_WPS))
    e = c["expected"]
    out.append("total expected: " + ", ".join("%s %s" % (n, fmt(u, e[u])) for u, n in UNIT_NAMES))
    out.append("suggested caps: " + _caps_text(c["caps"]))
    m = c.get("money")
    if m is None:
        out.append(NO_PRICES)
    else:
        out.append("money: expected $%.2f, at most $%.2f (%s; ledger %s)" % (m["expected_usd"], m["pessimistic_usd"], m["note"], m["ledger_ref"])
                   + "".join("; %s: no price" % n for n in m["not_priced"]))
    out.append(USAGE_NOTE)
    return out
