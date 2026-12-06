"""Shared pieces of a seat's reply: tool names, quota detection, the turn-parameter shape."""
import re

from . import MAX_ANSWER_CHARS

QUOTA_RE = re.compile(r"individual quota reached|quota[_ ]exceeded|quota exhausted|insufficient[_ ]quota|resource[_ ]exhausted|out of quota", re.I)
MAX_TOOL_CALLS = 200


def clean_tool(title):
    """A call's name as a statement may cite it: the agent's title without `Run `, no control characters, 128 at most."""
    t = str(title if title is not None else "").strip()
    if t.startswith("Run "):
        t = t[4:]
    return "".join(c for c in t if c >= " " and c != "\x7f")[:128]


def is_quota(text):
    return bool(QUOTA_RE.search(text or ""))


def cap(text):
    return text[:MAX_ANSWER_CHARS] if isinstance(text, str) else ""


def nonneg_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def tokens_from(t):
    """{in, cache_read, cache_write, out} when `in` is a whole number, else None."""
    if not isinstance(t, dict):
        return None
    i = nonneg_int(t.get("in"))
    if i is None:
        return None
    return {"in": i, "cache_read": nonneg_int(t.get("cache_read")) or 0, "cache_write": nonneg_int(t.get("cache_write")) or 0,
            "out": nonneg_int(t.get("out")) or 0}
