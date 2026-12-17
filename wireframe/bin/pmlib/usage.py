"""What a WireFrame app's reply says about its cost and its job. Never raises; a value it cannot find is None."""
from roomlib import jsonio

IN_KEYS = ("in", "input", "input_tokens", "prompt_tokens")
OUT_KEYS = ("out", "output", "output_tokens", "completion_tokens")
CACHE_KEYS = ("cache_read", "cache_read_input_tokens", "cached_tokens")
RUNNING = ("running", "queued", "pending", "working", "in_progress", "started")
FAILED = ("failed", "error", "cancelled", "canceled", "aborted", "timeout")
EMPTY = {"tokens_in": None, "tokens_out": None, "cache_read": None, "member_calls": None, "app_seconds": None,
         "app_job": None, "status": None, "final": False, "text": None}


def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def body_of(resp, depth=0):
    """The reply as an object: content blocks, a JSON string, a dict (or its structuredContent / content)."""
    if depth > 3:
        return None
    try:
        if isinstance(resp, str):
            v = jsonio.loads(resp)
            return v if isinstance(v, dict) else None
        if isinstance(resp, list):
            for b in resp:
                if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
                    v = body_of(b["text"], depth + 1)
                    if v is not None:
                        return v
            return None
        if isinstance(resp, dict):
            if isinstance(resp.get("structuredContent"), dict):
                return resp["structuredContent"]
            if isinstance(resp.get("content"), list) and not ("status" in resp or "usage" in resp):
                return body_of(resp["content"], depth + 1) or resp
            return resp
    except Exception:
        return None
    return None


def _pick(d, keys):
    for k in keys:
        if _isnum(d.get(k)):
            return d[k]
    return None


def extract(tool_response):
    """{tokens_in, tokens_out, cache_read, member_calls, app_seconds, app_job, status, final, text}"""
    out = dict(EMPTY)
    try:
        b = body_of(tool_response)
        if not isinstance(b, dict):
            return out
        u = b.get("usage") if isinstance(b.get("usage"), dict) else {}
        for cand in (u.get("tokens"), b.get("tokens"), u):
            if isinstance(cand, dict):
                i, o, c = _pick(cand, IN_KEYS), _pick(cand, OUT_KEYS), _pick(cand, CACHE_KEYS)
                if i is not None or o is not None or c is not None:
                    out.update(tokens_in=i, tokens_out=o, cache_read=c)
                    break
        for cand in (u.get("tool_calls"), b.get("tool_calls")):
            if isinstance(cand, list):
                out["member_calls"] = len(cand)
                break
            if isinstance(cand, int) and not isinstance(cand, bool):
                out["member_calls"] = cand
                break
        else:
            if isinstance(b.get("steps"), int) and not isinstance(b.get("steps"), bool):
                out["member_calls"] = b["steps"]
        if _isnum(b.get("seconds")):
            out["app_seconds"] = b["seconds"]
        if isinstance(b.get("job"), (int, str)) and not isinstance(b.get("job"), bool):
            out["app_job"] = b["job"]
        status = b.get("status") if isinstance(b.get("status"), str) else None
        out["status"] = status
        running = b.get("running") is True or (status or "").lower() in RUNNING
        has_text = any(isinstance(b.get(k), str) for k in ("answer", "result", "statement"))
        out["final"] = (not running) and (status is not None or has_text)
        for k in ("answer", "result", "statement"):
            if isinstance(b.get(k), str):
                out["text"] = b[k]
                break
    except Exception:
        return dict(EMPTY)
    return out


def failed(status):
    return isinstance(status, str) and status.lower() in FAILED
