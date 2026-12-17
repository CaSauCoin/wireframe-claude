"""Job state moves (forward only) and usage sums, shared by bin/pm and the hooks."""
RANK = {"queued": 0, "working": 1, "input_required": 1, "completed": 2, "failed": 2, "verified": 3, "rejected": 3, "cancelled": 3}
TERMINAL = ("cancelled", "verified", "rejected")
LIVE = ("queued", "working", "completed", "verified", "input_required")
RETRY = ("failed", "rejected", "cancelled")


def can_move(old, new):
    """True when `new` is a step forward from `old`; a terminal state never changes."""
    if old in TERMINAL or old not in RANK or new not in RANK:
        return False
    return RANK[new] > RANK[old] or (RANK[new] == RANK[old] == 1 and new != old)


def add_usage(job, tokens_in=None, tokens_out=None, cache_read=None, member_calls=None, seconds=None):
    u = job["usage"]
    for k, v in (("tokens_in", tokens_in), ("tokens_out", tokens_out), ("cache_read", cache_read), ("member_calls", member_calls), ("seconds", seconds)):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            u[k] = round(u[k] + v, 3)
