"""The PO's prices (state.prices) and the money figures made from them. A price is stored only when its number is in the
PO's own words; a money figure is made only from stored prices. Never the PM's own guess."""
import math
import re

NUMBER = re.compile(r"\d[\d.,]*\d|\d")
GROUPED = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
FIELDS = ("tokens_in_usd_per_m", "tokens_out_usd_per_m", "mcp_pack_usd", "mcp_pack_calls")


def readings(token):
    """The numbers a written number can mean: `1,999` and `1.999` are 1999 (and `1.999` may be 1.999), `0,5` is 0.5."""
    out = set()
    try:
        if GROUPED.match(token):
            out.add(float(re.sub(r"[.,]", "", token)))
            if "," not in token and token.count(".") == 1:
                out.add(float(token))
        elif token.count(",") == 1 and "." not in token:
            out.add(float(token.replace(",", ".")))
        elif token.count(",") == 0 and token.count(".") <= 1:
            out.add(float(token))
        elif token.count(",") and token.count(".") == 1:        # 1,234.5
            out.add(float(token.replace(",", "")))
    except ValueError:
        pass
    return out


def numbers_in(text):
    """Every number the words can mean, as floats."""
    found = set()
    for m in NUMBER.finditer(text or ""):
        found |= readings(m.group(0))
    return found


def missing(given, text):
    """The numbers in `given` ({field: number or None}) that the words do not hold, in field order."""
    have = numbers_in(text)
    return [v for k, v in given.items() if v is not None and not any(math.isclose(v, h, rel_tol=1e-9, abs_tol=1e-12) for h in have)]


def shown(v):
    return "%g" % v


def money(prices, tokens_in, tokens_out, pm_calls):
    """(usd, not_priced): tokens in x in-price / 1e6 + tokens out x out-price / 1e6 + PM calls x pack USD / pack calls.
    A part with an amount but no price is left out and named in `not_priced`."""
    total, left = 0.0, []
    for amount, price, name in ((tokens_in, prices.get("tokens_in_usd_per_m"), "tokens in"),
                                (tokens_out, prices.get("tokens_out_usd_per_m"), "tokens out")):
        if not amount:
            continue
        if price is None:
            left.append(name)
        else:
            total += amount * price / 1e6
    if pm_calls:
        usd, n = prices.get("mcp_pack_usd"), prices.get("mcp_pack_calls")
        if usd is None or not n:
            left.append("PM calls")
        else:
            total += pm_calls * usd / n
    return total, left


def usd(v):
    return "$%.2f" % v if v >= 0.01 or v == 0 else "$%.4f" % v


def lines(p):
    """`pm price show` as text."""
    out = ["tokens in: %s per million" % (usd(p["tokens_in_usd_per_m"]) if p.get("tokens_in_usd_per_m") is not None else "no price"),
           "tokens out: %s per million" % (usd(p["tokens_out_usd_per_m"]) if p.get("tokens_out_usd_per_m") is not None else "no price")]
    if p.get("mcp_pack_usd") is not None and p.get("mcp_pack_calls"):
        out.append("MCP pack: %s for %d calls" % (usd(p["mcp_pack_usd"]), p["mcp_pack_calls"]))
    else:
        out.append("MCP pack: no price")
    out.append("from the PO's words (ledger %s), set %s" % (p["ledger_ref"], p["set"]))
    return out
