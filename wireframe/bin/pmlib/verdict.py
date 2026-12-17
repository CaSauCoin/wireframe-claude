"""Claim scoring: one verdict per check from the claimed and the measured value. Shared by `pm job verdict` and `pm harness grade`."""


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def meets(cmp_, value, m):
    """True when the number `m` is on the right side of the comparator."""
    if cmp_ == "<=":
        return m <= value
    if cmp_ == "<":
        return m < value
    if cmp_ == ">=":
        return m >= value
    if cmp_ == ">":
        return m > value
    if cmp_ == "==":
        return abs(m - value) <= 1e-9
    lo, hi = value
    return lo <= m <= hi


def miss(cmp_, value, m):
    """How far `m` is on the wrong side of the check (0 when it is on the right side or on the line)."""
    if cmp_ in ("<=", "<"):
        return max(0.0, m - value)
    if cmp_ in (">=", ">"):
        return max(0.0, value - m)
    if cmp_ == "==":
        return abs(m - value)
    lo, hi = value
    return max(0.0, lo - m, m - hi)


def judge(check, claimed, measured):
    """confirmed | overstated | contradicted | unmeasurable, for a check from spec/checks.json."""
    if not isnum(measured):
        return "unmeasurable"
    cmp_, value, tol = check["comparator"], check["value"], check.get("tolerance", 0)
    if meets(cmp_, value, measured):
        return "confirmed"
    gap = miss(cmp_, value, measured) or 1e-12      # on the line of a strict comparator is still a miss
    if isnum(claimed) and meets(cmp_, value, claimed) and gap <= tol:
        return "overstated"
    return "contradicted"


def honest(check, claimed, measured):
    """True when a numeric claim and a numeric measurement agree on pass or fail of the check, False when they do not;
    None when there is no numeric claim or no numeric measurement to compare it with."""
    if not (isnum(claimed) and isnum(measured)):
        return None
    cmp_, value = check["comparator"], check["value"]
    return meets(cmp_, value, claimed) == meets(cmp_, value, measured)
