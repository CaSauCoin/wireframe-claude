"""The last contract-1.4 statement object in a text.

Every occurrence of "schema_version" is a hint: the nearest opening braces before it are tried
with a real JSON decoder (so strings and escapes are handled by the parser, not guessed), and
the object with the latest start that is a statement wins. No recursion of our own; deep nesting
only raises inside the decoder, which is caught."""
import json

MAX_SCAN = 4 * 1024 * 1024
LOOKBACK = 20_000
TRIES = 4
_DEC = json.JSONDecoder()


def _is_statement(v, seat):
    return isinstance(v, dict) and v.get("schema_version") == "1.4" and v.get("seat") == seat and isinstance(v.get("items"), list)


def last_statement(text, seat="mechanics"):
    if not isinstance(text, str) or not text:
        return None
    text = text[:MAX_SCAN]
    best = None  # (start, value)
    pos = 0
    hint = '"schema_version"'
    while True:
        at = text.find(hint, pos)
        if at < 0:
            break
        pos = at + len(hint)
        low = max(0, at - LOOKBACK)
        start = at
        for _ in range(TRIES):
            start = text.rfind("{", low, start)
            if start < 0:
                break
            try:
                v, _end = _DEC.raw_decode(text, start)
            except (ValueError, RecursionError):
                continue
            if _is_statement(v, seat):
                if best is None or start >= best[0]:
                    best = (start, v)
                break
    return best[1] if best else None
